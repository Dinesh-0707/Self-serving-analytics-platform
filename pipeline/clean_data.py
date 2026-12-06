"""Reusable cleaning steps for sales data.

The functions know nothing about a specific dataset. Everything specific to one
business or file lives in a config dict (see CAFE_CONFIG below), so another
dataset only needs a new config, not new code.

Run:  python pipeline/clean_data.py
"""
import json
import sys
from pathlib import Path

import pandas as pd

CAFE_CONFIG = {
    "input": "sample-data/dirty_cafe_sales.csv",
    "output_clean": "sample-data/cafe_sales_clean.csv",
    "output_rejected": "sample-data/cafe_sales_rejected.csv",
    "output_report": "sample-data/cafe_sales_cleaning_report.json",
    # Text that means "no real value" in this file.
    "placeholders": ["ERROR", "UNKNOWN", "", "N/A", "NA", "NULL"],
    # Column roles. The steps below use roles, not column names.
    "id": "Transaction ID",
    "item": "Item",
    "quantity": "Quantity",
    "unit_price": "Price Per Unit",
    "total": "Total Spent",
    "date": "Transaction Date",
    "categories": ["Item", "Payment Method", "Location"],
    "category_fill": "Unknown",
}


# ---------- generic steps ----------

def standardise_text(df, columns):
    """Trim spaces and collapse repeated spaces in text columns."""
    for col in columns:
        df[col] = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return df


def placeholders_to_null(df, placeholders):
    """Turn placeholder text such as ERROR or UNKNOWN into real missing values."""
    upper = {p.upper() for p in placeholders}
    counts = {}
    for col in df.columns:
        is_placeholder = df[col].astype("string").str.upper().isin(upper)
        counts[col] = int(is_placeholder.sum())
        df.loc[is_placeholder, col] = pd.NA
    return df, counts


def convert_types(df, numeric, dates):
    """Text to numbers and dates. Anything unparseable becomes missing, never an error."""
    for col in numeric:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in dates:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def learn_price_list(df, item, unit_price):
    """Learn item -> price from rows where both are known.

    Only items that always have exactly one price are used, so the lookup
    is learned from the data and never guessed.
    """
    known = df.dropna(subset=[item, unit_price])
    prices = known.groupby(item)[unit_price].nunique()
    stable = prices[prices == 1].index
    return known[known[item].isin(stable)].groupby(item)[unit_price].first().to_dict()


def recover_values(df, item, quantity, unit_price, total, price_list):
    """Rebuild missing values from columns that are still known.

    Relationship: total = quantity * unit_price.
    A value is only filled when it can be worked out exactly.
    """
    recovered = {"unit_price_from_item": 0, "unit_price_from_total": 0,
                 "quantity_from_total": 0, "total_from_qty_price": 0,
                 "item_from_unit_price": 0}

    # 1. unit price from item
    m = df[unit_price].isna() & df[item].notna()
    filled = df.loc[m, item].map(price_list)
    df.loc[m, unit_price] = filled
    recovered["unit_price_from_item"] = int(filled.notna().sum())

    # 2. unit price from total / quantity
    m = df[unit_price].isna() & df[total].notna() & df[quantity].notna() & (df[quantity] > 0)
    df.loc[m, unit_price] = df.loc[m, total] / df.loc[m, quantity]
    recovered["unit_price_from_total"] = int(m.sum())

    # 3. quantity from total / unit price (only when it divides evenly)
    m = df[quantity].isna() & df[total].notna() & df[unit_price].notna() & (df[unit_price] > 0)
    q = df.loc[m, total] / df.loc[m, unit_price]
    whole = (q % 1 == 0)
    df.loc[q[whole].index, quantity] = q[whole]
    recovered["quantity_from_total"] = int(whole.sum())

    # 4. total from quantity * unit price
    m = df[total].isna() & df[quantity].notna() & df[unit_price].notna()
    df.loc[m, total] = df.loc[m, quantity] * df.loc[m, unit_price]
    recovered["total_from_qty_price"] = int(m.sum())

    # 5. item from unit price, only when that price belongs to exactly one item
    price_to_items = {}
    for name, price in price_list.items():
        price_to_items.setdefault(price, []).append(name)
    unique_price = {p: names[0] for p, names in price_to_items.items() if len(names) == 1}
    m = df[item].isna() & df[unit_price].notna()
    filled = df.loc[m, unit_price].map(unique_price)
    df.loc[m, item] = filled
    recovered["item_from_unit_price"] = int(filled.notna().sum())
    return df, recovered


def fill_categories(df, columns, label):
    """Missing categories cannot be recovered, so label them instead of dropping the row.

    Dropping them would remove real revenue from the totals.
    """
    for col in columns:
        df[col] = df[col].fillna(label)
    return df


def split_rejected(df, required):
    """Rows still missing a required field go to a separate file, with the reason."""
    missing = df[required].isna()
    bad = missing.any(axis=1)
    rejected = df[bad].copy()
    rejected["reject_reason"] = missing[bad].apply(
        lambda r: "missing " + ", ".join(c for c in required if r[c]), axis=1)
    return df[~bad].copy(), rejected


def check_rules(df, quantity, unit_price, total):
    """Sanity checks that must hold on the clean output."""
    return {
        "non_positive_quantity": int((df[quantity] <= 0).sum()),
        "non_positive_price": int((df[unit_price] <= 0).sum()),
        "total_not_qty_x_price": int(((df[quantity] * df[unit_price] - df[total]).abs() > 1e-9).sum()),
    }


# ---------- pipeline ----------

def clean(config, root="."):
    root = Path(root)
    raw = pd.read_csv(root / config["input"], dtype="string")
    report = {"rows_in": len(raw)}

    df = standardise_text(raw.copy(), list(raw.columns))
    df, report["placeholders_found"] = placeholders_to_null(df, config["placeholders"])
    report["missing_before_recovery"] = {c: int(v) for c, v in df.isna().sum().items()}

    df = convert_types(df, [config["quantity"], config["unit_price"], config["total"]], [config["date"]])
    report["duplicate_rows_removed"] = int(df.duplicated().sum())
    df = df.drop_duplicates()
    report["duplicate_ids_removed"] = int(df[config["id"]].duplicated().sum())
    df = df.drop_duplicates(subset=[config["id"]])

    price_list = learn_price_list(df, config["item"], config["unit_price"])
    report["learned_price_list"] = price_list
    df, report["recovered"] = recover_values(
        df, config["item"], config["quantity"], config["unit_price"], config["total"], price_list)

    # Item is filled only after recovery, so recoverable names are not lost.
    df = fill_categories(df, config["categories"], config["category_fill"])
    df["date_missing"] = df[config["date"]].isna()

    required = [config["quantity"], config["unit_price"], config["total"]]
    clean_df, rejected = split_rejected(df, required)
    report["rows_clean"] = len(clean_df)
    report["rows_rejected"] = len(rejected)
    report["rows_clean_without_date"] = int(clean_df["date_missing"].sum())
    report["rule_checks"] = check_rules(clean_df, config["quantity"], config["unit_price"], config["total"])

    clean_df[config["quantity"]] = clean_df[config["quantity"]].astype(int)
    clean_df[config["date"]] = clean_df[config["date"]].dt.strftime("%Y-%m-%d")
    clean_df.to_csv(root / config["output_clean"], index=False)
    rejected.to_csv(root / config["output_rejected"], index=False)
    with open(root / config["output_report"], "w") as f:
        json.dump(report, f, indent=2, default=str)
    return clean_df, rejected, report


if __name__ == "__main__":
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    _, _, rep = clean(CAFE_CONFIG, root)
    print(json.dumps(rep, indent=2, default=str))
