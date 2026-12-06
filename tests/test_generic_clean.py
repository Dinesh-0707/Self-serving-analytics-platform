"""Tests for Stage 1 (generic cleaning). Run:  python -m pytest tests"""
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

import generic_clean as gc  # noqa: E402
import profiling as pf  # noqa: E402
from app import main  # noqa: E402

RAW = ROOT / "sample-data" / "dirty_cafe_sales.csv"


@pytest.fixture(scope="module")
def cafe_df():
    return pf.read_csv_bytes(RAW.read_bytes())


@pytest.fixture(scope="module")
def cafe_rules(cafe_df):
    return [r["id"] for r in pf.profile_dataframe(cafe_df)["suggested_rules"]]


def shop(rows=120, seed=2):
    """A small shop file in a layout unlike the cafe one."""
    rng = np.random.default_rng(seed)
    qty = rng.integers(1, 6, rows)
    price = rng.choice([2.0, 3.5, 5.0], rows)
    return pd.DataFrame({
        "Receipt": [f"{i:06d}" for i in range(rows)],
        "Product": rng.choice(["Tea", "Cake", "Pie"], rows),
        "Qty": qty, "Price": price, "Amount": qty * price,
        "Sold On": pd.date_range("2024-02-01", periods=rows).strftime("%Y-%m-%d"),
    }).astype(str)


# ---------- the cafe file: must match the hand-built cafe pipeline ----------

def test_confirmed_rules_reproduce_the_cafe_pipeline_exactly(cafe_df, cafe_rules):
    res = gc.clean_dataframe(cafe_df, confirmed_rules=cafe_rules)
    assert (res.report["rows_clean"], res.report["rows_rejected"]) == (9974, 26)
    assert res.clean["Total Spent"].astype(float).sum() == 89042.0
    assert res.report["values_recovered"]["Item from Price Per Unit"] == 489
    assert res.report["rows_without_date"] == 460


def test_without_confirmation_nothing_is_rebuilt(cafe_df):
    res = gc.clean_dataframe(cafe_df)
    assert res.report["values_recovered"] == {}
    assert res.report["rules_applied"] == []
    assert res.report["rows_rejected"] == 1456  # blanks stay blank, so more rows are unusable


def test_unknown_rule_ids_are_ignored_and_reported(cafe_df):
    res = gc.clean_dataframe(cafe_df, confirmed_rules=["made-up-rule"])
    assert res.report["rules_ignored"] == ["made-up-rule"]
    assert res.report["values_recovered"] == {}


def test_each_rule_can_be_confirmed_on_its_own(cafe_df):
    only_product = [r["id"] for r in pf.profile_dataframe(cafe_df)["suggested_rules"]
                    if r["kind"] == "product_relationship"]
    res = gc.clean_dataframe(cafe_df, confirmed_rules=only_product)
    assert "Item from Price Per Unit" not in res.report["values_recovered"]
    assert "Total Spent from Quantity x Price Per Unit" in res.report["values_recovered"]


def test_input_frame_is_not_modified(cafe_df, cafe_rules):
    before = cafe_df.copy()
    gc.clean_dataframe(cafe_df, confirmed_rules=cafe_rules)
    pd.testing.assert_frame_equal(cafe_df, before)


def test_clean_output_obeys_the_business_rule(cafe_df, cafe_rules):
    c = gc.clean_dataframe(cafe_df, confirmed_rules=cafe_rules).clean
    q, p_, t = (c[x].astype(float) for x in ("Quantity", "Price Per Unit", "Total Spent"))
    assert ((q * p_ - t).abs() < 1e-9).all()
    assert not c[["Quantity", "Price Per Unit", "Total Spent"]].isna().any().any()


# ---------- other layouts ----------

def test_another_layout_is_cleaned_with_the_same_code():
    df = shop()
    df.loc[3, "Amount"] = "N/A"
    df.loc[4, "Qty"] = "ERROR"
    df.loc[5, "Product"] = ""
    ids = [r["id"] for r in pf.profile_dataframe(df)["suggested_rules"]]
    res = gc.clean_dataframe(df, confirmed_rules=ids)
    assert res.report["rows_rejected"] == 0
    assert res.report["placeholders_to_blank"]["Amount"] == 1
    assert len(res.clean) == len(df)
    assert res.clean.loc[3, "Amount"] == float(df.loc[3, "Qty"]) * float(df.loc[3, "Price"])


def test_ids_keep_their_leading_zeros():
    res = gc.clean_dataframe(shop())
    assert res.clean["Receipt"].iloc[0] == "000000"
    assert res.clean["Receipt"].iloc[7] == "000007"


def test_repeated_ids_are_reported_but_never_dropped():
    df = shop(60)
    df.loc[10, "Receipt"] = df.loc[9, "Receipt"]  # same invoice, a second line
    res = gc.clean_dataframe(df)
    assert res.report["repeated_ids"] == 1
    assert len(res.clean) == 60


def test_exact_duplicate_rows_are_removed():
    df = shop(60)
    df = pd.concat([df, df.iloc[[2]]], ignore_index=True)
    res = gc.clean_dataframe(df)
    assert res.report["duplicate_rows_removed"] == 1 and len(res.clean) == 60


def test_currency_and_dates_are_standardised():
    df = shop(60)
    df["Price"] = [f"${float(x):,.2f}" for x in df["Price"]]
    df["Sold On"] = pd.to_datetime(df["Sold On"]).dt.strftime("%d %b %Y")
    res = gc.clean_dataframe(df)
    assert res.clean["Sold On"].iloc[0] == "2024-02-01"
    assert float(res.clean["Price"].iloc[0]) in (2.0, 3.5, 5.0)


def test_time_of_day_is_kept_when_the_date_has_one():
    df = shop(40)
    df["Sold On"] = pd.date_range("2024-02-01 08:30", periods=40, freq="h").strftime("%Y-%m-%d %H:%M")
    res = gc.clean_dataframe(df)
    assert res.clean["Sold On"].iloc[1] == "2024-02-01 09:30:00"


def test_extra_placeholder_chosen_by_the_owner():
    df = shop(60)
    df.loc[2, "Qty"] = "n.a."
    kept = gc.clean_dataframe(df)
    assert kept.report["unparseable_to_blank"].get("Qty") == 1
    chosen = gc.clean_dataframe(df, treat_as_blank=["n.a."])
    assert chosen.report["placeholders_to_blank"]["Qty"] == 1
    assert "Qty" not in chosen.report["unparseable_to_blank"]


def test_owner_can_correct_a_role_and_it_is_used():
    rng = np.random.default_rng(5)
    df = pd.DataFrame({"x": [str(v) for v in rng.integers(10, 99, 80)],
                       "y": rng.choice(["a", "b"], 80), "z": [str(i) for i in range(80)]})
    df.loc[1, "x"] = ""
    res = gc.clean_dataframe(df, role_overrides={"x": "total"})
    assert {c["name"]: c["role"] for c in res.columns}["x"] == "total"
    assert res.report["rows_rejected"] == 1  # the row with no total is unusable


def test_bad_role_override_is_refused_clearly():
    with pytest.raises(pf.ProfileError):
        gc.clean_dataframe(shop(40), role_overrides={"Qty": "banana"})
    with pytest.raises(pf.ProfileError):
        gc.clean_dataframe(shop(40), role_overrides={"No such column": "total"})


def test_missing_categories_are_labelled_but_customers_are_not():
    df = shop(60)
    df.loc[0, "Product"] = ""
    df["Customer"] = [f"C{i % 9}" for i in range(60)]
    df.loc[1, "Customer"] = ""
    res = gc.clean_dataframe(df)
    assert res.clean.loc[0, "Product"] == "Unknown"
    assert pd.isna(res.clean.loc[1, "Customer"])


def test_zero_and_negative_values_warn_but_stay():
    df = shop(60)
    df.loc[0, "Qty"], df.loc[0, "Amount"] = "-1", "-3.0"
    res = gc.clean_dataframe(df)
    assert any("zero or negative" in w for w in res.report["warnings"])
    assert len(res.clean) == 60


def test_column_description_matches_the_clean_table(cafe_df, cafe_rules):
    res = gc.clean_dataframe(cafe_df, confirmed_rules=cafe_rules)
    assert [c["name"] for c in res.columns] == list(res.clean.columns)
    assert {c["role"] for c in res.columns} >= {"total", "quantity", "unit price", "date"}


def test_a_file_with_no_money_columns_still_cleans():
    df = pd.DataFrame({"name": [f"n{i}" for i in range(30)], "note": ["x", "", "n/a"] * 10})
    res = gc.clean_dataframe(df)
    assert res.report["rows_rejected"] == 0 and len(res.clean) == 30


def test_identical_rows_are_kept_when_there_is_no_id_column():
    # two teas bought at the same price look identical, and both are real sales
    df = pd.DataFrame({"Item": ["Tea", "Tea", "Cake"] * 20, "Qty": ["1", "1", "2"] * 20,
                       "Price": ["2.0", "2.0", "3.0"] * 20})
    res = gc.clean_dataframe(df)
    assert len(res.clean) == 60 and res.report["identical_rows_kept"] == 58
    assert any("exact copies" in w for w in res.report["warnings"])


# ---------- the endpoints ----------

@pytest.fixture()
def client():
    main.store.clear()
    with TestClient(main.app) as c:
        yield c
    main.store.clear()


def post_clean(client, content=None, name="data.csv", **fields):
    content = RAW.read_bytes() if content is None else content
    return client.post("/api/clean", files={"file": (name, content, "text/csv")}, data=fields)


def rule_ids(client):
    r = client.post("/api/profile", files={"file": ("d.csv", RAW.read_bytes(), "text/csv")})
    return [x["id"] for x in r.json()["suggested_rules"]]


def test_clean_endpoint_applies_confirmed_rules_and_offers_downloads(client):
    r = post_clean(client, confirmed_rules=json.dumps(rule_ids(client)))
    assert r.status_code == 201
    body = r.json()
    assert (body["report"]["rows_clean"], body["report"]["rows_rejected"]) == (9974, 26)
    assert len(body["preview"]) == 20 and set(body["files"]) == set(gc.OUTPUT_FILES)
    sid = body["session_id"]
    csv = client.get(body["files"]["clean.csv"])
    assert csv.status_code == 200 and csv.text.startswith("Transaction ID,Item,Quantity")
    assert len(csv.text.splitlines()) == 9975
    cols = client.get(f"/api/clean/{sid}/files/columns.json").json()
    assert {c["role"] for c in cols} >= {"total", "date"}


def test_clean_without_rules_does_not_rebuild_anything(client):
    body = post_clean(client).json()
    assert body["report"]["values_recovered"] == {} and body["report"]["rows_rejected"] == 1456


def test_only_the_four_fixed_files_can_be_downloaded(client):
    sid = post_clean(client).json()["session_id"]
    for bad in ("secret.txt", "..%2F..%2Fetc%2Fpasswd", "clean.csv.bak", "CLEAN.CSV"):
        assert client.get(f"/api/clean/{sid}/files/{bad}").status_code == 404
    assert client.get("/api/clean/nosuchsession/files/clean.csv").status_code == 404


def test_cleaned_files_are_deleted_with_the_session(client):
    body = post_clean(client).json()
    folder = main.store.get(body["session_id"]).folder
    assert (folder / "clean.csv").exists()
    assert client.delete(f"/api/sessions/{body['session_id']}").status_code == 204
    assert not folder.exists()
    assert client.get(body["files"]["clean.csv"]).status_code == 404


def test_clean_endpoint_validates_its_form_fields(client):
    assert post_clean(client, confirmed_rules="not json").status_code == 422
    assert post_clean(client, confirmed_rules='{"a": 1}').status_code == 422
    assert post_clean(client, role_overrides="[1]").status_code == 422
    assert post_clean(client, treat_as_blank=json.dumps(["x"] * 60)).status_code == 422
    assert post_clean(client, role_overrides='{"Quantity": "banana"}').status_code == 422
    assert post_clean(client, role_overrides='{"Nope": "total"}').status_code == 422


def test_clean_endpoint_rejects_bad_uploads(client):
    assert post_clean(client, b"x", name="a.txt").status_code == 415
    assert post_clean(client, b"  ").status_code == 422
    assert post_clean(client, b"x" * (main.MAX_UPLOAD_BYTES + 5)).status_code == 413
    garbage = post_clean(client, b"\x00\x01\xff\xfe\x00")
    assert "Traceback" not in garbage.text and str(ROOT) not in garbage.text


def test_failed_cleaning_leaves_no_folder_behind(client):
    before = len(list(Path("/tmp").glob("ws_*")))
    post_clean(client, b"\x00\x01\xff\xfe\x00")
    post_clean(client, role_overrides='{"Nope": "total"}')
    assert len(list(Path("/tmp").glob("ws_*"))) == before


def test_profile_endpoint_accepts_a_role_correction(client):
    csv = pd.DataFrame({"x": [str(i) for i in range(60)], "y": ["a", "b"] * 30}).to_csv(index=False).encode()
    r = client.post("/api/profile", files={"file": ("d.csv", csv, "text/csv")},
                    data={"role_overrides": '{"x": "total"}'})
    assert {c["name"]: c["role"] for c in r.json()["columns"]}["x"] == "total"
    assert {c["name"]: c["role_confidence"] for c in r.json()["columns"]}["x"] == "confirmed"
