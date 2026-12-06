"""Tests for column profiling. Run:  python -m pytest tests"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "backend"))

import profiling as p  # noqa: E402
from app import main  # noqa: E402

RAW = ROOT / "sample-data" / "dirty_cafe_sales.csv"


def roles(result):
    return {c["name"]: c["role"] for c in result["columns"]}


def by_name(result):
    return {c["name"]: c for c in result["columns"]}


def grocery_like(rows=300, seed=1):
    """Different headers from the cafe file, including a column that is NOT quantity x price."""
    rng = np.random.default_rng(seed)
    unit = rng.choice([2.5, 4.0, 7.5, 12.0], rows)
    qty = rng.integers(1, 10, rows)
    cogs = unit * qty
    return pd.DataFrame({
        "Invoice ID": [f"750-{i:05d}" for i in range(rows)],
        "Branch": rng.choice(["A", "B", "C"], rows),
        "City": rng.choice(["Yangon", "Mandalay", "Naypyitaw"], rows),
        "Customer type": rng.choice(["Member", "Normal"], rows),
        "Product line": rng.choice(["Health", "Sports", "Food", "Home"], rows),
        "Unit price": unit,
        "Quantity": qty,
        "Tax 5%": cogs * 0.05,
        "Total": cogs * 1.05,
        "Date": pd.date_range("2024-01-01", periods=rows).strftime("%m/%d/%Y"),
        "Time": [f"{10 + i % 10}:{i % 60:02d}" for i in range(rows)],
        "Payment": rng.choice(["Cash", "Ewallet", "Credit card"], rows),
        "cogs": cogs,
        "Rating": rng.uniform(4, 10, rows).round(1),
    }).astype(str)


# ---------- the cafe file ----------

@pytest.fixture(scope="module")
def cafe():
    return p.profile_dataframe(p.read_csv_bytes(RAW.read_bytes()))


def test_cafe_types_and_roles(cafe):
    assert roles(cafe) == {
        "Transaction ID": "id", "Item": "item", "Quantity": "quantity",
        "Price Per Unit": "unit price", "Total Spent": "total",
        "Payment Method": "payment", "Location": "location", "Transaction Date": "date",
    }
    types = {c["name"]: c["type"] for c in cafe["columns"]}
    assert types["Quantity"] == "number" and types["Transaction Date"] == "date"
    assert types["Item"] == "category" and types["Transaction ID"] == "identifier"


def test_cafe_placeholders_and_blanks_are_counted_separately(cafe):
    item = by_name(cafe)["Item"]
    assert item["placeholders"] == {"UNKNOWN": 344, "ERROR": 292}
    assert item["empty"] == 333
    # placeholders do not stop a number column from being recognised as numbers
    assert by_name(cafe)["Quantity"]["type"] == "number"


def test_cafe_rules_are_suggested_with_evidence(cafe):
    kinds = {r["kind"]: r for r in cafe["suggested_rules"]}
    rel = kinds["product_relationship"]
    assert rel["columns"] == {"total": "Total Spent", "factors": ["Quantity", "Price Per Unit"]}
    assert rel["evidence"]["share_of_complete_rows"] == 1.0
    assert rel["would_fill"] > 0 and rel["requires_confirmation"] is True
    fixed = kinds["fixed_price_per_item"]
    assert fixed["evidence"] == {"items": 8, "items_with_one_price": 8}


def test_profiling_does_not_change_the_data():
    df = p.read_csv_bytes(RAW.read_bytes())
    before = df.copy()
    p.profile_dataframe(df)
    pd.testing.assert_frame_equal(df, before)


# ---------- other businesses ----------

def test_grocery_style_headers_are_understood():
    r = p.profile_dataframe(grocery_like())
    got = roles(r)
    assert got["Invoice ID"] == "id"
    assert got["Unit price"] == "unit price"
    assert got["Quantity"] == "quantity"
    assert got["Total"] == "total"
    assert got["Date"] == "date"
    assert got["Payment"] == "payment"
    assert got["Product line"] == "item"
    assert got["Branch"] == "location"
    assert got["Time"] == "other"  # a second date-like column must not steal the date role


def test_grocery_relation_is_found_even_though_total_includes_tax():
    r = p.profile_dataframe(grocery_like())
    relations = [x for x in r["suggested_rules"] if x["kind"] == "product_relationship"]
    assert relations[0]["columns"] == {"total": "cogs", "factors": ["Unit price", "Quantity"]}
    # Total (which includes tax) is not a clean product, so it must not be offered as one
    assert all(x["columns"]["total"] != "Total" for x in relations)


def test_meaningless_column_names_are_resolved_from_the_values():
    rng = np.random.default_rng(3)
    a = rng.integers(1, 6, 200)          # whole numbers: quantity
    b = rng.choice([1.5, 2.0, 3.25], 200)  # prices
    df = pd.DataFrame({"a": a, "b": b, "c": a * b, "d": rng.choice(["x", "y"], 200)}).astype(str)
    got = roles(p.profile_dataframe(df))
    assert got["c"] == "total" and got["a"] == "quantity" and got["b"] == "unit price"


# ---------- traps ----------

def test_weekday_names_are_not_dates():
    df = pd.DataFrame({"day": ["Monday", "Tuesday", "Friday"] * 20, "n": range(60)}).astype(str)
    assert by_name(p.profile_dataframe(df))["day"]["type"] != "date"


def test_plain_numbers_are_not_dates():
    df = pd.DataFrame({"x": [str(1000 + i) for i in range(50)], "y": ["a"] * 50})
    assert by_name(p.profile_dataframe(df))["x"]["type"] == "number"


def test_unrecognised_placeholder_in_a_number_column_is_reported():
    values = [str(i % 7 + 1) for i in range(100)]
    values[5] = values[9] = values[40] = "n.a."
    df = pd.DataFrame({"qty": values, "z": ["k"] * 100})
    col = by_name(p.profile_dataframe(df))["qty"]
    assert col["type"] == "number"
    assert col["leftover_tokens"] == {"n.a.": 3}


def test_empty_column_and_tiny_file_do_not_crash():
    df = pd.DataFrame({"a": [""] * 5, "b": ["x", "y", "z", "x", "y"]})
    r = p.profile_dataframe(df)
    assert by_name(r)["a"]["type"] == "empty"
    assert any("very few rows" in w for w in r["warnings"])
    assert any("no usable values" in w for w in r["warnings"])


def test_result_is_json_safe():
    import json
    json.dumps(p.profile_dataframe(grocery_like()))


def test_semicolon_files_and_latin1_are_read():
    text = "Name;Qty;Price\nCafé;2;3.5\nTea;1;2.0\n"
    df = p.read_csv_bytes(text.encode("latin-1"))
    assert list(df.columns) == ["Name", "Qty", "Price"] and len(df) == 2


def test_unreadable_file_raises_a_clear_error():
    with pytest.raises(p.ProfileError):
        p.read_csv_bytes(b"")


# ---------- the endpoint ----------

@pytest.fixture()
def client():
    main.store.clear()
    with TestClient(main.app) as c:
        yield c
    main.store.clear()


def post(client, content, name="data.csv"):
    return client.post("/api/profile", files={"file": (name, content, "text/csv")})


def test_profile_endpoint_returns_the_description_and_keeps_nothing(client):
    r = post(client, RAW.read_bytes())
    assert r.status_code == 200
    body = r.json()
    assert body["rows"] == 10000
    assert {c["role"] for c in body["columns"]} >= {"total", "quantity", "date"}
    assert main.store._sessions == {}  # no session was created


def test_profile_endpoint_works_on_other_layouts(client):
    csv = grocery_like().to_csv(index=False).encode()
    body = post(client, csv).json()
    assert {c["name"]: c["role"] for c in body["columns"]}["Total"] == "total"


def test_profile_endpoint_rejects_bad_uploads(client):
    assert post(client, b"hello", name="x.txt").status_code == 415
    assert post(client, b"   ").status_code == 422
    assert post(client, b"x" * (main.MAX_UPLOAD_BYTES + 5)).status_code == 413
    r = post(client, b"\x00\x01\x02\xff\xfe\x00\x00")
    assert r.status_code in (200, 422) and "Traceback" not in r.text


def test_the_only_date_column_is_the_date_whatever_it_is_called():
    df = pd.DataFrame({"When": ["2024-03-01", "03/04/2024", "5 Mar 2024", "2024/03/06"] * 20,
                       "n": [str(i) for i in range(80)]})
    col = by_name(p.profile_dataframe(df))["When"]
    assert col["role"] == "date" and col["role_confidence"] == "medium"


def test_two_unnamed_date_columns_are_not_guessed():
    dates = pd.date_range("2024-01-01", periods=60).strftime("%Y-%m-%d")
    df = pd.DataFrame({"first": dates, "second": dates, "n": [str(i) for i in range(60)]})
    assert {r for r in roles(p.profile_dataframe(df)).values()} == {"other"}


def test_currency_strings_are_read_as_numbers():
    df = pd.DataFrame({"Price": [f"${(i % 9 + 1) * 3:,}.00" for i in range(80)], "k": ["a"] * 80})
    assert by_name(p.profile_dataframe(df))["Price"]["type"] == "number"


def test_role_reasons_read_as_plain_english():
    r = p.profile_dataframe(grocery_like())
    reasons = " ".join(c["role_reason"] for c in r["columns"])
    assert "categorys" not in reasons
