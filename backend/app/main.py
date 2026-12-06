"""FastAPI service for the analytics platform.

Run from the project folder:
    uvicorn app.main:app --reload --app-dir backend

Then open http://127.0.0.1:8000/docs to try every endpoint in the browser.

Endpoints
    GET    /health               is the service up
    GET    /api/demo             dashboard for the built-in sample dataset
    POST   /api/dashboard        Stage 2: a clean CSV (plus optional column description) in, dashboard out
    GET    /api/clean/{id}/dashboard      Stage 2 on the result of Stage 1, no re-upload
    POST   /api/profile          upload any CSV, get a description of every column (nothing is kept)
    POST   /api/clean            Stage 1: clean any CSV, applying only the rules the owner confirmed
    GET    /api/clean/{id}/files/{name}   download clean.csv, rejected.csv, columns.json or report.json
    POST   /api/sessions         upload a CSV, run the pipeline, get dashboard data
    GET    /api/sessions/{id}    fetch the dashboard data again
    DELETE /api/sessions/{id}    delete the uploaded data now
"""
import asyncio
import functools
import json
import os
import shutil
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

import ask as asking  # noqa: E402
import clean_data  # noqa: E402
import dashboard  # noqa: E402
import gemini  # noqa: E402
import generic_clean  # noqa: E402
import profiling  # noqa: E402
import run_pipeline as rp  # noqa: E402

from .sessions import SESSION_TTL_SECONDS, SessionStore  # noqa: E402

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
CONFIG = clean_data.CAFE_CONFIG     # becomes a per-business-type choice later
DEMO_JSON = ROOT / "sample-data" / "cafe_kpis.json"

store = SessionStore()

# The assistant. Gemini's free tier allows only a few requests a minute, and each question
# uses two, so a global window protects it, and each workspace gets a fixed number of questions.
MAX_QUESTIONS_PER_SESSION = 15
ASKS_PER_MINUTE = 4
assistant_llm = gemini.call  # tests swap this for a fake
_ask_times: list[float] = []
_ask_lock = threading.Lock()


def _take_ask_slot() -> bool:
    now = time.time()
    with _ask_lock:
        _ask_times[:] = [t for t in _ask_times if now - t < 60]
        if len(_ask_times) >= ASKS_PER_MINUTE:
            return False
        _ask_times.append(now)
        return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def sweep():
        while True:
            await asyncio.sleep(60)
            store.purge_expired()

    task = asyncio.create_task(sweep())
    yield
    task.cancel()
    store.clear()


app = FastAPI(title="Self-Serve Analytics Platform", version="0.1.0", lifespan=lifespan)

origins = os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in origins],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """Cheap endpoint. The front end can call it on page load to wake a sleeping host."""
    return {"status": "ok"}


@functools.lru_cache(maxsize=1)
def _demo_payload() -> dict:
    """Run the whole two-stage flow once on the sample file. The result never changes."""
    sample = ROOT / CONFIG["input"]
    if not sample.exists():
        raise FileNotFoundError(sample)
    raw = profiling.read_csv_bytes(sample.read_bytes())
    rule_ids = [r["id"] for r in profiling.profile_dataframe(raw)["suggested_rules"]]
    result = generic_clean.clean_dataframe(raw, confirmed_rules=rule_ids)
    payload = dashboard.build_dashboard(result.clean.astype("string"), dashboard.check_description(result.clean, result.columns))
    payload["cleaning"] = {k: result.report[k] for k in ("rows_in", "rows_clean", "rows_rejected", "values_recovered")}
    return payload


@app.get("/api/demo")
def demo():
    """Dashboard for the sample cafe dataset, so a visitor needs no upload."""
    try:
        return _demo_payload()
    except FileNotFoundError:
        raise HTTPException(404, "Demo data is not available on this server.")


def _run_in_workspace(content: bytes):
    """Write the upload into a fresh workspace and run the pipeline there."""
    session_id, folder = store.create_folder()
    try:
        input_path = folder / CONFIG["input"]
        input_path.parent.mkdir(parents=True, exist_ok=True)
        input_path.write_bytes(content)
        payload = rp.run_pipeline(CONFIG, folder)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return session_id, payload, folder


async def _read_upload(file: UploadFile) -> bytes:
    """Shared upload checks: file type, size and empty files."""
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Please upload a .csv file.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not content.strip():
        raise HTTPException(422, "The file is empty.")
    return content


def _json_form(text: str, kind: type, field: str, max_items: int = 50):
    """Form fields arrive as text. Parse and check them before they reach the pipeline."""
    try:
        value = json.loads(text or ("{}" if kind is dict else "[]"))
    except json.JSONDecodeError:
        raise HTTPException(422, f"'{field}' must be valid JSON.")
    if not isinstance(value, kind) or len(value) > max_items:
        raise HTTPException(422, f"'{field}' must be a {'JSON object' if kind is dict else 'JSON list'} of at most {max_items} entries.")
    items = value.items() if kind is dict else [(v, v) for v in value]
    if not all(isinstance(a, str) and isinstance(b, str) and len(a) <= 200 and len(b) <= 200 for a, b in items):
        raise HTTPException(422, f"'{field}' may only contain short text values.")
    return value


@app.post("/api/profile")
async def profile_file(file: UploadFile = File(...), role_overrides: str = Form("{}")):
    """Describe any CSV: column types, likely meanings, placeholders and suggested rules.

    The file is read in memory and thrown away. No session is created and nothing is stored.
    role_overrides is a JSON object such as {"When": "date"}: the owner correcting a guess.
    """
    content = await _read_upload(file)
    overrides = _json_form(role_overrides, dict, "role_overrides")
    try:
        df = profiling.read_csv_bytes(content)
        return await run_in_threadpool(profiling.profile_dataframe, df, overrides)
    except profiling.ProfileError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "The file could not be read as a table.")


@app.post("/api/sessions", status_code=201)
async def create_session(file: UploadFile = File(...)):
    """Upload a CSV. It is cleaned in a private temporary workspace and then analysed."""
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Please upload a .csv file.")
    if not store.has_room():
        raise HTTPException(503, "The server is busy. Please try again in a few minutes.")
    content = await _read_upload(file)

    try:
        session_id, payload, folder = await run_in_threadpool(_run_in_workspace, content)
    except rp.PipelineError as e:
        raise HTTPException(422, str(e))
    except Exception:
        # Do not leak internals to the browser. Unreadable or malformed CSV lands here.
        raise HTTPException(422, "The file could not be read as sales data.")

    session = store.save(session_id, folder, payload)
    return {
        "session_id": session.id,
        "expires_in_seconds": SESSION_TTL_SECONDS,
        "result": payload,
    }


def _columns_for(df, columns_json: str, overrides: dict) -> list[dict]:
    """Use the supplied column description if there is one, else work it out from the data."""
    text = (columns_json or "").strip()
    if not text:
        return dashboard.describe_from_profile(df, overrides)
    try:
        supplied = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(422, "'columns' must be valid JSON.")
    if not isinstance(supplied, list) or len(supplied) > 500:
        raise HTTPException(422, "'columns' must be a JSON list.")
    cols = dashboard.check_description(df, supplied)
    if overrides:
        profiling.apply_role_overrides(cols, overrides)
    return cols


@app.post("/api/dashboard")
async def dashboard_from_file(file: UploadFile = File(...), columns: str = Form(""),
                              role_overrides: str = Form("{}")):
    """Stage 2. A clean CSV in, dashboard data out. Nothing is stored.

    `columns` is the columns.json file from Stage 1. Leave it out and the columns
    are worked out from the data instead.
    """
    content = await _read_upload(file)
    overrides = _json_form(role_overrides, dict, "role_overrides")

    def build():
        df = profiling.read_csv_bytes(content)
        return dashboard.build_dashboard(df, _columns_for(df, columns, overrides))

    try:
        return await run_in_threadpool(build)
    except HTTPException:
        raise
    except (profiling.ProfileError, dashboard.DashboardError) as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "A dashboard could not be built from this file.")


@app.get("/api/clean/{session_id}/dashboard")
async def dashboard_from_clean(session_id: str):
    """Stage 2 on the output of Stage 1, so the owner does not upload the file again."""
    session = store.get(session_id)
    if session is None or not (session.folder / "clean.csv").is_file():
        raise HTTPException(404, "Session not found or expired. Please clean the file again.")

    def build():
        df = profiling.read_csv_bytes((session.folder / "clean.csv").read_bytes())
        described = json.loads((session.folder / "columns.json").read_text())
        return dashboard.build_dashboard(df, dashboard.check_description(df, described))

    try:
        return await run_in_threadpool(build)
    except (profiling.ProfileError, dashboard.DashboardError) as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "A dashboard could not be built from this file.")


CLEAN_MEDIA = {"clean.csv": "text/csv", "rejected.csv": "text/csv",
               "columns.json": "application/json", "report.json": "application/json"}


def _clean_upload(content: bytes, rules: list, overrides: dict, blanks: list):
    """Clean an upload in a private workspace and save the four output files there."""
    session_id, folder = store.create_folder()
    try:
        df = profiling.read_csv_bytes(content)
        result = generic_clean.clean_dataframe(df, rules, overrides, blanks)
        generic_clean.write_result(result, folder)
        preview = json.loads(result.clean.head(20).to_json(orient="records"))
        payload = {
            "report": result.report,
            "columns": result.columns,
            "preview": preview,
            "files": {n: f"/api/clean/{session_id}/files/{n}" for n in generic_clean.OUTPUT_FILES},
        }
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return session_id, payload, folder


@app.post("/api/clean", status_code=201)
async def clean_file(file: UploadFile = File(...),
                     confirmed_rules: str = Form("[]"),
                     role_overrides: str = Form("{}"),
                     treat_as_blank: str = Form("[]")):
    """Stage 1. Safe fixes always run; a suggested rule runs only if its id is in confirmed_rules.

    Get rule ids from /api/profile. Results are kept for 30 minutes so they can be downloaded.
    """
    if not store.has_room():
        raise HTTPException(503, "The server is busy. Please try again in a few minutes.")
    content = await _read_upload(file)
    rules = _json_form(confirmed_rules, list, "confirmed_rules")
    overrides = _json_form(role_overrides, dict, "role_overrides")
    blanks = _json_form(treat_as_blank, list, "treat_as_blank")
    try:
        session_id, payload, folder = await run_in_threadpool(_clean_upload, content, rules, overrides, blanks)
    except profiling.ProfileError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "The file could not be cleaned as a table.")
    session = store.save(session_id, folder, payload)
    return {"session_id": session.id, "expires_in_seconds": SESSION_TTL_SECONDS, **payload}


class AskBody(BaseModel):
    question: str


@app.get("/api/assistant")
def assistant_status():
    """Lets the front end hide the chat box when the server has no Gemini key."""
    return {"enabled": gemini.configured(), "questions_per_session": MAX_QUESTIONS_PER_SESSION}


@app.post("/api/clean/{session_id}/ask")
async def ask_question(session_id: str, body: AskBody):
    """Answer a plain-language question about the cleaned data. See pipeline/ask.py for how it stays safe."""
    session = store.get(session_id)
    if session is None or not (session.folder / "clean.csv").is_file():
        raise HTTPException(404, "Session not found or expired. Please clean the file again.")
    if not gemini.configured():
        raise HTTPException(503, "The assistant is not switched on for this server yet.")
    if session.questions >= MAX_QUESTIONS_PER_SESSION:
        raise HTTPException(429, f"You have used all {MAX_QUESTIONS_PER_SESSION} questions for this file. Clean it again to ask more.")
    if not _take_ask_slot():
        raise HTTPException(429, "The assistant is busy right now. Please try again in a minute.")
    session.questions += 1

    def work():
        df = profiling.read_csv_bytes((session.folder / "clean.csv").read_bytes())
        described = json.loads((session.folder / "columns.json").read_text())
        sales, catalog = asking.build_table(df, dashboard.check_description(df, described))
        return asking.ask(body.question, sales, catalog, assistant_llm)

    try:
        return await run_in_threadpool(work)
    except asking.AskError as e:
        raise HTTPException(422, str(e))
    except Exception:
        raise HTTPException(422, "That question could not be answered.")


@app.get("/api/clean/{session_id}/files/{name}")
def download_clean_file(session_id: str, name: str):
    session = store.get(session_id)
    # Only four fixed names are served, so a path can never be chosen by the caller.
    if session is None or name not in CLEAN_MEDIA:
        raise HTTPException(404, "File not found or expired.")
    path = session.folder / name
    if not path.is_file():
        raise HTTPException(404, "File not found or expired.")
    return FileResponse(path, media_type=CLEAN_MEDIA[name], filename=name)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str):
    session = store.get(session_id)
    if session is None:
        raise HTTPException(404, "Session not found or expired. Please upload the file again.")
    return {"session_id": session.id, "result": session.payload}


@app.delete("/api/sessions/{session_id}", status_code=204)
def delete_session(session_id: str):
    if not store.delete(session_id):
        raise HTTPException(404, "Session not found or expired.")
