import unittest
from types import SimpleNamespace
from unittest.mock import patch
from datetime import date
from decimal import Decimal

from services import (
    InvoiceInputError,
    extract_pdf_text,
    invoice_status,
    invoice_keys,
    parse_invoice_json,
    sha256_bytes,
    chat_with_invoices,
    validate_invoice,
)


class ServiceTests(unittest.TestCase):
    def test_pdf_rejects_non_pdf(self):
        with self.assertRaisesRegex(InvoiceInputError, "does not look like a PDF"):
            extract_pdf_text(b"not a pdf")

    def test_pdf_rejects_empty(self):
        with self.assertRaisesRegex(InvoiceInputError, "empty"):
            extract_pdf_text(b"")

    def test_hash_is_stable(self):
        self.assertEqual(sha256_bytes(b"abc"), sha256_bytes(b"abc"))
        self.assertNotEqual(sha256_bytes(b"abc"), sha256_bytes(b"abcd"))

    def test_parse_json_and_code_fence(self):
        value = parse_invoice_json('```json\n{"vendor_name":"Acme", "line_items": []}\n```')
        self.assertEqual(value["vendor_name"], "Acme")
        self.assertEqual(value["line_items"], [])

    def test_invalid_json_raises_helpful_error(self):
        with self.assertRaises(InvoiceInputError):
            parse_invoice_json("not json")

    def test_validation_success(self):
        issues = validate_invoice({
            "vendor_name": "Acme", "invoice_number": "A-1",
            "invoice_date": date(2026, 1, 1), "due_date": date(2026, 2, 1),
            "subtotal": Decimal("100.00"), "tax": Decimal("10.00"), "total": Decimal("110.00"),
        })
        self.assertEqual(issues, [])
        self.assertEqual(invoice_status(issues), "Looks consistent")

    def test_validation_detects_mismatch_and_missing_values(self):
        issues = validate_invoice({"vendor_name": "Acme", "subtotal": "100", "tax": "10", "total": "125"})
        self.assertTrue(any(issue.startswith("ERROR:") and "invoice number" in issue.casefold() for issue in issues))
        self.assertTrue(any(issue.startswith("WARNING:") and "does not equal" in issue for issue in issues))
        self.assertEqual(invoice_status(issues), "Needs review")

    def test_chat_keeps_stateless_interaction_steps_client_side(self):
        model_step_1 = {"type": "model_output", "content": [{"type": "text", "text": "Acme has one invoice."}]}
        model_step_2 = {"type": "model_output", "content": [{"type": "text", "text": "It is due soon."}]}
        response_1 = SimpleNamespace(output_text="Acme has one invoice.", steps=[SimpleNamespace(model_dump=lambda **kwargs: model_step_1)])
        response_2 = SimpleNamespace(output_text="It is due soon.", steps=[SimpleNamespace(model_dump=lambda **kwargs: model_step_2)])
        with patch("services.genai.Client") as make_client:
            client = make_client.return_value
            client.interactions.create.side_effect = [response_1, response_2]
            first_answer, history = chat_with_invoices("How many invoices?", [{"vendor_name": "Acme"}], "key")
            self.assertEqual(first_answer, "Acme has one invoice.")
            first_request = client.interactions.create.call_args_list[0].kwargs
            self.assertFalse(first_request["store"])
            self.assertEqual(first_request["input"][0]["type"], "user_input")
            second_answer, updated = chat_with_invoices(
                "When is it due?", [{"vendor_name": "Acme"}], "key", interaction_history=history
            )
            second_request = client.interactions.create.call_args_list[1].kwargs
            self.assertEqual(second_answer, "It is due soon.")
            self.assertEqual(second_request["input"][1], model_step_1)
            self.assertEqual(second_request["input"][-1]["type"], "user_input")
            self.assertEqual(updated[-1], model_step_2)

    def test_duplicate_key_normalization(self):
        self.assertEqual(invoice_keys("  ACME  Corp ", " INV-01 "), ("acme corp", "inv-01"))


if __name__ == "__main__":
    unittest.main()
