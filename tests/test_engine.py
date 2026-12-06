"""The browser engine's JSON interface, tested with ordinary Python. Run: python -m pytest tests"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

import engine  # noqa: E402

RAW = (ROOT / "sample-data" / "dirty_cafe_sales.csv").read_bytes()
RULES = json.dumps(["product:Total Spent=Quantity*Price Per Unit", "fixed_price:Item->Price Per Unit"])


@pytest.fixture(autouse=True)
def fresh():
    engine.reset()
    yield
    engine.reset()


def call(fn, *args):
    out = json.loads(fn(*args))
    return out


def test_profile_returns_columns_and_rules():
    out = call(engine.profile, RAW)
    assert out["rows"] == 10000 and len(out["columns"]) == 8
    assert {r["kind"] for r in out["suggested_rules"]} == {"product_relationship", "fixed_price_per_item"}


def test_profile_accepts_a_role_correction():
    out = call(engine.profile, RAW, json.dumps({"Item": "other"}))
    assert next(c for c in out["columns"] if c["name"] == "Item")["role"] == "other"


def test_clean_matches_the_hand_built_pipeline():
    out = call(engine.clean, RAW, RULES)
    r = out["report"]
    assert (r["rows_clean"], r["rows_rejected"]) == (9974, 26)
    assert out["files"] == ["clean.csv", "rejected.csv", "columns.json", "report.json"]
    assert engine.get_file("clean.csv").count("\n") == 9975  # header + rows


def test_without_confirmation_nothing_is_rebuilt():
    out = call(engine.clean, RAW, "[]")
    assert out["report"]["rows_rejected"] > 1000


def test_dashboard_reads_the_cleaned_data():
    call(engine.clean, RAW, RULES)
    d = call(engine.build_dashboard)
    assert d["kpis"][0]["value"] == 89042.0
    assert {c["id"] for c in d["charts"]} >= {"trend", "weekday", "top_items"}


def test_dashboard_before_cleaning_is_a_readable_error():
    assert call(engine.build_dashboard) == {"error": "Clean a file first."}


def test_only_the_four_fixed_files_can_be_fetched():
    call(engine.clean, RAW, RULES)
    for bad in ("../secret", "clean.csv/../x", "main.py", ""):
        assert engine.get_file(bad) == ""
    assert engine.get_file("report.json").startswith("{")


def test_files_are_forgotten_on_reset():
    call(engine.clean, RAW, RULES)
    engine.reset()
    assert engine.get_file("clean.csv") == ""
    assert call(engine.ask_begin, "anything")["error"] == "Clean a file first."


@pytest.mark.parametrize("data,message", [(b"", "empty"), (b"   \n", "empty"), (b"x" * (5 * 1024 * 1024 + 1), "larger than 5 MB")])
def test_bad_files_give_readable_errors(data, message):
    assert message in call(engine.profile, data)["error"]


def test_garbage_does_not_crash():
    assert "error" in call(engine.profile, b"\x00\x01\x02 not a table")


def test_bad_json_arguments_are_refused():
    assert "valid JSON" in call(engine.clean, RAW, "{not json")["error"]
    assert "JSON list" in call(engine.clean, RAW, '{"a":"b"}')["error"]
    assert "short text" in call(engine.clean, RAW, json.dumps(["x" * 300]))["error"]


def test_asking_two_step_round_trip_without_any_model():
    call(engine.clean, RAW, RULES)
    started = call(engine.ask_begin, "best seller?")
    assert "<question>best seller?</question>" in started["prompt"] and "properties" in started["schema"]
    plan = json.dumps({"answerable": True, "measure": "revenue", "group_by": "item", "limit": 3})
    done = call(engine.ask_finish, "best seller?", plan)
    assert done["rows"][0] == {"label": "Salad", "value": 19095.0}
    assert len(done["rows"]) == 3 and "Revenue by Item" in done["description"]
    assert done["fallback"].startswith("Revenue is highest for Salad")
    assert "Table:" in done["answer_prompt"]


def test_unsafe_plans_come_back_as_errors():
    call(engine.clean, RAW, RULES)
    out = call(engine.ask_finish, "q", json.dumps({"answerable": True, "group_by": "x; DROP"}))
    assert "break the numbers down" in out["error"]
    assert "understand" in call(engine.ask_finish, "q", "SELECT 1")["error"]


def test_accepts_a_javascript_style_buffer():
    class Proxy:  # what Pyodide hands over for a Uint8Array
        def __init__(self, b): self.b = b
        def to_py(self): return memoryview(self.b)
    assert call(engine.profile, Proxy(RAW))["rows"] == 10000
