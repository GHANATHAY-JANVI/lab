# n8n webhook workflow

The Streamlit app is the source of truth for invoices. n8n is an optional external automation service.

## Create an authenticated receiver

1. Add a **Webhook** node, set method `POST`, choose **Header Auth**, and create/select a header credential with:
   - Header name: `X-Webhook-Token`
   - Value: the same secret used for `N8N_WEBHOOK_TOKEN` in Streamlit's environment.
2. Use immediate response mode, activate the workflow, and copy the production webhook URL.
3. In Streamlit's environment configure `N8N_WEBHOOK_URL` and `N8N_WEBHOOK_TOKEN`. Never expose the token in browser code or commit it to Git.

## Route event types

Connect a Switch node to the Webhook and evaluate `{{$json.body.event_type}}`:

- `invoice.created` → approval notification
- `invoice.approval.updated` → approved/rejected notification
- `invoice.payment.updated` → payment-state notification
- `invoice.deleted` → record-deleted notification

The invoice data is under `$json.body.invoice`. Useful fields: `id`, `vendor_name`, `vendor_gstin`, `invoice_number`, `invoice_date`, `due_date`, `currency`, `total`, `approval_status`, `payment_status`, `validation_issues`.

Use `{{$json.body.event_id}}` as an idempotency key in any downstream system. Delivery may be retried from the app's **Automations** page if n8n is unavailable; retries can therefore represent the same logical event.

## Security and limits

- The webhook token is sent in `X-Webhook-Token`; use HTTPS and an n8n Header Auth credential.
- Event payloads contain structured invoice fields only—no PDF bytes or extracted raw text.
- Use synthetic invoices in the workshop.
- A failed n8n send does not undo a saved invoice or approval. Review and retry from Streamlit.
- For scheduled overdue reminders, create a separate Schedule Trigger workflow and use a read-only database credential. Keep payment execution manual.
- If self-hosting n8n, deploy it separately from Streamlit and configure durable storage and n8n's credential-encryption key.
