# Deploying (free, no card)

The whole product is static files plus one tiny Worker, so there is no server to keep awake.

| Piece | Where | What it does |
|---|---|---|
| Website | Cloudflare Pages | Serves the React app, the demo and the Python files |
| Python engine | The visitor's browser (Pyodide) | Cleans the file and builds the dashboard on their device |
| Gemini proxy | Cloudflare Worker | Holds the API key so it never reaches the browser |

Visitors' data never leaves their device. Only the question text, column names and category
values go to Gemini, through the Worker.

## 1. Put the project on GitHub

1. Create an empty repository on github.com (no README).
2. In the project folder:
   ```
   git init
   git add .
   git commit -m "Self-serve analytics platform"
   git branch -M main
   git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
   git push -u origin main
   ```
3. Open the Actions tab: the CI run should turn green (Python tests, front-end tests, Worker tests).

## 2. Website on Cloudflare Pages

1. Sign up at dash.cloudflare.com (email only; skip any payment step).
2. Workers & Pages, Create, Pages, Connect to Git, pick the repository.
3. Settings:
   - Root directory: `frontend`
   - Build command: `npm run build`
   - Build output directory: `dist`
   - Environment variable: `NODE_VERSION` = `22`
4. Save and Deploy. You get an address like `https://your-project.pages.dev`.

The build copies the Python files from `pipeline/` next to the site (see `frontend/scripts/sync.mjs`),
which works because Cloudflare clones the whole repository.

## 3. The Gemini proxy (optional: the chat box stays hidden without it)

1. Get a free key at https://aistudio.google.com/apikey (no card).
2. Cloudflare: Workers & Pages, Create, Create Worker, name it, Deploy, then Edit code.
   Paste in the contents of `worker/gemini-proxy.js` and Deploy.
3. Worker Settings, Variables and Secrets:
   - `GEMINI_API_KEY` (type Secret): your key
   - `ALLOWED_ORIGINS` (type Text): your Pages address, e.g. `https://your-project.pages.dev`
   - `GEMINI_MODEL` (optional): use if the default `gemini-flash-latest` stops working
4. Copy the Worker address (`https://....workers.dev`).
5. Pages project, Settings, Environment variables: `VITE_ASSISTANT_URL` = the Worker address.
   Then Deployments, Retry deployment (the value is baked in at build time).

Never put the key in the front end or in GitHub.

## 4. Check it works

1. Open the site: the demo dashboard appears at once.
2. Click Your data: the first time it downloads Python (about 30 MB) and says so.
3. Choose the cafe file from `sample-data/`, tick both repairs, Clean my data:
   expect 9,974 clean rows, 26 set aside, total 89,042.
4. Download the clean file; ask "which item makes the most money?".

## If something goes wrong

- "The analysis engine could not start": open the browser console (F12). Check that
  `https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs` opens in a new tab. If not, find the
  current address in the Pyodide docs and set `VITE_PYODIDE_URL` (ending with a slash).
- Chat box missing: `VITE_ASSISTANT_URL` is empty, or you did not redeploy after setting it.
- "This site is not allowed": `ALLOWED_ORIGINS` does not exactly match the site address.
- Demo out of date after changing the cleaning code: `python pipeline/make_demo.py`, commit, push.

## Limits worth knowing

- Free plans have caps (builds per month, Worker requests per day, Gemini requests per minute).
  Check the current numbers on each provider's pricing page before sharing the link widely.
- The Worker limits each visitor to 12 calls a minute and Gemini's free quota is the hard ceiling,
  so a busy day shows "busy, try again" rather than a bill.
