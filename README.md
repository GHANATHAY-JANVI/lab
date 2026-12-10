# AI Finance Automation & Intelligent Invoice Management

A workshop-ready Streamlit app that combines Gemini document AI, PostgreSQL/SQLite, human review, audit history, reports, and optional n8n workflow automation. For the full illustrated walkthrough, open `PROJECT_SETUP_GUIDE.html`.

> **Use synthetic invoices only.** Invoice text or document images are sent to Gemini. The app stores structured fields, approval/payment states, audit history, and (when configured) minimal n8n event payloads. It does not save original PDF/image bytes or raw extracted text. This is a teaching demo, not accounting/tax advice or a production multi-tenant finance system.

## What it does

- **PDF and image intake:** text PDFs use local text extraction; scanned PDFs and PNG/JPEG invoices are sent to Gemini's document/image understanding for OCR-style extraction.
- **Review before save:** human-editable vendor, GSTIN, invoice numbers, dates, currency, totals, and line items.
- **Validation:** required fields, basic 15-character GSTIN format check, date consistency, negative totals, and subtotal/tax arithmetic. GSTIN is not checked against the GST portal.
- **Duplicates:** exact file hash and normalized vendor + invoice number.
- **Human-in-the-loop approvals:** pending/approved/rejected queue; optional INR-only suggested lane thresholds (configurable demo values, not policy).
- **Payment tracking:** mark paid/unpaid manually; no payment is initiated.
- **Operations dashboard:** totals by currency, pending approvals, unpaid balances, overdue invoices, and invoices due within seven days.
- **Audit trail:** records invoice creation, approval decisions, payment-state changes, and deletion.
- **Exports:** Excel workbook with invoice and summary sheets, plus CSV.
- **Optional n8n integration:** authenticated webhook events for `invoice.created`, `invoice.approval.updated`, `invoice.payment.updated`, and `invoice.deleted`. Events are committed to an outbox with the invoice change; failed deliveries can be retried from the Automations page.
- **Invoice Q&A:** grounded on the selected invoice(s); up to 50 latest records for all-invoice scope.
- **Access gate:** one shared `APP_PASSWORD` protects the demo. It is not per-user identity or role-based access control.

The INR approval suggestions default to under ₹10,000 → Manager, ₹10,000–₹50,000 → Finance manager, and above ₹50,000 → Admin. Change `APPROVAL_MANAGER_LIMIT_INR` and `APPROVAL_FINANCE_LIMIT_INR` for your teaching example. These values do not represent universal rules.

## Local setup (Windows PowerShell)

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

4. Create `.env` only if it does not already exist, then edit it. This avoids overwriting a key/password you have already set:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   notepad .env
   ```

   Set a real `GEMINI_API_KEY`, a unique `APP_PASSWORD`, and (optionally) `GEMINI_MODEL`. The project default is `gemini-4-hydrogen`; the model is configurable in case availability changes. Never commit `.env` or put credentials in source code.

5. Start Streamlit:

   ```powershell
   python -m streamlit run app.py
   ```

6. Open the local address Streamlit prints (normally `http://localhost:8501`) and use `APP_PASSWORD` to sign in.

Local SQLite is created at `data/invoices.db`. Existing local databases are upgraded in place with the added workflow columns. Keep backups before experimenting with real databases.

## Optional n8n workflow setup

For a complete visual walkthrough, open `PROJECT_SETUP_GUIDE.html` in a browser. n8n runs as a **separate service**, not inside Streamlit. n8n Cloud is easiest for a short workshop; the included `compose.n8n.yml` starts a local n8n instance for development.

### Start n8n locally from this project

1. Install/start Docker Desktop.
2. Generate two different secrets (run each command separately) and add them to `.env` as `N8N_ENCRYPTION_KEY` and `N8N_WEBHOOK_TOKEN`:

   ```powershell
   py -3 -c "import secrets; print(secrets.token_hex(32))"
   py -3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

3. Start n8n from the project root and open `http://localhost:5678`:

   ```powershell
   docker compose -f compose.n8n.yml up -d
   ```

### Build and activate the workflow

1. In n8n create a **Webhook** node:
   - Method: `POST`
   - Authentication: **Header Auth**
   - Header name: `X-Webhook-Token`
   - Header value: the same secret you set as `N8N_WEBHOOK_TOKEN`
   - Response: respond immediately
2. Add a **Switch** node after the Webhook. Route on `{{$json.body.event_type}}` with cases:
   - `invoice.created`
   - `invoice.approval.updated`
   - `invoice.payment.updated`
   - `invoice.deleted`
3. Connect the branches to Gmail, Telegram, Slack, or other nodes after adding credentials in n8n. Example values include `{{$json.body.invoice.vendor_name}}`, `{{$json.body.invoice.invoice_number}}`, `{{$json.body.invoice.total}}`, and `{{$json.body.invoice.currency}}`.
4. Use the production Webhook URL and activate the workflow. Set these in the Streamlit app's environment:
   - `N8N_WEBHOOK_URL` = production URL
   - `N8N_WEBHOOK_TOKEN` = matching secret
5. Save a synthetic invoice or change its approval/payment status. Check **Automations** for delivery state. Failed events can be retried. Use `event_id` in downstream workflows as an idempotency key so a retry does not send duplicate notifications.

The app sends an `X-Webhook-Token` header over HTTPS and does not send PDFs or extracted raw text to n8n. Events include structured invoice fields, so continue using synthetic data. A daily reminder workflow can be added separately with an n8n Schedule Trigger and a read-only database credential; no payment action should be automated for this workshop.

## Deploy the Streamlit app on Render

### 1. Push to GitHub

The repository should contain the project source, not `.env`, `.venv`, local database files, or the generated project ZIP. `.gitignore` excludes these artifacts.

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
- `N8N_WEBHOOK_URL` and `N8N_WEBHOOK_TOKEN` — optional, only when n8n is configured

Deploy, sign in, test with synthetic data, and verify a saved invoice remains after restart. The app uses PostgreSQL when `DATABASE_URL` is set; local SQLite on an ephemeral web-service filesystem is not cloud persistence.

### Render free-plan note

Free web services may spin down after inactivity, and free PostgreSQL databases have limited lifetime/backup behavior. Check Render's current limits before a workshop. Use a paid database for data you need to retain.

## Three-hour workshop plan

| Minutes | Activity |
| --- | --- |
| 00–15 | Architecture, environment, and privacy |
| 15–40 | PDF/image intake and Gemini OCR |
| 40–60 | Structured extraction, GSTIN format, and validation |
| 60–80 | PostgreSQL and duplicate detection |
| 80–90 | Break |
| 90–110 | Approval queue and audit trail |
| 110–130 | Due-date dashboard and Excel/CSV reports |
| 130–155 | n8n webhook + notification workflow |
| 155–170 | Deploy the Streamlit app to Render |
| 170–180 | Test end-to-end and discuss extensions |

Prepare Gemini, GitHub, Render, and n8n accounts before class. In a three-hour session, implement one n8n notification flow hands-on; keep other integrations as demonstrations.

## Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q app.py db.py services.py automation.py tests
```

Tests use mocked Gemini/n8n calls and do not require live API credentials.

## Deliberate extension points

LangGraph agents, ChromaDB/RAG, multi-user role-based authentication, FastAPI, and natural-language SQL are not in the core workshop scope. Add them only after defining access controls and read-only tools. No automatic payments are implemented.
