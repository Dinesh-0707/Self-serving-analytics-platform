"""Stage 1: clean any sales CSV.

Two kinds of change are made:
  - SAFE fixes, always: trim spaces, placeholder text to blanks, text to numbers and
    dates, exact duplicate rows removed, missing categories labelled "Unknown".
  - RULES, only when the owner has confirmed them: for example "Total = Quantity x Price"
    to rebuild blanks. A rule that was not confirmed is never applied.

Nothing is guessed. A blank is filled only when it follows exactly from other columns.
The result is a clean table, the rows that could not be used (with the reason), a
report of every change, and a description of each column. That description is the
agreement Stage 2 reads.
"""
import json
import warnings
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

import profiling as pf

MONEY_ROLES = ("total", "quantity", "unit price")
LABEL_ROLES = {"item", "payment", "location"}  # missing values here are labelled, not dropped
FILL_LABEL = "Unknown"
OUTPUT_FILES = ("clean.csv", "rejected.csv", "columns.json", "report.json")


@dataclass
class CleanResult:
    clean: pd.DataFrame
    rejected: pd.DataFrame
    report: dict
    columns: list[dict]


# ---------- safe fixes ----------

def _normalise_text(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        df[col] = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
    return df


def _placeholders_to_blank(df: pd.DataFrame, extra_tokens) -> tuple[pd.DataFrame, dict]:
    tokens = {t.upper() for t in pf.KNOWN_PLACEHOLDERS} | {str(t).strip().upper() for t in extra_tokens}
    counts = {}
    for col in df.columns:
        upper = df[col].str.upper()
        is_token = upper.isin(tokens).fillna(False)
        if is_token.sum():
            counts[col] = int(is_token.sum())
        df[col] = df[col].mask(is_token | (df[col] == ""))
    return df, counts


def _to_numbers(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.str.replace(r"[£$€,\s]", "", regex=True), errors="coerce")


def _to_dates(series: pd.Series) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(series, errors="coerce", format="mixed")


def _convert_types(df, profile_cols, roles) -> tuple[pd.DataFrame, dict]:
    """Text to numbers and dates. Anything that does not fit becomes blank and is counted."""
    unparseable = {}
    for c in profile_cols:
        name, role = c["name"], roles[c["name"]]
        before = df[name].notna()
        if c["type"] == "number" and role not in ("id", "customer"):
            df[name] = _to_numbers(df[name])
        elif c["type"] == "date" and role == "date":
            df[name] = _to_dates(df[name])
        else:
            continue
        lost = int((before & df[name].isna()).sum())
        if lost:
            unparseable[name] = lost
    return df, unparseable


# ---------- rules the owner confirms ----------

def _fill(df, mask, column, values, recovered, label):
    n = int(mask.sum())
    if n:
        df.loc[mask, column] = values[mask] if hasattr(values, "loc") else values
        recovered[label] = recovered.get(label, 0) + n


def _learn_price_list(df, item, price) -> dict:
    known = df.dropna(subset=[item, price])
    per_item = known.groupby(item)[price].nunique()
    stable = per_item[per_item == 1].index
    return known[known[item].isin(stable)].groupby(item)[price].first().to_dict()


def _apply_fixed_price(df, rule, recovered, price_list, direction):
    item, price = rule["columns"]["item"], rule["columns"]["unit price"]
    if direction == "price_from_item":
        mask = df[price].isna() & df[item].notna() & df[item].isin(price_list)
        _fill(df, mask, price, df[item].map(price_list), recovered, f"{price} from {item}")
    else:  # item_from_price, only for a price that belongs to exactly one item
        owners = {}
        for name, p in price_list.items():
            owners.setdefault(p, []).append(name)
        unique = {p: names[0] for p, names in owners.items() if len(names) == 1}
        mask = df[item].isna() & df[price].notna() & df[price].isin(unique)
        _fill(df, mask, item, df[price].map(unique), recovered, f"{item} from {price}")


def _apply_product(df, rule, whole_columns, recovered):
    a, (b, c) = rule["columns"]["total"], rule["columns"]["factors"]
    A, B, C = df[a], df[b], df[c]
    # all three masks come from the data as it stands, so one fill cannot trigger another
    m_a = A.isna() & B.notna() & C.notna()
    m_b = B.isna() & A.notna() & C.notna() & (C != 0)
    m_c = C.isna() & A.notna() & B.notna() & (B != 0)
    new_a, new_b, new_c = B * C, A / C, A / B
    for col, mask, values in ((b, m_b, new_b), (c, m_c, new_c)):
        if col in whole_columns:  # a count of items must come out whole
            mask = mask & ((values % 1) == 0)
        _fill(df, mask, col, values, recovered, f"{col} from {a} and the other factor")
    _fill(df, m_a, a, new_a, recovered, f"{a} from {b} x {c}")


# ---------- the cleaner ----------

def clean_dataframe(df: pd.DataFrame, confirmed_rules=(), role_overrides=None,
                    treat_as_blank=()) -> CleanResult:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    df = df.loc[:, ~df.columns.duplicated()].astype("string")

    profile = pf.profile_dataframe(df, role_overrides=role_overrides)
    cols = profile["columns"]
    roles = {c["name"]: c["role"] for c in cols}
    types = {c["name"]: c["type"] for c in cols}
    whole = {c["name"] for c in cols if c["whole_numbers"]}
    role_col = {r: next((n for n, x in roles.items() if x == r), None) for r in set(roles.values())}
    report = {"rows_in": len(df)}

    df = _normalise_text(df)
    df, report["placeholders_to_blank"] = _placeholders_to_blank(df, treat_as_blank)
    df, report["unparseable_to_blank"] = _convert_types(df, cols, roles)

    id_col = role_col.get("id")
    notes = []
    if id_col:
        # With an ID column, a row that is an exact copy of another is a true duplicate.
        before = len(df)
        df = df.drop_duplicates()
        report["duplicate_rows_removed"] = before - len(df)
    else:
        # Without an ID, two identical rows may be two real purchases, so they are kept.
        report["duplicate_rows_removed"] = 0
        identical = int(df.duplicated().sum())
        report["identical_rows_kept"] = identical
        if identical:
            notes.append(f"{identical} rows are exact copies of another row. They were kept, because without "
                         "an ID column they could be genuine repeat purchases.")
    # Repeated IDs are only reported: one invoice can legitimately have several lines.
    report["repeated_ids"] = int(df[id_col].dropna().duplicated().sum()) if id_col else 0

    suggested = {r["id"]: r for r in profile["suggested_rules"]}
    wanted = list(dict.fromkeys(confirmed_rules))
    report["rules_applied"] = [r for r in wanted if r in suggested]
    report["rules_ignored"] = [r for r in wanted if r not in suggested]
    rules = [suggested[r] for r in report["rules_applied"]]
    fixed = [r for r in rules if r["kind"] == "fixed_price_per_item"]
    product = [r for r in rules if r["kind"] == "product_relationship"]

    recovered = {}
    price_lists = {}
    for r in fixed:  # price from item first, so the product rule has more to work with
        price_lists[r["id"]] = _learn_price_list(df, r["columns"]["item"], r["columns"]["unit price"])
        _apply_fixed_price(df, r, recovered, price_lists[r["id"]], "price_from_item")
    for r in product:
        _apply_product(df, r, whole, recovered)
    for r in fixed:
        _apply_fixed_price(df, r, recovered, price_lists[r["id"]], "item_from_price")
    report["values_recovered"] = recovered

    for name, role in roles.items():
        if (role in LABEL_ROLES and types[name] in ("category", "text")) or types[name] == "category":
            if role != "customer":
                df[name] = df[name].fillna(FILL_LABEL)

    date_col = role_col.get("date")
    if date_col and "date_missing" not in df.columns:
        df["date_missing"] = df[date_col].isna()
    report["rows_without_date"] = int(df["date_missing"].sum()) if "date_missing" in df.columns else 0

    required = [role_col[r] for r in MONEY_ROLES if role_col.get(r) and types[role_col[r]] == "number"]
    missing = df[required].isna() if required else pd.DataFrame(index=df.index)
    unusable = missing.any(axis=1) if required else pd.Series(False, index=df.index)
    rejected = df[unusable].copy()
    if len(rejected):
        rejected["reject_reason"] = missing[unusable].apply(
            lambda row: "missing " + ", ".join(c for c in required if row[c]), axis=1)
    clean = df[~unusable].copy()
    report["rows_clean"], report["rows_rejected"] = len(clean), len(rejected)

    report["non_positive_values"] = {
        role_col[r]: int((clean[role_col[r]] <= 0).sum())
        for r in MONEY_ROLES if role_col.get(r) and types[role_col[r]] == "number"
        and (clean[role_col[r]] <= 0).sum()
    }
    report["warnings"] = list(profile["warnings"]) + notes
    for name, n in report["non_positive_values"].items():
        report["warnings"].append(f"{n} rows have zero or negative values in '{name}'. They were kept; check for refunds.")

    clean, rejected = _format_output(clean, cols, roles), _format_output(rejected, cols, roles)
    description = [{"name": c["name"], "type": c["type"], "role": c["role"],
                    "role_confidence": c["role_confidence"]} for c in cols]
    if "date_missing" in clean.columns:
        description.append({"name": "date_missing", "type": "boolean", "role": "other",
                            "role_confidence": "none"})
    return CleanResult(clean, rejected, report, description)


def _format_output(df: pd.DataFrame, cols, roles) -> pd.DataFrame:
    """Dates as ISO text, whole numbers without a trailing .0."""
    df = df.copy()
    for c in cols:
        name = c["name"]
        if name not in df.columns:
            continue
        if pd.api.types.is_datetime64_any_dtype(df[name]):
            has_time = (df[name].dropna().dt.normalize() != df[name].dropna()).any()
            df[name] = df[name].dt.strftime("%Y-%m-%d %H:%M:%S" if has_time else "%Y-%m-%d")
        elif pd.api.types.is_float_dtype(df[name]) and df[name].dropna().mod(1).eq(0).all():
            df[name] = df[name].astype("Int64")
    return df


def write_result(result: CleanResult, folder: Path) -> None:
    """Save the four output files. The file names are fixed, never taken from the user."""
    folder = Path(folder)
    result.clean.to_csv(folder / "clean.csv", index=False)
    result.rejected.to_csv(folder / "rejected.csv", index=False)
    (folder / "columns.json").write_text(json.dumps(result.columns, indent=2))
    (folder / "report.json").write_text(json.dumps(result.report, indent=2, default=str))
