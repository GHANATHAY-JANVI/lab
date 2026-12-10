# AI Invoice Processing & Finance Operations Assistant

A workshop-ready Streamlit application for Gemini-powered invoice extraction, human review, approval tracking, finance dashboards, audit history, and Excel/CSV reporting.

> **Use synthetic invoices only.** Invoice text or document images are sent to Gemini. The app stores structured fields, approval/payment states, and audit history. It does not save original PDF/image bytes or raw extracted text. This is a teaching demo, not accounting/tax advice or a production multi-tenant finance system.

## Features

- **PDF and image intake:** text PDFs use local text extraction; scanned PDFs and PNG/JPEG invoices are sent to Gemini for document/image OCR-style extraction.
- **Review before save:** correct vendor, GSTIN, invoice numbers, dates, currency, totals, and line items.
- **Validation:** required fields, basic GSTIN format check, date consistency, negative totals, and subtotal/tax arithmetic. GSTIN is not checked against the GST portal.
- **Duplicates:** exact file hash and normalized vendor + invoice number.
- **Human approval queue:** pending/approved/rejected decisions with reviewer notes and audit records.
- **Manual payment status:** mark unpaid/paid; no payment is initiated.
- **Operations dashboard:** totals by currency, approval counts, unpaid balances, overdue invoices, and invoices due in seven days.
- **Audit trail:** records invoice creation, approval decisions, payment-state changes, and deletion.
- **Exports:** Excel workbook with invoice and summary sheets, plus CSV.
- **Invoice Q&A:** grounded on selected invoice(s); up to 50 latest records for all-invoice scope.
- **Access gate:** one shared `APP_PASSWORD`; not per-user identity or role-based access control.

INR approval suggestions default to under ₹10,000 → Manager, ₹10,000–₹50,000 → Finance manager, and above ₹50,000 → Admin. Change `APPROVAL_MANAGER_LIMIT_INR` and `APPROVAL_FINANCE_LIMIT_INR` for your teaching example. These are demo thresholds, not universal rules.

## Full setup guide

Open **`PROJECT_SETUP_GUIDE.html`** from this folder in a browser for the detailed visual walkthrough covering the Gemini key, local setup, app usage, GitHub, Render, verification, and troubleshooting.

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

4. Create `.env` only if it does not already exist, then edit it. This avoids overwriting a key/password already configured:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   notepad .env
   ```

   Set `GEMINI_API_KEY`, a unique `APP_PASSWORD`, and optionally `GEMINI_MODEL`. Project default: `gemini-4-hydrogen`. Never commit `.env` or put credentials in source code.

5. Start Streamlit:

   ```powershell
   python -m streamlit run app.py
   ```

6. Open the local address Streamlit prints (normally `http://localhost:8501`) and sign in with `APP_PASSWORD`.

Local SQLite is created at `data/invoices.db`. Existing local databases are upgraded in place with the added invoice columns. Keep backups before experimenting with any non-demo database.

## Deploy on Render

### 1. Push to GitHub

The current project source is in `prasadt26/AI_Invoice_Processing` on `main`. `.gitignore` excludes `.env`, `.venv`, local database files, and the generated ZIP.

### 2. Create Render PostgreSQL

1. Create a PostgreSQL database in Render.
2. Choose the same region for PostgreSQL and the web service.
3. Copy its **Internal Database URL** for `DATABASE_URL`.

### 3. Create a Web Service

Connect the GitHub repository and use:

**Build command**
```text
pip install -r requirements.txt
```

**Start command**
```text
streamlit run app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true
```

### 4. Add Render environment variables

- `GEMINI_API_KEY` — secret Gemini API key
- `GEMINI_MODEL` — optional; project default is `gemini-4-hydrogen`
- `APP_PASSWORD` — strong shared password
- `DATABASE_URL` — Render PostgreSQL Internal Database URL
- `APP_TIMEZONE` — optional; default `Asia/Kolkata`
- `APPROVAL_MANAGER_LIMIT_INR` — optional; default `10000`
- `APPROVAL_FINANCE_LIMIT_INR` — optional; default `50000`

Deploy, sign in, test with synthetic data, and verify a saved invoice remains after restart. The app uses PostgreSQL when `DATABASE_URL` is set; local SQLite on an ephemeral filesystem is not cloud persistence.

Check Render's current free-plan and database retention limits before a workshop. Use a paid database for data you need to retain.

## Three-hour workshop plan

| Minutes | Activity |
| --- | --- |
| 00–15 | Architecture, keys, and privacy |
| 15–40 | PDF/image intake and Gemini OCR |
| 40–60 | Structured extraction, GSTIN format, and validation |
| 60–80 | PostgreSQL and duplicate detection |
| 80–90 | Break |
| 90–110 | Approval queue and audit trail |
| 110–130 | Due-date dashboard and Excel/CSV reports |
| 130–150 | Invoice Q&A and report review |
| 150–170 | Render deployment |
| 170–180 | End-to-end test and extension discussion |

Prepare Gemini, GitHub, and Render accounts before class.

## Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py db.py services.py tests
```

Tests use mocked Gemini calls and do not require live API credentials.

## Deliberate extension points

LangGraph agents, vector search/RAG, multi-user role-based authentication, FastAPI, and natural-language SQL are not in the core workshop scope. Add them only after defining access controls and read-only tools. No automatic payments are implemented.
