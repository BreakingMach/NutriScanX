# NutriScanX

**AI-powered meal and nutrition-label analysis with traceable nutrient estimates.**

[![Live demo](https://img.shields.io/badge/Live-demo-218838?style=flat-square)](https://nutriscanx.onrender.com/) [![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square)](https://fastapi.tiangolo.com/) [![React](https://img.shields.io/badge/UI-React-61DAFB?style=flat-square)](https://react.dev/) [![Gemini](https://img.shields.io/badge/Vision-Gemini-4285F4?style=flat-square)](https://ai.google.dev/)

NutriScanX turns a meal photograph or packaged food label into an editable nutrition report. Gemini identifies foods and estimates edible portions; USDA FoodData Central provides reference values when a match is accepted. Each item shows its source, and the dashboard recalculates totals after portion adjustments.

## Try the live demo

**[Open NutriScanX](https://nutriscanx.onrender.com/)** · [API health](https://nutriscanx.onrender.com/api/health)

- Explore the built-in chicken-and-rice example without an API key or an access code. The sample photo is AI-generated and the sample values are illustrative.
- Adjust portions, review macro- and micronutrient estimates, and export or print the report.
- Use **Unlock scans** with the private scan access code from the service owner to analyze a new photo or add/change a food. For manual edits, choose a supported food name and an edible weight; the server looks up its nutrition record rather than sending free text to the vision model. No provider key is entered in the browser.

This free Render deployment may take approximately a minute to wake after inactivity. Meal history is anonymous and ephemeral; the app is a demonstration, not a clinical nutrition tool.

## Highlights

| Feature | Implementation |
|---|---|
| Meal recognition | Gemini vision (or optional OpenAI provider) |
| Nutrition label mode | OCR of the printed serving and nutrient values |
| Reference lookup | USDA FoodData Central; optional authorized IFCT data for Indian foods; supported manual food selections |
| Transparent uncertainty | Editable edible mass, low/high mass estimates and labeled AI fallback |
| Reporting | Responsive nutrition dashboard, mobile navigation, history, CSV export and browser print/PDF |
| Repeat scans | Short-lived, owner- and scan-mode-specific cache of validated analysis results |
| Deployment | Dockerized FastAPI + React on Render; server-only secrets and protected inference |

### Analysis pipeline

```mermaid
flowchart LR
    A[Meal or label photo] --> B[Validate and normalize image]
    B --> C[Vision provider]
    C --> D{Meal or label?}
    D -->|Meal| E[FoodData Central or IFCT]
    E -->|No accepted match| F[Labeled AI fallback]
    D -->|Label| G[Scale OCR values]
    E --> H[Editable portions]
    F --> H
    G --> H
    H --> I[Nutrient totals and report]
```

Gemini and USDA connectivity were tested on the hosted service: a sample meal scan succeeded and returned USDA-backed rice and broccoli matches; foods without an accepted match were clearly identified as AI estimates. This smoke test is not an accuracy benchmark.

## Run locally

Use Node.js 24, npm and Python 3.12. Run commands from the repository root. In PowerShell, use `py -3.12` to create the virtual environment and `.venv\Scripts\Activate.ps1` to activate it. On macOS or Linux use the following commands.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn backend.main:app --reload --port 8176
```

In a second terminal run `npm ci` and `npm run dev`. Open [localhost:5173](http://localhost:5173). Vite forwards requests under `/api` to port 8176. Keep `VITE_API_URL` empty locally. To run the API in Docker instead, build with `docker build -t nutrilens-api .` and start with `docker run --rm --env-file .env -p 127.0.0.1:8176:8000 nutrilens-api`. SQLite data in a disposable container disappears on removal.

## Configure a real scan

1. Copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`) and edit the root `.env` file. You may alternatively keep local provider credentials in `backend/api.env`; both paths are ignored by Git. If the same key is in both, the server prefers the existing process environment, then `backend/api.env`. Never commit provider keys or put them in a `VITE_` variable. Choose `AI_PROVIDER=openai` and set `OPENAI_API_KEY`, or choose `AI_PROVIDER=gemini` and set `GEMINI_API_KEY`. The default model IDs are in [.env.example](.env.example). Override them if your account requires a different vision model with JSON schema support.
2. Optionally add your own [USDA FoodData Central API key](https://fdc.nal.usda.gov/api-guide/) as `USDA_API_KEY` for database-backed lookups. For image scans, if no reference match is accepted, the app uses a clearly labeled AI fallback. Manual food selections require a matching database record. USDA's `DEMO_KEY` is suitable for initial testing only and has much lower rate limits than an individual key. Restart FastAPI after changing settings. Never prefix secrets with `VITE_`.
3. Select **New scan**, choose the meal or label mode, then upload a still JPEG, PNG or WebP. Use photos up to 10 MiB and 24 megapixels with both sides at least 64 pixels. For labels, include the serving mass and nutrient column. Image scans can incur vision-provider fees. Manual food changes use supported reference lookups and may consume database/API quota.
4. Inspect each source and any confirmation question. For a live check, scan plain cooked white rice, inspect the returned FDC ID against the USDA entry and double the serving weight. Known values should double within display rounding. An AI fallback does not verify a successful USDA lookup. Check the server's key and query match if this happens. To add or correct a food manually, select **Add food** or the existing food, choose a supported name from the suggestions and enter its weight. Unsupported names or missing reference matches are rejected; use a clearer photo or another supported food.
5. Use **Export** for CSV or select the PDF destination in the browser's print dialog.

## How estimates work

The React dashboard in `src/` uses TypeScript, Vite, Tailwind, Radix UI components and Recharts. FastAPI validates the decoded image, applies orientation, strips metadata and sends a JPEG up to 1800 pixels per side to the configured provider. [OpenAI Responses](https://developers.openai.com/api/docs/guides/structured-outputs) and [Gemini](https://ai.google.dev/gemini-api/docs/structured-output) use Pydantic-generated schemas in [providers.py](backend/providers.py). Recognition includes regional Indian dishes, preparation, ingredients and a plausible edible mass interval. Provider responses undergo structured validation and checks for inappropriate content and configured secret echoes before use. Gemini receives a compact JSON output constraint to avoid its grammar complexity limit, while the complete schema remains in the trusted prompt and is strictly validated by Pydantic on the server.

[engine.py](backend/engine.py) checks an optional IFCT reference file by exact case-insensitive name or query, then searches USDA. Successful USDA matches are cached in memory for up to 24 hours. If data is unavailable or no match is accepted, the per-100-g estimate from the recognition response is used, and the UI identifies that source. Label mode instead scales OCR readings from their printed gram basis. Check transcription against the package. Repeating a successful scan with the same normalized image, browser owner and scan mode within two minutes can reuse the in-memory validated result, without storing the photo in the cache or making another vision request. A repeated scan still creates a history entry.

For each nutrient the API computes `reference × edible grams / 100` and sums the unrounded contributions. A missing contribution makes the corresponding total unknown. Low and high totals vary mass alone. They cannot capture every recipe change, hidden fat, sauce or misidentification. Even database-backed results are estimates, unsuitable as verified measurements or medical guidance.

### Optional Indian food composition data

Supply your own authorized ICMR-NIN IFCT extract as a UTF-8 JSON object in a private location. Set `IFCT_FILE` to its path on the API host. Each key is a food name or alias. Its value must contain the official `code` and a `reference` object with per-100-g nutrient keys from `backend.engine.IDS`. Omit unknown values. Use kcal for energy, grams for macronutrients, fibre and sugar, micrograms for vitamins A (RAE), D, K, B12 and folate, and milligrams for remaining micronutrients. Match preparation states carefully. No IFCT dataset is bundled.

## API and storage

See [interactive API documentation](http://127.0.0.1:8176/docs) when running locally. For authenticated local or same-origin demo data endpoints, the client supplies `Authorization: Bearer <random UUID v4>`. Health and configuration endpoints do not require this token. Generate one token per browser and reuse it. Possession grants access to that history. Clearing browser storage loses access without deleting server data. Delete meals first if needed.

| Endpoint | Behavior |
|---|---|
| GET /api/health | Process health |
| GET /api/config | Whether protected scanning is enabled and configured |
| GET /api/scan-access | Validate the private scan access code in protected demo mode |
| GET /api/sample | Unsaved illustrative meal |
| GET /api/foods | Supported manual food selection names |
| POST /api/analyze | Multipart `file` and `mode` of `meal` or `label` |
| PATCH /api/meals/{id} | JSON with zero-based `index` and `grams`, `name`, `confirm` or `remove`. Append using a supported name and grams. Editing the sample returns a new ID. |
| GET /api/meals/{id}/nutrition | The authenticated owner's saved meal and nutrient estimates |
| GET /api/history | Newest 50 meals, older entries automatically deleted |
| DELETE /api/meals/{id} | Remove a saved meal |

SQLite defaults to `~/.nutrilens.sqlite3`. Override with `SQLITE_PATH` or supply `DATABASE_URL` for PostgreSQL. The API initializes [schema.sql](backend/schema.sql) and enables row-level security on PostgreSQL. Use a dedicated table owner. Only the token digest and meal data are saved. Images may be spooled during processing and are sent to the selected AI provider. Review its data handling terms before sharing sensitive images.

## Hosted public demo with protected scanning

The free Render Docker service builds the frontend and serves it from the same origin as FastAPI. `NUTRISCAN_HOSTED_DEMO=1` allows anyone to explore the illustrative meal, edit portions and export the result. A server-generated `NUTRISCAN_SCAN_CODE` (at least 32 characters by default) is required for new photo analysis or supported manual food-name changes. Only if the service owner explicitly accepts the higher quota-use risk may `NUTRISCAN_ALLOW_SHORT_CODE=1` permit a code of 6 or more characters. Enter that code using **Unlock scans** in the browser; it is held only in memory until reload or lock. Do not share the Gemini key itself. Set `GEMINI_API_KEY` in Render's Environment panel; optionally set `USDA_API_KEY`. The live demo currently supports Gemini and USDA lookups, with AI estimates for unavailable food matches. Use a dedicated USDA key for regular usage instead of the limited demo key. No credentials are included in the frontend bundle. Without the server-side key and access code configured, real scans fail closed. The supplied Render blueprint allows 3 quota-metered scan or manual lookup operations per minute and 10 per day per IP address and browser identity, subject to a global 20-per-day limit, with concurrency limited to 2. Explicit transient Gemini server errors (HTTP 500, 502, 503, 504) may get one short, jittered retry, charged against the same quotas and covered by the same overall deadline. Quota, request, credential, timeout and invalid-response errors are not retried automatically. Rate limits are process-local and can reset on restart, so also enforce spending limits on the provider account. The free instance sleeps after inactivity; SQLite meal history is ephemeral and may disappear after restarts. Use persistent PostgreSQL if retaining history is required.

## Test and deploy

For live checks, set `LIVE_USDA=1` with your USDA key and run `python -m pytest tests/test_live.py -s`. Set `LIVE_VISION=1` only to send the bundled sample to the configured provider and incur API charges. These tests are skipped by default.

Run `python -m pytest -q`, `npm test` and `npm run build`. CI also tests a PostgreSQL round trip and builds the Docker image. Mock providers exercise parsing and errors without proving live model quality. Use the real scan procedure above before release.

1. For the single-origin protected demo, import the GitHub repository as a [Render Blueprint](https://render.com/docs/blueprint-spec) using `render.yaml`, or create a free Docker web service using the root Dockerfile and the same environment settings. Set the rotated Gemini key and optional USDA key. The Blueprint generates the scan code. For durable history, provision an authorized PostgreSQL database separately and set `DATABASE_URL`.
2. If you instead deploy the old split frontend and backend architecture with `NUTRISCAN_HOSTED_DEMO=0`, production data endpoints intentionally require an authenticated server-side gateway. Deploy a gateway that authenticates users and injects the verified identity, client IP, and server-only `NUTRILENS_GATEWAY_SECRET` headers. Use the gateway origin as `VITE_API_URL` (no trailing slash or `/api`) when deploying the Vite frontend to [Vercel](https://vercel.com/docs/project-configuration/vercel-json). A direct public Render API URL will return 401 for protected endpoints. Never place the gateway secret or provider keys in frontend variables.
3. Check the deployed health endpoint, test a scan, refresh history, then delete the test meal. Verify database backups, configure a deletion schedule and enforce provider spending caps before public access.

Local browser tokens provide anonymous history, with no account recovery. Hosted gateway mode fails closed unless an authenticated server-side gateway provides trusted identity. The optional same-origin hosted demo uses anonymous browser UUIDs for sample/history ownership and checks the private scan code before image analysis or manual food-name lookups, including cached scans. The gateway itself is not bundled with this repository; configure it before publishing a working public deployment. Rate limits are per process and client identity/IP; see the blueprint for the hosted demo limits above. Use a shared edge limiter, upstream body limits and trusted proxy settings before scaling. Keep request timeouts above the 80-second analysis budget. A 422 indicates invalid input or an unclear image, 429 signals throttling, 503 can indicate missing credentials, and 502 or 504 can signal provider failure.
