"""Database configuration, models, and small in-place schema migrations."""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Date, DateTime, Integer, JSON, Numeric, String, Text, UniqueConstraint, create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./data/invoices.db").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite" and parsed.database not in (None, ":memory:"):
        Path(parsed.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
    return url


DATABASE_URL = _database_url()
_engine_options: dict = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    _engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(DATABASE_URL, **_engine_options)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("vendor_key", "invoice_key", name="uq_invoice_vendor_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    vendor_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    vendor_gstin: Mapped[str | None] = mapped_column(String(20), nullable=True)
    vendor_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(160), nullable=True)
    invoice_key: Mapped[str | None] = mapped_column(String(160), nullable=True)
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str] = mapped_column(String(12), default="USD", nullable=False)
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    tax: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    line_items: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    validation_issues: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(80), default="Text extraction", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    approver_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    approval_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(40), default="invoice", nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    actor: Mapped[str] = mapped_column(String(160), default="demo user", nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class AutomationEvent(Base):
    __tablename__ = "automation_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="queued", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# create_all does not add columns to an already-existing SQLite/Postgres table.
# Keep this small migration list compatible with both supported backends.
_INVOICE_MIGRATIONS = {
    "extraction_method": "VARCHAR(80) NOT NULL DEFAULT 'Text extraction'",
    "vendor_gstin": "VARCHAR(20) NULL",
    "approval_status": "VARCHAR(20) NOT NULL DEFAULT 'pending'",
    "approver_name": "VARCHAR(160) NULL",
    "approval_note": "TEXT NULL",
    "approval_updated_at": "TIMESTAMP NULL",
    "payment_status": "VARCHAR(20) NOT NULL DEFAULT 'unpaid'",
}


def init_db(bind: Engine | None = None) -> None:
    target = bind or engine
    Base.metadata.create_all(bind=target)
    columns = {column["name"] for column in inspect(target).get_columns("invoices")}
    with target.begin() as connection:
        for name, declaration in _INVOICE_MIGRATIONS.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE invoices ADD COLUMN {name} {declaration}"))
