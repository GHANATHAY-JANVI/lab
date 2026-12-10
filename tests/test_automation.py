import os
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from automation import deliver_automation_event, enqueue_automation_event
from db import AutomationEvent, Base, Invoice


class AutomationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    def tearDown(self):
        self.engine.dispose()

    def test_event_is_queued_transactionally_and_delivered_with_header_auth(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "https://example.invalid/webhook", "N8N_WEBHOOK_TOKEN": "test-secret"}):
            with self.Session() as session:
                invoice = Invoice(
                    vendor_name="Synthetic Co", vendor_gstin="29ABCDE1234F1Z5", vendor_key="synthetic co",
                    invoice_number="DEMO-1", invoice_key="demo-1", invoice_date=date(2026, 1, 1),
                    due_date=date(2026, 2, 1), currency="INR", subtotal=Decimal("100"), tax=Decimal("18"),
                    total=Decimal("118"), description="Synthetic", line_items=[], validation_issues=[],
                    file_sha256="e" * 64, extraction_method="Gemini document OCR",
                )
                session.add(invoice)
                session.flush()
                event_id = enqueue_automation_event(session, invoice, "invoice.created")
                session.commit()
            with patch("automation.SessionLocal", self.Session), patch("automation.requests.post") as post:
                post.return_value.raise_for_status.return_value = None
                status, error = deliver_automation_event(event_id)
            self.assertEqual(status, "delivered")
            self.assertIsNone(error)
            self.assertEqual(post.call_args.kwargs["headers"]["X-Webhook-Token"], "test-secret")
            payload = post.call_args.kwargs["json"]
            self.assertEqual(payload["event_type"], "invoice.created")
            self.assertEqual(payload["invoice"]["vendor_gstin"], "29ABCDE1234F1Z5")
            self.assertNotIn("pdf", str(payload).casefold())
            with self.Session() as session:
                event = session.get(AutomationEvent, event_id)
                self.assertEqual(event.status, "delivered")
                self.assertEqual(event.attempts, 1)

    def test_event_not_queued_without_configuration(self):
        with patch.dict(os.environ, {"N8N_WEBHOOK_URL": "", "N8N_WEBHOOK_TOKEN": ""}):
            with self.Session() as session:
                invoice = Invoice(
                    vendor_name="Synthetic Co", vendor_key="synthetic co", invoice_number="1", invoice_key="1",
                    currency="USD", line_items=[], validation_issues=[], file_sha256="f" * 64,
                )
                session.add(invoice)
                session.flush()
                self.assertIsNone(enqueue_automation_event(session, invoice, "invoice.created"))


if __name__ == "__main__":
    unittest.main()
