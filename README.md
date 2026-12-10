# AI Invoice Processing & Conversational Finance Assistant

A workshop-ready Streamlit application for text-based invoice PDF upload, Gemini extraction, deterministic validation, duplicate detection, SQLite/PostgreSQL persistence, invoice Q&A, and a small finance dashboard.

> **Demo safety:** Use synthetic invoices only. Invoice text is sent to the Gemini API when extraction runs, and selected structured invoice fields are sent when chatting. The app does not store original PDF bytes or raw extracted text, but the structured fields are stored in the database. Gemini calls use `store=False`; provider processing still occurs, so keep using synthetic data. This is not a production accounting, tax, or payment system. It has a shared app password, not per-user accounts or tenant separation.

## Features

- Upload text-based PDFs (10 MB, 30-page, 40,000 extracted-character limits).
- Use Gemini to extract vendor, invoice number, dates, currency, amounts, description, and line items.
- Review and edit extracted values before saving.
- Run basic checks for missing fields, date ordering, negative totals, and subtotal + tax consistency.
- Detect duplicates by identical PDF hash and by vendor + invoice number.
- Store data in SQLite locally or PostgreSQL via `DATABASE_URL`.
- Ask questions about one invoice or up to the latest 50 invoices.
- Show totals grouped by currency, monthly totals, and vendor totals.
- Gate access behind the `APP_PASSWORD` environment variable.
- Use Gemini Interactions with structured JSON output and `store=False` for stateless API requests.

Scanned/image-only PDFs are not OCR'd. For those, use a text-based PDF for the demo or add an OCR step separately.

## Run locally (Windows PowerShell)

1. Install Python 3.11 or newer.
2. Create and activate a virtual environment:

   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

4. Create `.env` from the template and edit it:

   ```powershell
   Copy-Item .env.example .env
   ```

   Set `GEMINI_API_KEY` from Google AI Studio and choose a strong `APP_PASSWORD`. Do not commit `.env` or expose your Gemini key. The default model is `gemini-3.8-flash`; `GEMINI_MODEL` can be changed if Google updates model availability.

5. Start the application:

   ```powershell
   python -m streamlit run app.py
   ```

6. Open the local URL printed in the terminal (typically `http://localhost:8501`) and sign in with `APP_PASSWORD`.

The first local run creates `data/invoices.db`. The original PDFs are not retained.

## Deploy on Render

### A. Put the project in GitHub

1. Create a new, empty **private** GitHub repository (recommended for a finance-themed demo).
2. From this project folder, run:

   ```powershell
   git init
   git add .
   git commit -m "Build AI invoice finance assistant"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
   git push -u origin main
   ```

3. Confirm `.env` is ignored and no API key or real invoices were committed.

### B. Create persistent database on Render

1. In the Render Dashboard choose **New → PostgreSQL**.
2. Choose a database name and a region. Use the same region for the web service.
3. Create the database. Copy its **Internal Database URL** (do not publish it).

### C. Create the web service

1. Choose **New → Web Service** and connect the GitHub repository.
2. Set runtime/language to **Python**.
3. Use these commands:

   **Build command**
   ```text
   pip install -r requirements.txt
   ```

   **Start command**
   ```text
   streamlit run app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true
   ```

4. Under **Environment**, add:
   - `GEMINI_API_KEY` = your Gemini API key (secret)
   - `GEMINI_MODEL` = `gemini-3.8-flash` (optional; defaulted by the app)
   - `APP_PASSWORD` = a long, unique shared password
   - `DATABASE_URL` = the Postgres **Internal Database URL** from step B
5. Deploy, wait for the build to finish, open the generated `onrender.com` address, sign in, and test with synthetic invoices.

Render needs the web service to bind on `0.0.0.0` and the supplied `PORT`; the start command above does so.

### D. Verify persistence

Upload a synthetic invoice, note its record, redeploy or restart the service, then check that the record remains. The app uses PostgreSQL whenever `DATABASE_URL` is configured. Do not use the local SQLite default as cloud storage: The free web-service filesystem is ephemeral (and free services cannot attach a persistent disk); this project therefore uses Postgres for cloud persistence.

### Render free-tier caveats (check before class)

Render's free web services can spin down after 15 minutes of inactivity, so the next visit may take about a minute to wake. Render says free Postgres databases expire 30 days after creation and have no backups; they are fine for a short workshop, not durable portfolio data. Use a paid database plan for records that must persist, and check current plan/pricing/retention details in Render before class.

## Three-hour workshop sequence

| Minutes | Activity |
| --- | --- |
| 00–20 | Architecture and setup |
| 20–50 | PDF upload and text extraction |
| 50–75 | Gemini extraction |
| 75–95 | Validation and duplicate detection |
| 95–105 | Break |
| 105–125 | SQLite/PostgreSQL persistence |
| 125–145 | Ask about invoices |
| 145–160 | Dashboard |
| 160–175 | Render deployment |
| 175–180 | Live demo and wrap-up |

Prepare the GitHub repository, Render account, API key, and database in advance; a 15-minute deployment window is tight if accounts or permissions need troubleshooting.

## Tests

Run the lightweight unit tests (no API key or external service required):

```powershell
python -m unittest discover -s tests -v
```

Or run a syntax check:

```powershell
python -m compileall -q .
```
