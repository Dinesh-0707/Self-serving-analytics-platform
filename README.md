# Self-serve analytics for small businesses

Upload any sales CSV (restaurant, grocery, mobile shop), get it cleaned without guessing, see a
dashboard, and ask questions in plain English. It runs in the browser: the data never leaves the device.

**Two separate stages**
1. **Clean**: profile the file, apply only safe fixes automatically, and ask the owner to confirm any
   business rule (for example total = quantity x price) before it is used. Nothing is guessed.
2. **Dashboard**: KPIs and charts that adapt to whichever columns exist, with plain-language insights.
   An assistant answers questions by filling in a small, validated query plan; it never writes code.

## How it fits together

```
pipeline/   Python: profiling.py, generic_clean.py, dashboard.py, ask.py, engine.py (one JSON interface)
frontend/   React + TypeScript. A Web Worker runs the same Python files through Pyodide.
worker/     Cloudflare Worker that keeps the Gemini key off the page
backend/    Optional FastAPI version of the same engine (used for local experiments and API tests)
tests/      pytest: cleaning, profiling, dashboard, assistant, engine
```

The batch version (Prefect flow + DuckDB over the cafe file) lives in `pipeline/flow.py` and `pipeline/run_pipeline.py`.

## Run it

```
pip install -r backend/requirements-dev.txt
python -m pytest tests            # 146 tests
cd frontend && npm install
npm run dev                        # http://localhost:5173
npx vitest run                     # front-end tests
node --test ../worker/gemini-proxy.test.mjs
```

Deploying for free with no card: see `DEPLOY.md`.

## Design choices worth knowing

- Repeated IDs are reported, never dropped (one invoice can have many lines).
- Missing categories become "Unknown" so revenue stays correct; rows missing money are set aside, not guessed.
- Weekday patterns are only claimed when the gap is over 10%; partial first/last months are flagged.
- Dates are read month-first (known limitation).
- The sample data is synthetic and flat, so trends look flat; use a real retail dataset to see seasonality.
