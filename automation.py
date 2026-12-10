"""Optional transactional outbox delivery to an authenticated n8n Webhook."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import requests
from sqlalchemy.orm import Session

from db import AutomationEvent, Invoice, SessionLocal


def automation_configured() -> bool:
    return bool(os.getenv("N8N_WEBHOOK_URL", "").strip() and os.getenv("N8N_WEBHOOK_TOKEN", "").strip())


def invoice_event_payload(invoice: Invoice, event_type: str) -> dict[str, Any]:
    """Send only the structured fields needed for a workflow; never a PDF/raw text."""
    return {
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "invoice": {
            "id": invoice.id,
            "vendor_name": invoice.vendor_name,
            "vendor_gstin": invoice.vendor_gstin,
            "invoice_number": invoice.invoice_number,
            "invoice_date": invoice.invoice_date.isoformat() if invoice.invoice_date else None,
            "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
            "currency": invoice.currency,
            "subtotal": str(invoice.subtotal) if invoice.subtotal is not None else None,
            "tax": str(invoice.tax) if invoice.tax is not None else None,
            "total": str(invoice.total) if invoice.total is not None else None,
            "approval_status": invoice.approval_status,
            "payment_status": invoice.payment_status,
            "extraction_method": invoice.extraction_method,
            "validation_issues": invoice.validation_issues or [],
        },
    }


def enqueue_automation_event(session: Session, invoice: Invoice, event_type: str) -> int | None:
    """Add an event in the same DB transaction as its invoice change."""
    if not automation_configured():
        return None
    event = AutomationEvent(event_type=event_type, payload={"event_type": event_type}, status="queued")
    session.add(event)
    session.flush()
    event.payload = {"event_id": event.id, **invoice_event_payload(invoice, event_type)}
    session.flush()
    return event.id


def deliver_automation_event(event_id: int) -> tuple[str, str | None]:
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    token = os.getenv("N8N_WEBHOOK_TOKEN", "").strip()
    if not url or not token:
        return "failed", "Configure both N8N_WEBHOOK_URL and N8N_WEBHOOK_TOKEN."

    with SessionLocal() as session:
        event = session.get(AutomationEvent, event_id)
        if event is None:
            return "missing", "Automation event was not found."
        if event.status == "delivered":
            return "delivered", None
        payload = dict(event.payload)
        event.status = "sending"
        event.attempts += 1
        event.last_error = None
        session.commit()

    try:
        response = requests.post(
            url,
            json=payload,
            headers={"X-Webhook-Token": token, "X-Event-Type": str(payload.get("event_type", "invoice.event"))},
            timeout=(3.05, 10),
        )
        response.raise_for_status()
        new_status, error = "delivered", None
    except requests.RequestException as exc:
        # Do not echo configured URL/token or request headers into the UI/log table.
        code = getattr(getattr(exc, "response", None), "status_code", None)
        suffix = f" HTTP {code}" if code else ""
        new_status, error = "failed", f"Webhook delivery failed: {type(exc).__name__}.{suffix}"

    with SessionLocal() as session:
        event = session.get(AutomationEvent, event_id)
        if event is not None:
            event.status = new_status
            event.last_error = error
            event.delivered_at = datetime.now(timezone.utc) if new_status == "delivered" else None
            session.commit()
    return new_status, error
