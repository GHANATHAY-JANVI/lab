import unittest
from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from db import Base, Invoice


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    def tearDown(self):
        self.engine.dispose()

    def make_invoice(self, *, invoice_number="INV-1", digest="a" * 64):
        return Invoice(
            vendor_name="Acme",
            vendor_key="acme",
            invoice_number=invoice_number,
            invoice_key=invoice_number.casefold(),
            invoice_date=date(2026, 1, 1),
            currency="USD",
            subtotal=Decimal("100.00"),
            tax=Decimal("10.00"),
            total=Decimal("110.00"),
            line_items=[{"description": "demo", "amount": 110}],
            validation_issues=[],
            file_sha256=digest,
        )

    def test_invoice_round_trip(self):
        with self.Session() as session:
            session.add(self.make_invoice())
            session.commit()
        with self.Session() as session:
            saved = session.scalar(select(Invoice))
            self.assertEqual(saved.total, Decimal("110.00"))
            self.assertEqual(saved.line_items[0]["description"], "demo")
            self.assertEqual(saved.invoice_date, date(2026, 1, 1))

    def test_duplicate_vendor_invoice_is_rejected(self):
        with self.Session() as session:
            session.add(self.make_invoice())
            session.commit()
            session.add(self.make_invoice(digest="b" * 64))
            with self.assertRaises(IntegrityError):
                session.commit()

    def test_duplicate_file_hash_is_rejected(self):
        with self.Session() as session:
            session.add(self.make_invoice())
            session.commit()
            session.add(self.make_invoice(invoice_number="INV-2"))
            with self.assertRaises(IntegrityError):
                session.commit()


if __name__ == "__main__":
    unittest.main()
