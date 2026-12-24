![Self-Serve Analytics for Small Businesses: Upload a sales CSV, clean it safely, ask questions](docs/assets/banner.svg)

# Self-Serve Analytics for Small Businesses

**Upload a sales CSV, clean it safely, ask questions**

![Python](https://img.shields.io/badge/Python-0D1B2E?style=flat-square&logo=python&logoColor=22D3EE) ![React](https://img.shields.io/badge/React-0D1B2E?style=flat-square&logo=react&logoColor=22D3EE) ![TypeScript](https://img.shields.io/badge/TypeScript-0D1B2E?style=flat-square&logo=typescript&logoColor=22D3EE) ![Pyodide](https://img.shields.io/badge/Pyodide-0D1B2E?style=flat-square) ![Cloudflare Workers](https://img.shields.io/badge/Cloudflare%20Workers-0D1B2E?style=flat-square)

> **What leaves the device:** the file is processed in the browser. If the AI assistant is used, the question, column names and category values are sent to Google Gemini through a Cloudflare Worker ([details](DEPLOY.md)).

| At a glance |  |
|---|---|
| **What it is** | A browser app that turns a sales spreadsheet into a dashboard with plain-language questions. |
| **Why it matters** | Small businesses often have data but no analyst, and silent "cleaning" can distort figures. |
| **Skills shown** | Data cleaning design, Python in the browser, React, safe use of a language model. |
| **What was achieved** | A two-stage flow: confirmed cleaning, then an adaptive dashboard and validated question plans. |

## Project overview

Upload a sales CSV (restaurant, grocery, mobile shop), have it cleaned without guessing, see a dashboard and ask questions in plain English.

1. **Clean**: profile the file, apply only safe fixes automatically, and ask the owner to confirm any
   business rule (for example total = quantity x price) before it is used. Nothing is guessed.
2. **Dashboard**: KPIs and charts that adapt to whichever columns exist, with plain-language insights.
   An assistant answers questions by filling in a small, validated query plan; it never writes code.

## Architecture

```
pipeline/   Python: profiling.py, generic_clean.py, dashboard.py, ask.py, engine.py (one JSON interface)
frontend/   React + TypeScript. A Web Worker runs the same Python files through Pyodide.
worker/     Cloudflare Worker that keeps the Gemini key off the page
backend/    Optional FastAPI version of the same engine (used for local experiments and API tests)
tests/      pytest: cleaning, profiling, dashboard, assistant, engine
```

The batch version (Prefect flow + DuckDB over the cafe file) lives in `pipeline/flow.py` and `pipeline/run_pipeline.py`.

## Design choices

- Repeated IDs are reported, never dropped (one invoice can have many lines).
- Missing categories become "Unknown" so revenue stays correct; rows missing money are set aside, not guessed.
- Weekday patterns are only claimed when the gap is over 10%; partial first/last months are flagged.
- Dates are read month-first (known limitation).
- The sample data is synthetic and flat, so trends look flat; use a real retail dataset to see seasonality.

## Getting started

```
pip install -r backend/requirements-dev.txt
python -m pytest tests
cd frontend && npm install
npm run dev                        # http://localhost:5173
npx vitest run                     # front-end tests
node --test ../worker/gemini-proxy.test.mjs
```

Deploying for free with no card: see `DEPLOY.md`.

## Limitations

- In CI, 144 of 146 Python tests pass; two cleaning tests fail (checked 24 December 2026).
- Dates are read month-first.
- The sample data is synthetic and flat.
- A prototype: not tested with real business users.

## Skills demonstrated

- Designing data cleaning that asks before applying business rules.
- Sharing one Python engine between the browser and an API.
- Constraining a language model to a small, validated query plan.
- Automated testing in Python and JavaScript.

## Author

**Dinesh Navaneethan**<br>
MSc Artificial Intelligence with Business Strategy — Aston University

[Portfolio](https://dinesh-0707.github.io/portfolio/) · [LinkedIn](https://www.linkedin.com/in/dineshnavaneethan/)
