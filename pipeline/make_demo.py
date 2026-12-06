"""Build the instant demo for the web app: python pipeline/make_demo.py

Runs the same engine the browser runs, on the cafe sample, and writes the dashboard JSON
the front end shows before any Python has loaded.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import engine  # noqa: E402

RAW = HERE.parent / "sample-data" / "dirty_cafe_sales.csv"
OUT = HERE.parent / "frontend" / "public" / "demo.json"


def main() -> None:
    data = RAW.read_bytes()
    profile = json.loads(engine.profile(data))
    rules = json.dumps([r["id"] for r in profile["suggested_rules"]])
    cleaned = json.loads(engine.clean(data, rules))
    dash = json.loads(engine.build_dashboard())
    r = cleaned["report"]
    dash["cleaning"] = {"rows_in": r["rows_in"], "rows_clean": r["rows_clean"], "rows_rejected": r["rows_rejected"], "values_recovered": r["values_recovered"]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dash, indent=1))
    print(f"wrote {OUT} (revenue {dash['kpis'][0]['value']})")


if __name__ == "__main__":
    main()
