"""Tests for the cleaning steps. Run:  python -m pytest tests"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import clean_data as cd  # noqa: E402


def test_placeholders_become_missing():
    df = pd.DataFrame({"a": ["x", "ERROR", "unknown", " "]}, dtype="string")
    df = cd.standardise_text(df, ["a"])
    df, counts = cd.placeholders_to_null(df, ["ERROR", "UNKNOWN", ""])
    assert df["a"].isna().sum() == 3
    assert counts["a"] == 3


def test_total_is_rebuilt_from_quantity_and_price():
    df = pd.DataFrame({"item": ["Tea"], "q": [2.0], "p": [1.5], "t": [float("nan")]})
    df, rec = cd.recover_values(df, "item", "q", "p", "t", {"Tea": 1.5})
    assert df.loc[0, "t"] == 3.0
    assert rec["total_from_qty_price"] == 1


def test_item_is_not_guessed_when_price_is_shared():
    # 3.0 belongs to both Cake and Juice, so the item must stay missing
    df = pd.DataFrame({"item": [pd.NA], "q": [2.0], "p": [3.0], "t": [6.0]})
    df, _ = cd.recover_values(df, "item", "q", "p", "t", {"Cake": 3.0, "Juice": 3.0})
    assert pd.isna(df.loc[0, "item"])


def test_item_is_recovered_when_price_is_unique():
    df = pd.DataFrame({"item": [pd.NA], "q": [2.0], "p": [5.0], "t": [10.0]})
    df, _ = cd.recover_values(df, "item", "q", "p", "t", {"Salad": 5.0, "Cake": 3.0})
    assert df.loc[0, "item"] == "Salad"


def test_quantity_only_filled_when_it_divides_evenly():
    df = pd.DataFrame({"item": ["Cake"], "q": [float("nan")], "p": [3.0], "t": [10.0]})
    df, _ = cd.recover_values(df, "item", "q", "p", "t", {"Cake": 3.0})
    assert pd.isna(df.loc[0, "q"])


def test_rows_missing_money_fields_are_rejected_with_reason():
    df = pd.DataFrame({"q": [1.0, float("nan")], "p": [2.0, 2.0], "t": [2.0, float("nan")]})
    good, bad = cd.split_rejected(df, ["q", "p", "t"])
    assert len(good) == 1 and len(bad) == 1
    assert "q" in bad["reject_reason"].iloc[0]


def test_quality_gate_stops_the_pipeline_on_too_many_rejected_rows():
    import pytest
    import flow  # noqa: E402

    ok = {"rows_in": 100, "rows_rejected": 2,
          "rule_checks": {"non_positive_quantity": 0, "non_positive_price": 0, "total_not_qty_x_price": 0}}
    flow.quality_gate.fn(ok)  # passes quietly

    too_many = {**ok, "rows_rejected": 20}
    with pytest.raises(ValueError):
        flow.quality_gate.fn(too_many)

    broken_rule = {**ok, "rule_checks": {**ok["rule_checks"], "total_not_qty_x_price": 3}}
    with pytest.raises(ValueError):
        flow.quality_gate.fn(broken_rule)
