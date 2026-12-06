"""Look at an unknown CSV and describe it, without changing it.

For every column it works out:
  - the type (number, date, category, identifier, text)
  - what the column probably means (date, total, quantity, unit price, item, ...)
  - which placeholder text and blanks it contains

It also suggests business rules the owner can confirm, such as
"Total = Quantity x Price". Nothing is changed here; this step only looks.

Roles are guessed from the column NAME and from the VALUES. When names tell us
nothing (columns called a, b, c), the values still reveal a total that equals
quantity x price on almost every row.
"""
import io
import re
import warnings
from itertools import combinations

import pandas as pd

KNOWN_PLACEHOLDERS = {
    "ERROR", "UNKNOWN", "N/A", "NA", "#N/A", "NULL", "NONE", "NAN",
    "-", "--", "?", "MISSING", "TBD",
}

# Words in a column name that hint at its meaning.
ROLE_PHRASES = {
    "date": ["date", "datetime", "timestamp", "time", "day", "ordered", "purchased"],
    "total": ["total", "amount", "revenue", "sales", "spent", "subtotal", "grand total"],
    "unit price": ["unit price", "price per unit", "unit cost", "cost per unit", "price", "rate"],
    "quantity": ["quantity", "qty", "units", "pieces", "count", "items sold"],
    "item": ["item", "product", "product line", "sku", "dish", "menu", "description", "article", "goods"],
    "payment": ["payment", "payment method", "tender", "pay type"],
    "location": ["location", "branch", "city", "store", "outlet", "channel", "region", "place"],
    "customer": ["customer", "client", "member", "guest"],
    "id": ["id", "invoice", "transaction", "order", "receipt"],
}
ROLE_TYPES = {
    "date": {"date"},
    "total": {"number"},
    "unit price": {"number"},
    "quantity": {"number"},
    "item": {"category", "text", "identifier"},
    "payment": {"category", "text"},
    "location": {"category", "text"},
    "customer": {"category", "text", "identifier"},
    "id": {"identifier", "category", "text", "number"},
}
ROLE_PRIORITY = list(ROLE_PHRASES)           # tie-break when two roles score the same
SINGLE_ROLES = {"date", "total", "unit price", "quantity", "item", "id"}  # one column each


TYPE_WORDS = {"number": "numbers", "date": "dates", "category": "a short list of categories",
              "identifier": "unique identifiers", "text": "free text", "empty": "nothing"}


class ProfileError(ValueError):
    """The file cannot be read as a table."""


def read_csv_bytes(content: bytes) -> pd.DataFrame:
    """Read an upload as text. Everything is kept as strings; types are guessed later."""
    last_error = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError as e:
            last_error = e
            continue
        for sep in (",", None):  # None makes pandas sniff ; or tab
            try:
                df = pd.read_csv(io.StringIO(text), dtype="string", sep=sep,
                                 engine="python" if sep is None else "c",
                                 keep_default_na=False)
            except Exception as e:  # noqa: BLE001 - any parse failure means "not a table"
                last_error = e
                continue
            if df.shape[1] >= 2 or sep is None:
                if df.shape[1] == 0 or len(df) == 0:
                    raise ProfileError("The file has no data rows.")
                return df
    raise ProfileError(f"The file could not be read as a table: {last_error}")


def _normalise(name: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip() + " "


def _strings(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def _blank_and_placeholder(s: pd.Series):
    blank = (s.isna() | (s == "")).fillna(True)
    upper = s.str.upper()
    placeholder = (upper.isin(KNOWN_PLACEHOLDERS) & ~blank).fillna(False)
    return blank, placeholder, upper


def _to_number(values: pd.Series) -> pd.Series:
    cleaned = values.str.replace(r"[£$€,\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _date_share(values: pd.Series) -> float:
    if len(values) == 0 or values.str.contains(r"\d", regex=True).mean() < 0.9:
        return 0.0  # words like "Monday" are not dates; real dates contain digits
    sample = values if len(values) <= 2000 else values.sample(2000, random_state=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return float(parsed.notna().mean())


def describe_column(series: pd.Series, name: str) -> dict:
    s = _strings(series)
    blank, placeholder, upper = _blank_and_placeholder(s)
    values = s[~blank & ~placeholder]
    n = len(values)

    info = {
        "name": name,
        "type": "empty",
        "empty": int(blank.sum()),
        "placeholders": {k: int(v) for k, v in upper[placeholder].value_counts().items()},
        "leftover_tokens": {},
        "unique": int(values.nunique()),
        "examples": [str(v) for v in values.value_counts().head(5).index],
        "role": "other",
        "role_confidence": "none",
        "role_reason": "",
        "whole_numbers": False,
    }
    if n == 0:
        return info

    numbers = _to_number(values)
    number_share = float(numbers.notna().mean())
    if number_share >= 0.9:
        info["type"] = "number"
        info["whole_numbers"] = bool((numbers.dropna() % 1 == 0).all())
        leftovers = values[numbers.isna()]
    elif _date_share(values) >= 0.9:
        info["type"] = "date"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(values, errors="coerce", format="mixed")
        leftovers = values[parsed.isna()]
    else:
        ratio = info["unique"] / n
        if info["unique"] <= 25 and ratio <= 0.5:
            info["type"] = "category"
        elif ratio >= 0.9:
            info["type"] = "identifier"
        else:
            info["type"] = "text"
        leftovers = values.iloc[0:0]
    info["leftover_tokens"] = {str(k): int(v) for k, v in leftovers.value_counts().head(5).items()}
    return info


def _name_scores(column: dict) -> dict:
    """How well the column's name matches each role. Higher is better."""
    n = _normalise(column["name"])
    scores = {}
    for role, phrases in ROLE_PHRASES.items():
        if column["type"] not in ROLE_TYPES[role]:
            continue
        best = 0
        for phrase in phrases:
            if f" {phrase} " in n:
                score = 2 + (len(phrase.split()) - 1) + (2 if n.strip() == phrase else 0)
                best = max(best, score)
        # "Total Price" is a total; "Unit Price" is not. Guard the obvious clash.
        if role == "unit price" and " total " in n:
            best = 0
        if role == "total" and (" unit " in n or " per " in n):
            best = 0
        if best:
            scores[role] = (best, phrase_for(role, n))
    return scores


def phrase_for(role: str, normalised_name: str) -> str:
    matches = [p for p in ROLE_PHRASES[role] if f" {p} " in normalised_name]
    return max(matches, key=lambda p: len(p.split()))


def assign_roles(columns: list[dict]) -> None:
    """Give each column at most one role, best name match first."""
    candidates = []
    for index, column in enumerate(columns):
        for role, (score, phrase) in _name_scores(column).items():
            candidates.append((-score, ROLE_PRIORITY.index(role), index, role, phrase))
    taken_roles, taken_cols = set(), set()
    for neg_score, _, index, role, phrase in sorted(candidates):
        if index in taken_cols or (role in SINGLE_ROLES and role in taken_roles):
            continue
        column = columns[index]
        column["role"] = role
        column["role_confidence"] = "high" if -neg_score >= 4 else "medium"
        column["role_reason"] = f"name contains '{phrase}'; values look like {TYPE_WORDS[column['type']]}"
        taken_cols.add(index)
        taken_roles.add(role)


def numeric_columns(df: pd.DataFrame, columns: list[dict]) -> dict:
    """Numeric version of each number column, with placeholders and blanks as NaN."""
    result = {}
    for column in columns:
        if column["type"] != "number":
            continue
        s = _strings(df[column["name"]])
        blank, placeholder, _ = _blank_and_placeholder(s)
        result[column["name"]] = _to_number(s.mask(blank | placeholder))
    return result


def find_product_relations(numbers: dict, min_rows: int = 30, min_share: float = 0.98) -> list[dict]:
    """Find columns where A = B x C on (nearly) every row where all three are known."""
    names = [c for c, s in numbers.items() if s.nunique() >= 2][:10]
    relations = []
    for b, c in combinations(names, 2):
        product = numbers[b] * numbers[c]
        for a in names:
            if a in (b, c):
                continue
            complete = numbers[a].notna() & product.notna()
            if complete.sum() < min_rows:
                continue
            close = ((numbers[a] - product).abs() <= 0.01)[complete]
            share = float(close.mean())
            if share >= min_share:
                relations.append({"total": a, "factors": [b, c], "share": share,
                                  "rows": int(complete.sum())})
    return sorted(relations, key=lambda r: (-r["share"], -r["rows"]))


def fill_date_from_values(columns: list[dict]) -> None:
    """If no column is named like a date but exactly one holds dates, that is the date."""
    if any(c["role"] == "date" for c in columns):
        return
    dates = [c for c in columns if c["type"] == "date" and c["role"] == "other"]
    if len(dates) == 1:
        dates[0].update(role="date", role_confidence="medium",
                        role_reason="the only column that contains dates")


def fill_roles_from_values(columns: list[dict], relations: list[dict]) -> None:
    """When names did not reveal total, quantity and price, the values can."""
    fill_date_from_values(columns)
    if not relations:
        return
    by_name = {c["name"]: c for c in columns}
    best = relations[0]
    total = by_name[best["total"]]
    f1, f2 = (by_name[f] for f in best["factors"])

    def free(col):
        return col["role"] == "other"

    taken = {c["role"] for c in columns}
    reason = f"values satisfy {best['total']} = {best['factors'][0]} x {best['factors'][1]}"
    if "total" not in taken and free(total):
        total.update(role="total", role_confidence="medium", role_reason=reason)
    # the factor made of whole numbers is the quantity, the other is the unit price
    if f1["whole_numbers"] != f2["whole_numbers"]:
        quantity, price = (f1, f2) if f1["whole_numbers"] else (f2, f1)
    else:  # both whole or both fractional: the one with fewer distinct values is the quantity
        quantity, price = sorted((f1, f2), key=lambda c: c["unique"])
    if "quantity" not in taken and free(quantity):
        quantity.update(role="quantity", role_confidence="medium", role_reason=reason)
    if "unit price" not in taken and free(price):
        price.update(role="unit price", role_confidence="medium", role_reason=reason)


def _column_for(columns: list[dict], role: str):
    return next((c["name"] for c in columns if c["role"] == role), None)


def _clean_text(df: pd.DataFrame, name: str) -> pd.Series:
    s = _strings(df[name])
    blank, placeholder, _ = _blank_and_placeholder(s)
    return s.mask(blank | placeholder)


def suggest_rules(df: pd.DataFrame, columns: list[dict], numbers: dict, relations: list[dict]) -> list[dict]:
    rules = []

    for r in relations[:3]:
        a, (b, c) = r["total"], r["factors"]
        known = {col: numbers[col].notna() for col in (a, b, c)}
        missing_count = sum(~k for k in known.values())
        one_missing = pd.concat([~known[a], ~known[b], ~known[c]], axis=1).sum(axis=1) == 1
        rules.append({
            "id": f"product:{a}={b}*{c}",
            "kind": "product_relationship",
            "description": f"'{a}' equals '{b}' x '{c}'. A blank in any one of the three can be rebuilt from the other two.",
            "evidence": {"share_of_complete_rows": round(r["share"], 4), "complete_rows": r["rows"]},
            "would_fill": int(one_missing.sum()),
            "columns": {"total": a, "factors": [b, c]},
            "requires_confirmation": True,
        })

    item = _column_for(columns, "item")
    price = _column_for(columns, "unit price")
    if item and price and price in numbers:
        items = _clean_text(df, item)
        prices = numbers[price]
        known = items.notna() & prices.notna()
        per_item = prices[known].groupby(items[known]).nunique()
        stable = per_item[per_item == 1].index
        if len(per_item) >= 2 and len(stable) / len(per_item) >= 0.9:
            item_price = prices[known & items.isin(stable)].groupby(items[known & items.isin(stable)]).first()
            price_owners = item_price.groupby(item_price).apply(lambda s: list(s.index))
            unique_price = {p: owners[0] for p, owners in price_owners.items() if len(owners) == 1}
            rules.append({
                "id": f"fixed_price:{item}->{price}",
                "kind": "fixed_price_per_item",
                "description": f"Each '{item}' always has the same '{price}'. A missing price can be filled from the item, and a missing item from a price that belongs to only one item.",
                "evidence": {"items": int(len(per_item)), "items_with_one_price": int(len(stable))},
                "would_fill": int((prices.isna() & items.isin(stable)).sum()
                                  + (items.isna() & prices.map(lambda p: p in unique_price)).sum()),
                "columns": {"item": item, "unit price": price},
                "requires_confirmation": True,
            })
    return rules


ALLOWED_ROLES = set(ROLE_PHRASES) | {"other"}


def apply_role_overrides(columns: list[dict], overrides: dict) -> None:
    """The owner's choice always wins over a guess."""
    names = {c["name"] for c in columns}
    for name, role in overrides.items():
        if name not in names:
            raise ProfileError(f"There is no column called '{name}'.")
        if role not in ALLOWED_ROLES:
            raise ProfileError(f"'{role}' is not a column meaning I know. Choose one of: {', '.join(sorted(ALLOWED_ROLES))}.")
    for name, role in overrides.items():
        if role in SINGLE_ROLES:  # only one column can be the date, the total, and so on
            for c in columns:
                if c["role"] == role and c["name"] != name and c["name"] not in overrides:
                    c.update(role="other", role_confidence="none", role_reason="")
        column = next(c for c in columns if c["name"] == name)
        column.update(role=role, role_confidence="confirmed" if role != "other" else "none",
                      role_reason="chosen by the owner" if role != "other" else "")


def profile_dataframe(df: pd.DataFrame, role_overrides: dict | None = None) -> dict:
    """Describe every column and suggest rules. The data itself is not changed."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    warnings_out = []
    if df.columns.duplicated().any():
        warnings_out.append("Some column names are repeated; only the first of each is described.")
        df = df.loc[:, ~df.columns.duplicated()]
    if len(df) < 20:
        warnings_out.append("The file has very few rows, so the guesses may be unreliable.")

    columns = [describe_column(df[c], c) for c in df.columns]
    assign_roles(columns)
    if role_overrides:
        apply_role_overrides(columns, role_overrides)
    numbers = numeric_columns(df, columns)
    relations = find_product_relations(numbers)
    fill_roles_from_values(columns, relations)
    rules = suggest_rules(df, columns, numbers, relations)

    for c in columns:
        if c["type"] == "empty":
            warnings_out.append(f"Column '{c['name']}' has no usable values.")

    return {
        "rows": int(len(df)),
        "columns": columns,
        "suggested_rules": rules,
        "summary": {
            "empty_cells": sum(c["empty"] for c in columns),
            "placeholder_cells": sum(sum(c["placeholders"].values()) for c in columns),
            "columns_without_role": [c["name"] for c in columns if c["role"] == "other"],
        },
        "warnings": warnings_out,
    }
