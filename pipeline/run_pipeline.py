"""The pipeline as plain functions, with no Prefect and no web framework.

Two things use this file:
  - pipeline/flow.py wraps each function in a Prefect task (orchestration)
  - backend/app/main.py calls run_pipeline() for each upload (the API)

Keeping the logic here means it is written once and tested once.
"""
import json
from pathlib import Path

import duckdb

import clean_data

MAX_REJECTED_SHARE = 0.05  # stop if more than 5% of rows are unusable


class PipelineError(ValueError):
    """The data cannot be turned into a trustworthy dashboard."""


def required_columns(config: dict) -> list[str]:
    keys = ["id", "item", "quantity", "unit_price", "total", "date"]
    columns = [config[k] for k in keys] + list(config["categories"])
    return list(dict.fromkeys(columns))  # drop repeats, keep order


def check_quality(report: dict) -> None:
    """Fail loudly instead of passing bad data on to the dashboard."""
    checks = report["rule_checks"]
    if any(v != 0 for v in checks.values()):
        raise PipelineError(f"Clean data breaks business rules: {checks}")
    share = report["rows_rejected"] / max(report["rows_in"], 1)
    if share > MAX_REJECTED_SHARE:
        raise PipelineError(f"{share:.1%} of rows rejected, limit is {MAX_REJECTED_SHARE:.0%}")


def compute_kpis(config: dict, root: str | Path) -> dict:
    """Load the clean file into a temporary DuckDB database and run the KPI queries."""
    con = duckdb.connect()  # in memory: nothing is stored after the run
    clean_path = (Path(root) / config["output_clean"]).as_posix().replace("'", "''")
    con.execute(f"CREATE TABLE sales AS SELECT * FROM read_csv_auto('{clean_path}')")

    def rows(sql: str) -> list[dict]:
        return con.execute(sql).df().to_dict(orient="records")

    totals = con.execute("""
        SELECT SUM("Total Spent"), COUNT(*), SUM("Total Spent") / COUNT(*)
        FROM sales
    """).fetchone()

    return {
        "totals": {
            "revenue": totals[0],
            "transactions": totals[1],
            "average_transaction": round(totals[2], 2),
        },
        "revenue_by_month": rows("""
            SELECT strftime("Transaction Date", '%Y-%m') AS month, SUM("Total Spent") AS revenue
            FROM sales WHERE "Transaction Date" IS NOT NULL
            GROUP BY month ORDER BY month"""),
        "top_items": rows("""
            SELECT Item AS item, CAST(SUM(Quantity) AS INTEGER) AS units_sold,
                   SUM("Total Spent") AS revenue
            FROM sales WHERE Item <> 'Unknown'
            GROUP BY Item ORDER BY revenue DESC"""),
        "revenue_by_weekday": rows("""
            SELECT dayname("Transaction Date") AS weekday, SUM("Total Spent") AS revenue
            FROM sales WHERE "Transaction Date" IS NOT NULL
            GROUP BY weekday ORDER BY revenue DESC"""),
        "revenue_by_payment_method": rows("""
            SELECT "Payment Method" AS payment_method, SUM("Total Spent") AS revenue
            FROM sales GROUP BY 1 ORDER BY revenue DESC"""),
        "revenue_by_location": rows("""
            SELECT Location AS location, SUM("Total Spent") AS revenue
            FROM sales GROUP BY 1 ORDER BY revenue DESC"""),
    }


def build_payload(kpis: dict, profile: dict, report: dict) -> dict:
    """Everything the dashboard needs, in one JSON-friendly dict."""
    return {
        "kpis": kpis,
        "data_quality": {
            "rows_in": report["rows_in"],
            "rows_clean": report["rows_clean"],
            "rows_rejected": report["rows_rejected"],
            "rows_without_date": report["rows_clean_without_date"],
            "values_recovered": report["recovered"],
            "empty_cells_in_raw_file": profile["empty_cells"],
        },
    }


def profile_raw(config: dict, root: str | Path) -> dict:
    """Describe the raw file before touching it."""
    import pandas as pd

    raw = pd.read_csv(Path(root) / config["input"], dtype="string")
    return {
        "rows": len(raw),
        "columns": list(raw.columns),
        "empty_cells": {c: int(v) for c, v in raw.isna().sum().items()},
        "duplicate_rows": int(raw.duplicated().sum()),
    }


def run_pipeline(config: dict, root: str | Path, output_json: str | Path | None = None) -> dict:
    """Profile, clean, check quality and compute KPIs. Returns the dashboard payload."""
    profile = profile_raw(config, root)
    missing = [c for c in required_columns(config) if c not in profile["columns"]]
    if missing:
        raise PipelineError(f"File is missing expected columns: {', '.join(missing)}")
    _, _, report = clean_data.clean(config, root)
    check_quality(report)
    payload = build_payload(compute_kpis(config, root), profile, report)
    if output_json is not None:
        Path(output_json).write_text(json.dumps(payload, indent=2, default=str))
    return payload
