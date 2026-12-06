"""Stage 2: turn a clean table into dashboard data.

Input: a clean table and a description of its columns (which column is the date,
the total, the item, and so on). Output: KPI cards, chart data, plain-language
insights, and a list of anything that was skipped and why.

The dashboard adapts to what exists. With no date column there are no time charts.
With no total but a quantity and a price, revenue is worked out from those. With no
money at all, it counts rows instead.

SAFETY: file column names never appear in SQL. The data is first copied into a table
with fixed internal names (sold_at, item, quantity, value, ...) and only those are
queried. A column called  x"; DROP TABLE sales;--  is just a label on a chart.
"""
import re
import warnings

import pandas as pd

import profiling as pf

MAX_BREAKDOWNS = 4
TOP_N = 10
UNKNOWN = "Unknown"
MONTH_SPAN_DAYS = 60       # a longer span is shown per month, a shorter one per day
WEEKDAY_MIN_DAYS = 14      # a weekday chart needs at least two weeks of data
STRONG_WEEKDAY_GAP = 0.10  # busiest day this far above the quietest counts as a pattern
UNKNOWN_SHARE_NOTE = 0.05
HELPER_COLUMNS = {"date_missing"}  # added by Stage 1, not something to chart


class DashboardError(ValueError):
    """The table cannot be turned into a dashboard."""


def _money(x: float) -> str:
    return f"{x:,.0f}" if float(x).is_integer() or abs(x) >= 1000 else f"{x:,.2f}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _numbers(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip().str.replace(r"[£$€,\s]", "", regex=True)
    return pd.to_numeric(s, errors="coerce")


def _dates(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip()
    s = s.mask(s == "")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(s, errors="coerce", format="mixed")


def _labels(series: pd.Series) -> pd.Series:
    s = series.astype("string").str.strip()
    return s.mask(s.isna() | (s == ""), UNKNOWN).astype(object)


def describe_from_profile(df: pd.DataFrame, role_overrides: dict | None = None) -> list[dict]:
    """No column description supplied: work it out from the data."""
    return pf.profile_dataframe(df, role_overrides)["columns"]


def check_description(df: pd.DataFrame, columns) -> list[dict]:
    """Accept a supplied description only if it is well formed, and ignore names not in the file."""
    if not isinstance(columns, list):
        raise DashboardError("The column description must be a list.")
    allowed = pf.ALLOWED_ROLES
    cleaned = []
    for c in columns:
        if not isinstance(c, dict) or not isinstance(c.get("name"), str):
            raise DashboardError("Each column description needs a name.")
        role = c.get("role", "other")
        if role not in allowed:
            raise DashboardError(f"'{role}' is not a column meaning I know.")
        if c["name"] in df.columns:
            cleaned.append({"name": c["name"], "role": role, "type": c.get("type", "text")})
    return cleaned


def build_dashboard(df: pd.DataFrame, columns: list[dict]) -> dict:
    """Build the dashboard payload. `columns` is a list of {name, role, type}."""
    if len(df) == 0:
        raise DashboardError("The table has no rows.")
    df = df.copy()
    df.columns = [str(c) for c in df.columns]

    first = {}
    for c in columns:
        if c["role"] in pf.SINGLE_ROLES:
            first.setdefault(c["role"], c["name"])
    skipped, notes, used = [], [], {}

    # ---- the standard internal table: fixed names, never the file's names ----
    sales = pd.DataFrame(index=df.index)

    def numeric_role(role):
        name = first.get(role)
        if not name:
            return None
        values = _numbers(df[name])
        if values.notna().mean() < 0.5:
            skipped.append({"what": role, "reason": f"Column '{name}' does not hold numbers, so it was not used."})
            return None
        used[role] = name
        return values

    total, quantity, price = numeric_role("total"), numeric_role("quantity"), numeric_role("unit price")
    if total is not None:
        value, measure = total, "Revenue"
    elif quantity is not None and price is not None:
        value, measure = quantity * price, "Revenue"
        notes.append(f"No total column, so revenue was worked out as '{used['quantity']}' x '{used['unit price']}'.")
    else:
        value, measure = pd.Series(1.0, index=df.index), "Transactions"
        skipped.append({"what": "revenue", "reason": "No column with money amounts was found, so rows are counted instead."})
    sales["value"] = value
    sales["quantity"] = quantity if quantity is not None else float("nan")

    date_name = first.get("date")
    sold_at = _dates(df[date_name]) if date_name else None
    if sold_at is not None and sold_at.notna().mean() < 0.5:
        skipped.append({"what": "date", "reason": f"Column '{date_name}' does not hold dates, so it was not used."})
        sold_at = None
    if sold_at is None and not date_name:
        skipped.append({"what": "time charts", "reason": "No date column was found, so there are no charts over time."})
    elif sold_at is not None:
        used["date"] = date_name
    sales["sold_at"] = sold_at if sold_at is not None else pd.NaT

    id_name = first.get("id")
    if id_name:
        used["id"] = id_name
        sales["txn_id"] = df[id_name].astype("string").mask(lambda s: s.str.strip() == "").astype(object)
    else:
        sales["txn_id"] = pd.Series(range(len(df)), index=df.index).astype(str)

    item_name = first.get("item")
    if item_name:
        used["item"] = item_name
        sales["item"] = _labels(df[item_name])
    else:
        sales["item"] = None
        skipped.append({"what": "top items", "reason": "No item or product column was found."})

    dims = []  # (display name, role, internal name)
    for c in columns:
        if c["name"] in (item_name, id_name, date_name) or c["role"] in ("id", "date", "item"):
            continue
        if c["name"] in HELPER_COLUMNS:
            continue
        wanted = c["role"] in ("payment", "location") or (c["role"] != "customer" and c.get("type") == "category")
        if wanted and len(dims) < MAX_BREAKDOWNS:
            internal = f"dim_{len(dims)}"
            sales[internal] = _labels(df[c["name"]])
            slug = c["role"] if c["role"] in ("payment", "location") else re.sub(r"[^a-z0-9]+", "_", c["name"].lower()).strip("_")
            chart_id = f"by_{slug or internal}"
            if any(chart_id == d[3] for d in dims):
                chart_id = f"{chart_id}_{len(dims)}"
            dims.append((c["name"], c["role"], internal, chart_id))

    sales["value"] = sales["value"].astype(float)
    sales["quantity"] = sales["quantity"].astype(float)
    valid_rows = int(sales["value"].notna().sum())
    if valid_rows == 0:
        raise DashboardError("None of the rows have a usable amount.")

    has_value = sales["value"].notna()

    def totals(frame, by):
        """Sum of value per group, biggest first. Quantity sums stay empty (NaN) when no quantity was recorded."""
        grouped = frame.groupby(by, sort=False)
        out = pd.DataFrame({"value": grouped["value"].sum(), "quantity": grouped["quantity"].sum(min_count=1)}).reset_index()
        return out.sort_values(["value", by], ascending=[False, True], kind="stable")

    kpis, charts, insights = [], [], []

    # ---- KPI cards ----
    total_value = float(sales["value"].sum(skipna=True))
    transactions = int(sales.loc[has_value, "txn_id"].nunique())
    line_items = valid_rows
    kpis.append({"id": "total", "label": "Total revenue" if measure == "Revenue" else "Transactions",
                 "value": round(total_value, 2), "format": "money" if measure == "Revenue" else "number"})
    if measure == "Revenue":
        kpis.append({"id": "transactions", "label": "Transactions", "value": transactions, "format": "number"})
        kpis.append({"id": "average", "label": "Average per transaction",
                     "value": round(total_value / transactions, 2) if transactions else 0, "format": "money"})
    if quantity is not None:
        kpis.append({"id": "units", "label": "Units sold", "value": int(sales["quantity"].sum(skipna=True)), "format": "number"})
    period = None
    if sold_at is not None:
        lo, hi = sold_at.min(), sold_at.max()
        period = {"from": lo.strftime("%Y-%m-%d"), "to": hi.strftime("%Y-%m-%d"), "days": int((hi - lo).days) + 1}
        kpis.append({"id": "period", "label": "Period", "value": f"{period['from']} to {period['to']}", "format": "text"})
    if id_name and line_items != transactions:
        notes.append(f"{line_items} rows belong to {transactions} transactions (several lines share an ID).")

    # ---- over time ----
    month_rows = []
    if sold_at is not None and period["days"] >= 2:
        grain = "month" if period["days"] >= MONTH_SPAN_DAYS else "day"
        fmt = "%Y-%m" if grain == "month" else "%Y-%m-%d"
        dated = sales[sales["sold_at"].notna() & has_value]
        by_period = dated.groupby(dated["sold_at"].dt.strftime(fmt))["value"].sum().sort_index()
        month_rows = [(label, float(v)) for label, v in by_period.items()]
        charts.append({"id": "trend", "title": f"{measure} per {grain}", "type": "line",
                       "data": [{"label": l, "value": round(float(v), 2)} for l, v in month_rows]})
        partial = []
        if grain == "month":
            if sold_at.min().day > 5:
                partial.append(month_rows[0][0])
            if hi.day < (hi + pd.offsets.MonthEnd(0)).day - 4:
                partial.append(month_rows[-1][0])
        if partial:
            notes.append(f"{' and '.join(dict.fromkeys(partial))} cover only part of the month, so they look lower than they are.")
        full = [(l, float(v)) for l, v in month_rows if l not in partial]
        if grain == "month" and len(full) >= 3:
            best, worst = max(full, key=lambda r: r[1]), min(full, key=lambda r: r[1])
            insights.append(f"Best month: {best[0]} ({_money(best[1])}). Quietest: {worst[0]} ({_money(worst[1])}).")

    if sold_at is not None and period["days"] >= WEEKDAY_MIN_DAYS:
        dated = sales[sales["sold_at"].notna() & has_value]
        by_day = dated.groupby([dated["sold_at"].dt.dayofweek + 1, dated["sold_at"].dt.day_name()])["value"].sum().sort_index()
        wk = [(name, int(order), float(v)) for (order, name), v in by_day.items()]
        charts.append({"id": "weekday", "title": f"{measure} by weekday", "type": "bar",
                       "data": [{"label": l, "value": round(float(v), 2)} for l, _, v in wk]})
        if len(wk) >= 5:
            top, bottom = max(wk, key=lambda r: r[2]), min(wk, key=lambda r: r[2])
            gap = (top[2] - bottom[2]) / bottom[2] if bottom[2] else 0
            if gap >= STRONG_WEEKDAY_GAP:
                insights.append(f"{top[0]} is the busiest weekday, {_pct(gap)} above the quietest ({bottom[0]}).")
            else:
                insights.append(f"{measure} is spread evenly across the week: the busiest and quietest days differ by only {_pct(gap)}.")
    elif sold_at is not None:
        skipped.append({"what": "weekday chart", "reason": f"Fewer than {WEEKDAY_MIN_DAYS} days of data."})

    # ---- items ----
    if item_name:
        named = sales[(sales["item"] != UNKNOWN) & has_value]
        item_rows = [(r.item, float(r.value), r.quantity) for r in totals(named, "item").itertuples()]
        if item_rows:
            top = item_rows[:TOP_N]
            charts.append({"id": "top_items", "title": f"Top items by {measure.lower()}", "type": "bar_horizontal",
                           "total_items": len(item_rows),
                           "data": [{"label": l, "value": round(float(v), 2),
                                     **({"units": int(u)} if quantity is not None and u == u else {})}
                                    for l, v, u in top]})
            known_total = sum(float(r[1]) for r in item_rows)
            if known_total:
                insights.append(f"{top[0][0]} earns the most: {_pct(float(top[0][1]) / known_total)} of the {measure.lower()} from named items.")
                if len(item_rows) >= 6:
                    share3 = sum(float(r[1]) for r in item_rows[:3]) / known_total
                    insights.append(f"The top 3 items bring {_pct(share3)} of the {measure.lower()} from named items.")
            if quantity is not None:
                by_units = max((r for r in item_rows if r[2] == r[2]), key=lambda r: r[2], default=None)
                if by_units:
                    rank = [r[0] for r in item_rows].index(by_units[0]) + 1
                    if rank > 2:
                        insights.append(f"{by_units[0]} sells the most units ({int(by_units[2]):,}) but ranks {rank} of {len(item_rows)} by {measure.lower()}, because each unit earns little.")

    # ---- breakdowns ----
    unknown_share = {}
    for display, role, internal, chart_id in dims:
        bd = [(r[1], float(r[2])) for r in totals(sales[has_value], internal).itertuples()]
        if not bd or len(bd) > 60:
            if len(bd) > 60:
                skipped.append({"what": display, "reason": f"'{display}' has too many different values for a chart."})
            continue
        grand = sum(float(v) for _, v in bd)
        charts.append({"id": chart_id, "title": f"{measure} by {display}",
                       "type": "donut" if len(bd) <= 6 else "bar_horizontal", "column": display,
                       "data": [{"label": l, "value": round(float(v), 2)} for l, v in bd[:TOP_N]]})
        share = next((float(v) / grand for l, v in bd if l == UNKNOWN), 0.0) if grand else 0.0
        if share:
            unknown_share[display] = round(share, 4)
        if share >= UNKNOWN_SHARE_NOTE:
            insights.append(f"{_pct(share)} of {measure.lower()} has no recorded '{display}'. Recording it consistently would make this chart more useful.")

    if item_name:
        known = sales[has_value]
        grand_total = float(known["value"].sum())
        share = float(known.loc[known["item"] == UNKNOWN, "value"].sum()) / grand_total if grand_total else 0.0
        if share:
            unknown_share[item_name] = round(float(share), 4)
        if share and share >= UNKNOWN_SHARE_NOTE:
            insights.append(f"{_pct(float(share))} of {measure.lower()} comes from sales with no item name, so the item chart leaves them out.")

    undated = int(sold_at.isna().sum()) if sold_at is not None else 0
    if undated:
        insights.append(f"{_pct(undated / len(df))} of rows have no date, so they are left out of the time charts but counted everywhere else.")

    return {
        "measure": measure,
        "kpis": kpis,
        "charts": charts,
        "insights": insights,
        "notes": notes,
        "skipped": skipped,
        "columns_used": used,
        "data_quality": {
            "rows": int(len(df)), "rows_with_amount": valid_rows,
            "rows_without_date": undated, "unknown_share": unknown_share,
        },
    }
