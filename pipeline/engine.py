"""The whole analytics engine behind one small, JSON-in/JSON-out interface.

This module is what runs inside the visitor's browser (through Pyodide, which is Python
compiled to WebAssembly). The same code is tested here with ordinary Python. Nothing is
sent anywhere: the uploaded file, the cleaned data and the results all stay in memory in
the page, and disappear when the tab is closed or `reset()` is called.

Every public function returns a JSON string. A failure is {"error": "<message safe to show>"}.
Only the Gemini calls (done by the page, never from here) leave the browser, and they carry
the question plus column labels and category values, never rows of data.
"""
from __future__ import annotations

import json

import ask as asking
import dashboard
import generic_clean
import profiling

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
FILE_NAMES = generic_clean.OUTPUT_FILES  # clean.csv, rejected.csv, columns.json, report.json


class EngineError(ValueError):
    """A problem with the request itself. The message is safe to show."""


_state: dict = {}


def reset() -> str:
    _state.clear()
    return json.dumps({"ok": True})


def _bytes(data) -> bytes:
    """Accept bytes, or a JavaScript Uint8Array arriving through Pyodide."""
    if hasattr(data, "to_py"):
        data = data.to_py()
    data = bytes(data)
    if len(data) > MAX_UPLOAD_BYTES:
        raise EngineError(f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not data.strip():
        raise EngineError("The file is empty.")
    return data


def _json_arg(text: str, kind: type, field: str, max_items: int = 50):
    try:
        value = json.loads(text or ("{}" if kind is dict else "[]"))
    except json.JSONDecodeError:
        raise EngineError(f"'{field}' must be valid JSON.")
    if not isinstance(value, kind) or len(value) > max_items:
        raise EngineError(f"'{field}' must be a {'JSON object' if kind is dict else 'JSON list'} of at most {max_items} entries.")
    items = value.items() if kind is dict else [(v, v) for v in value]
    if not all(isinstance(a, str) and isinstance(b, str) and len(a) <= 200 and len(b) <= 200 for a, b in items):
        raise EngineError(f"'{field}' may only contain short text values.")
    return value


def _safe(fallback: str):
    """Turn every failure into {"error": message}. Unexpected errors get a generic message."""
    def wrap(fn):
        def run(*args, **kwargs):
            try:
                return json.dumps(fn(*args, **kwargs), default=str)
            except (EngineError, profiling.ProfileError, dashboard.DashboardError, asking.AskError) as e:
                return json.dumps({"error": str(e)})
            except Exception:
                return json.dumps({"error": fallback})
        run.__name__ = fn.__name__
        return run
    return wrap


@_safe("The file could not be read as a table.")
def profile(csv, role_overrides: str = "{}"):
    """Describe any CSV: column types, likely meanings, placeholders and suggested rules."""
    overrides = _json_arg(role_overrides, dict, "role_overrides")
    df = profiling.read_csv_bytes(_bytes(csv))
    return profiling.profile_dataframe(df, overrides)


@_safe("The file could not be cleaned as a table.")
def clean(csv, confirmed_rules: str = "[]", role_overrides: str = "{}", treat_as_blank: str = "[]"):
    """Stage 1. Safe fixes always run; a suggested rule runs only if its id is confirmed."""
    rules = _json_arg(confirmed_rules, list, "confirmed_rules")
    overrides = _json_arg(role_overrides, dict, "role_overrides")
    blanks = _json_arg(treat_as_blank, list, "treat_as_blank")
    df = profiling.read_csv_bytes(_bytes(csv))
    result = generic_clean.clean_dataframe(df, rules, overrides, blanks)
    files = {
        "clean.csv": result.clean.to_csv(index=False),
        "rejected.csv": result.rejected.to_csv(index=False),
        "columns.json": json.dumps(result.columns, indent=2),
        "report.json": json.dumps(result.report, indent=2, default=str),
    }
    _state.clear()
    _state["files"] = files
    _state["columns"] = result.columns
    # the dashboard and the assistant read the cleaned data exactly as a downloaded clean.csv would be read
    _state["df"] = profiling.read_csv_bytes(files["clean.csv"].encode("utf-8"))
    return {
        "report": result.report,
        "columns": result.columns,
        "preview": json.loads(result.clean.head(20).to_json(orient="records")),
        "files": list(FILE_NAMES),
    }


def get_file(name: str) -> str:
    """Text of one of the four result files. Only these fixed names are available."""
    if name not in FILE_NAMES or name not in _state.get("files", {}):
        return ""
    return _state["files"][name]


def _described():
    if "df" not in _state:
        raise EngineError("Clean a file first.")
    return _state["df"], dashboard.check_description(_state["df"], _state["columns"])


@_safe("A dashboard could not be built from this file.")
def build_dashboard():
    df, columns = _described()
    return dashboard.build_dashboard(df, columns)


def _table():
    if "table" not in _state:
        df, columns = _described()
        _state["table"] = asking.build_table(df, columns)
    return _state["table"]


@_safe("That question could not be answered.")
def ask_begin(question: str):
    """Step 1 of a question: the prompt and schema the page should send to the model."""
    _, catalog = _table()
    return asking.begin(question, catalog)


@_safe("That question could not be answered.")
def ask_finish(question: str, raw_plan: str):
    """Step 2: check the model's plan, run it on the data, and return the numbers."""
    sales, catalog = _table()
    return asking.finish(question, raw_plan, sales, catalog)
