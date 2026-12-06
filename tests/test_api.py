"""API tests. Run:  python -m pytest tests"""
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import main  # noqa: E402
from app.sessions import SessionStore  # noqa: E402

RAW = ROOT / "sample-data" / "dirty_cafe_sales.csv"


@pytest.fixture()
def client():
    main.store.clear()
    with TestClient(main.app) as c:
        yield c
    main.store.clear()


def upload(client, content: bytes, name="sales.csv"):
    return client.post("/api/sessions", files={"file": (name, content, "text/csv")})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_demo_returns_dashboard_data(client):
    body = client.get("/api/demo").json()
    kpis = {k["id"]: k["value"] for k in body["kpis"]}
    assert kpis["total"] == 89042.0 and kpis["transactions"] == 9974
    assert {c["id"] for c in body["charts"]} >= {"trend", "weekday", "top_items", "by_payment"}
    assert body["cleaning"]["rows_rejected"] == 26


def test_upload_runs_the_pipeline_and_returns_kpis(client):
    r = upload(client, RAW.read_bytes())
    assert r.status_code == 201
    body = r.json()
    assert body["result"]["kpis"]["totals"]["revenue"] == 89042.0
    assert body["result"]["data_quality"]["rows_rejected"] == 26
    again = client.get(f"/api/sessions/{body['session_id']}")
    assert again.status_code == 200


def test_session_ids_are_unique_and_isolated(client):
    a = upload(client, RAW.read_bytes()).json()["session_id"]
    b = upload(client, RAW.read_bytes()).json()["session_id"]
    assert a != b
    folder_a = main.store.get(a).folder
    folder_b = main.store.get(b).folder
    assert folder_a != folder_b


def test_delete_removes_the_data_and_the_folder(client):
    sid = upload(client, RAW.read_bytes()).json()["session_id"]
    folder = main.store.get(sid).folder
    assert folder.exists()
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert not folder.exists()
    assert client.get(f"/api/sessions/{sid}").status_code == 404


def test_rejects_non_csv(client):
    assert upload(client, b"hello", name="notes.txt").status_code == 415


def test_rejects_empty_file(client):
    assert upload(client, b"   ").status_code == 422


def test_rejects_file_with_wrong_columns(client):
    r = upload(client, b"a,b,c\n1,2,3\n")
    assert r.status_code == 422
    assert "missing expected columns" in r.json()["detail"]


def test_rejects_oversized_file(client):
    big = b"x" * (main.MAX_UPLOAD_BYTES + 10)
    assert upload(client, big).status_code == 413


def test_garbage_does_not_leak_internal_errors(client):
    r = upload(client, b"\x00\x01\x02\xff\xfe,,\n\x00")
    assert r.status_code == 422
    assert "Traceback" not in r.text


def test_unknown_session_is_404(client):
    assert client.get("/api/sessions/doesnotexist").status_code == 404


def test_expired_sessions_are_purged_and_their_folders_deleted():
    store = SessionStore(ttl=0)
    sid, folder = store.create_folder()
    store.save(sid, folder, {"x": 1})
    time.sleep(0.01)
    assert store.get(sid) is None
    assert not folder.exists()


def test_server_refuses_new_uploads_when_full():
    store = SessionStore(max_sessions=1)
    sid, folder = store.create_folder()
    store.save(sid, folder, {})
    assert store.has_room() is False
    store.clear()


def test_missing_columns_are_each_listed_once(client):
    detail = upload(client, b"a,b\n1,2\n").json()["detail"]
    names = detail.split(": ", 1)[1].split(", ")
    assert len(names) == len(set(names))
