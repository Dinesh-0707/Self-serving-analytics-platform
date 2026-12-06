"""Tests for Stage 2 (the dashboard builder). Run:  python -m pytest tests"""
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "backend"))

import dashboard as db  # noqa: E402
import generic_clean as gc  # noqa: E402
import profiling as pf  # noqa: E402
import run_pipeline as rp  # noqa: E402
from app import main  # noqa: E402

RAW = ROOT / "sample-data" / "dirty_cafe_sales.csv"


def desc(df, **roles):
    """Column description from {role: column name}."""
    by_col = {v: k for k, v in roles.items()}
    return [{"name": c, "role": by_col.get(c, "other"), "type": "text"} for c in df.columns]


def kpi(out, key):
    return next(k["value"] for k in out["kpis"] if k["id"] == key)


def chart(out, cid):
    return next(c for c in out["charts"] if c["id"] == cid)


def shop(days=400, per_day=3, seed=1, start="2023-01-01"):
    rng = np.random.default_rng(seed)
    n = days * per_day
    qty = rng.integers(1, 5, n)
    price = rng.choice([2.0, 3.0, 5.0], n)
    dates = pd.date_range(start, periods=days).repeat(per_day)
    return pd.DataFrame({
        "ID": [f"T{i}" for i in range(n)],
        "Day": dates.strftime("%Y-%m-%d"),
        "Product": rng.choice(["Tea", "Cake", "Pie", "Bun"], n),
        "Qty": qty.astype(str), "Price": price.astype(str), "Amount": (qty * price).astype(str),
        "Pay": rng.choice(["Cash", "Card"], n),
    })


FULL = dict(id="ID", date="Day", item="Product", quantity="Qty", **{"unit price": "Price"},
            total="Amount", payment="Pay")


# ---------- the cafe file, end to end ----------

@pytest.fixture(scope="module")
def cafe():
    raw = pf.read_csv_bytes(RAW.read_bytes())
    ids = [r["id"] for r in pf.profile_dataframe(raw)["suggested_rules"]]
    res = gc.clean_dataframe(raw, confirmed_rules=ids)
    return db.build_dashboard(res.clean.astype("string"), db.check_description(res.clean, res.columns))


def test_cafe_headline_numbers(cafe):
    assert kpi(cafe, "total") == 89042.0 and kpi(cafe, "transactions") == 9974
    assert kpi(cafe, "average") == 8.93 and kpi(cafe, "period") == "2023-01-01 to 2023-12-31"


def test_cafe_monthly_revenue_matches_the_hand_built_kpis(cafe, tmp_path):
    (tmp_path / "sample-data").mkdir()
    (tmp_path / "sample-data" / "dirty_cafe_sales.csv").write_bytes(RAW.read_bytes())
    old = rp.run_pipeline(__import__("clean_data").CAFE_CONFIG, tmp_path)["kpis"]["revenue_by_month"]
    assert [(r["month"], r["revenue"]) for r in old] == [(d["label"], d["value"]) for d in chart(cafe, "trend")["data"]]


def test_cafe_charts_and_readable_ids(cafe):
    assert [c["id"] for c in cafe["charts"]] == ["trend", "weekday", "top_items", "by_payment", "by_location"]
    assert [d["label"] for d in chart(cafe, "weekday")["data"]][0] == "Monday"
    items = chart(cafe, "top_items")
    assert items["data"][0]["label"] == "Salad" and "Unknown" not in {d["label"] for d in items["data"]}


def test_cafe_insights_are_the_findings_we_found_by_hand(cafe):
    text = " ".join(cafe["insights"])
    assert "Best month: 2023-06" in text and "spread evenly" in text
    assert "Coffee sells the most units" in text and "ranks 6 of 8" in text
    assert "31.2% of revenue has no recorded 'Payment Method'" in text


def test_fixed_helper_column_is_not_charted(cafe):
    assert all("date_missing" not in c["title"] for c in cafe["charts"])


# ---------- it adapts to what exists ----------

def test_no_date_column_means_no_time_charts_and_says_why():
    df = shop().drop(columns=["Day"])
    out = db.build_dashboard(df, desc(df, **{k: v for k, v in FULL.items() if k != "date"}))
    assert {"trend", "weekday"}.isdisjoint(c["id"] for c in out["charts"])
    assert any("No date column" in s["reason"] for s in out["skipped"])
    assert "top_items" in {c["id"] for c in out["charts"]}


def test_no_money_columns_counts_rows_instead():
    df = shop().drop(columns=["Qty", "Price", "Amount"])
    out = db.build_dashboard(df, desc(df, id="ID", date="Day", item="Product", payment="Pay"))
    assert out["measure"] == "Transactions" and kpi(out, "total") == len(df)
    assert any("rows are counted" in s["reason"] for s in out["skipped"])


def test_revenue_is_worked_out_from_quantity_and_price_when_there_is_no_total():
    df = shop(60)
    out = db.build_dashboard(df, desc(df, **{k: v for k, v in FULL.items() if k != "total"}))
    expected = (df["Qty"].astype(float) * df["Price"].astype(float)).sum()
    assert kpi(out, "total") == expected
    assert any("worked out as" in n for n in out["notes"])


def test_no_item_column_skips_top_items_only():
    df = shop(60)
    out = db.build_dashboard(df, desc(df, **{k: v for k, v in FULL.items() if k != "item"}))
    assert "top_items" not in {c["id"] for c in out["charts"]} and "trend" in {c["id"] for c in out["charts"]}


def test_several_lines_per_invoice_count_as_one_transaction():
    df = shop(40)
    df["ID"] = [f"INV{i // 4}" for i in range(len(df))]
    out = db.build_dashboard(df, desc(df, **FULL))
    assert kpi(out, "transactions") == len(df) // 4
    assert any("share an ID" in n for n in out["notes"])


def test_short_spans_are_shown_per_day_and_long_ones_per_month():
    short = db.build_dashboard(shop(30), desc(shop(30), **FULL))
    long = db.build_dashboard(shop(400), desc(shop(400), **FULL))
    assert chart(short, "trend")["title"].endswith("per day") and len(chart(short, "trend")["data"][0]["label"]) == 10
    assert chart(long, "trend")["title"].endswith("per month") and len(chart(long, "trend")["data"][0]["label"]) == 7


def test_a_partial_first_and_last_month_are_flagged_and_not_called_best_or_worst():
    df = shop(80, start="2023-01-20")
    out = db.build_dashboard(df, desc(df, **FULL))
    assert any("part of the month" in n for n in out["notes"])
    labels = [d["label"] for d in chart(out, "trend")["data"]]
    for line in out["insights"]:
        if line.startswith("Best month"):
            assert labels[0] not in line and labels[-1] not in line


def test_weekday_pattern_is_only_claimed_when_it_is_there():
    df = shop(140)
    df["Qty"], df["Price"], df["Amount"] = "2", "3.0", "6.0"  # every sale identical: no weekday pattern
    flat = db.build_dashboard(df, desc(df, **FULL))
    busy = df.copy()
    saturday = pd.to_datetime(busy["Day"]).dt.dayofweek == 5
    busy.loc[saturday, "Amount"] = (busy.loc[saturday, "Amount"].astype(float) * 3).astype(str)
    out = db.build_dashboard(busy, desc(busy, **FULL))
    assert any("Saturday is the busiest weekday" in i for i in out["insights"])
    assert any("spread evenly" in i and "0.0%" in i for i in flat["insights"])
    assert not any("busiest weekday" in i for i in flat["insights"])


def test_many_items_show_the_top_ten_and_say_how_many_there_are():
    df = shop(120)
    df["Product"] = [f"item{i % 25}" for i in range(len(df))]
    out = db.build_dashboard(df, desc(df, **FULL))
    top = chart(out, "top_items")
    assert len(top["data"]) == 10 and top["total_items"] == 25


# ---------- bad or hostile input ----------

def test_column_names_never_reach_the_sql():
    df = shop(60).rename(columns={"Pay": 'x"; DROP TABLE sales;--', "Product": "it's 'quoted'", "Day": "日付"})
    d = desc(df, id="ID", date="日付", item="it's 'quoted'", quantity="Qty", total="Amount",
             payment='x"; DROP TABLE sales;--', **{"unit price": "Price"})
    out = db.build_dashboard(df, d)
    assert any(c["title"].endswith('x"; DROP TABLE sales;--') for c in out["charts"])
    assert kpi(out, "total") > 0


def test_a_text_column_marked_as_total_is_not_used():
    df = shop(60)
    df["Amount"] = ["lots", "few"] * (len(df) // 2)
    out = db.build_dashboard(df, desc(df, **FULL))
    assert any("does not hold numbers" in s["reason"] for s in out["skipped"])
    assert out["measure"] == "Revenue" and kpi(out, "total") == (df["Qty"].astype(float) * df["Price"].astype(float)).sum()


def test_a_date_column_that_is_not_dates_is_skipped():
    df = shop(60)
    df["Day"] = ["soon", "later"] * (len(df) // 2)
    out = db.build_dashboard(df, desc(df, **FULL))
    assert "trend" not in {c["id"] for c in out["charts"]}
    assert any("does not hold dates" in s["reason"] for s in out["skipped"])


def test_empty_and_unusable_tables_raise_clear_errors():
    with pytest.raises(db.DashboardError):
        db.build_dashboard(pd.DataFrame({"a": []}), [])
    # quantity known on some rows and price on the others, so no row has both: no usable amount
    df = shop(10)
    half = len(df) // 2
    df.iloc[:half, df.columns.get_loc("Price")] = ""
    df.iloc[half:, df.columns.get_loc("Qty")] = ""
    with pytest.raises(db.DashboardError):
        db.build_dashboard(df, desc(df, quantity="Qty", **{"unit price": "Price"}))


def test_money_columns_that_are_completely_empty_fall_back_to_counting_rows():
    df = shop(10)
    df["Amount"], df["Qty"], df["Price"] = "", "", ""
    out = db.build_dashboard(df, desc(df, **FULL))
    assert out["measure"] == "Transactions" and kpi(out, "total") == len(df)


def test_bad_descriptions_are_refused_and_unknown_names_ignored():
    df = shop(10)
    with pytest.raises(db.DashboardError):
        db.check_description(df, [{"name": "Qty", "role": "banana"}])
    with pytest.raises(db.DashboardError):
        db.check_description(df, "nope")
    kept = db.check_description(df, [{"name": "Qty", "role": "quantity"}, {"name": "Ghost", "role": "total"}])
    assert [c["name"] for c in kept] == ["Qty"]


def test_input_is_not_modified_and_output_is_json_safe():
    df = shop(60)
    before = df.copy()
    out = db.build_dashboard(df, desc(df, **FULL))
    pd.testing.assert_frame_equal(df, before)
    json.dumps(out)


# ---------- the endpoints ----------

@pytest.fixture()
def client():
    main.store.clear()
    with TestClient(main.app) as c:
        yield c
    main.store.clear()


def clean_via_api(client):
    ids = [r["id"] for r in client.post("/api/profile", files={"file": ("d.csv", RAW.read_bytes(), "text/csv")}).json()["suggested_rules"]]
    return client.post("/api/clean", files={"file": ("d.csv", RAW.read_bytes(), "text/csv")},
                       data={"confirmed_rules": json.dumps(ids)}).json()


def test_stage_1_result_flows_into_stage_2_without_re_uploading(client):
    cleaned = clean_via_api(client)
    out = client.get(f"/api/clean/{cleaned['session_id']}/dashboard")
    assert out.status_code == 200
    assert kpi(out.json(), "total") == 89042.0


def test_dashboard_from_the_two_downloaded_files(client):
    cleaned = clean_via_api(client)
    csv = client.get(cleaned["files"]["clean.csv"]).content
    cols = client.get(cleaned["files"]["columns.json"]).text
    r = client.post("/api/dashboard", files={"file": ("clean.csv", csv, "text/csv")}, data={"columns": cols})
    assert r.status_code == 200 and kpi(r.json(), "total") == 89042.0
    assert main.store.get(cleaned["session_id"]) is not None
    assert len(main.store._sessions) == 1  # building a dashboard stored nothing new


def test_dashboard_without_a_description_works_it_out_from_the_data(client):
    cleaned = clean_via_api(client)
    csv = client.get(cleaned["files"]["clean.csv"]).content
    r = client.post("/api/dashboard", files={"file": ("clean.csv", csv, "text/csv")})
    assert r.status_code == 200 and kpi(r.json(), "total") == 89042.0
    assert all("date_missing" not in c["title"] for c in r.json()["charts"])


def test_owner_can_correct_a_column_meaning_for_the_dashboard(client):
    csv = shop(60).to_csv(index=False).encode()
    r = client.post("/api/dashboard", files={"file": ("s.csv", csv, "text/csv")},
                    data={"role_overrides": json.dumps({"Price": "other"})})
    assert r.status_code == 200 and "unit price" not in r.json()["columns_used"]


def test_dashboard_endpoint_validates_everything(client):
    f = {"file": ("c.csv", shop(30).to_csv(index=False).encode(), "text/csv")}
    assert client.post("/api/dashboard", files=f, data={"columns": "not json"}).status_code == 422
    assert client.post("/api/dashboard", files=f, data={"columns": '{"a":1}'}).status_code == 422
    assert client.post("/api/dashboard", files=f, data={"columns": '[{"name":"Qty","role":"banana"}]'}).status_code == 422
    assert client.post("/api/dashboard", files=f, data={"role_overrides": '{"Nope":"total"}'}).status_code == 422
    assert client.post("/api/dashboard", files={"file": ("a.txt", b"x", "text/plain")}).status_code == 415
    assert client.post("/api/dashboard", files={"file": ("a.csv", b"  ", "text/csv")}).status_code == 422
    big = client.post("/api/dashboard", files={"file": ("a.csv", b"x" * (main.MAX_UPLOAD_BYTES + 5), "text/csv")})
    assert big.status_code == 413
    junk = client.post("/api/dashboard", files={"file": ("a.csv", b"\x00\x01\xff\xfe\x00", "text/csv")})
    assert "Traceback" not in junk.text and str(ROOT) not in junk.text


def test_unknown_or_expired_clean_session_gives_404(client):
    assert client.get("/api/clean/doesnotexist/dashboard").status_code == 404


def test_the_demo_is_computed_once(client):
    main._demo_payload.cache_clear()
    a, b = client.get("/api/demo").json(), client.get("/api/demo").json()
    assert a == b and main._demo_payload.cache_info().hits >= 1
