"""AI Invoice Processing & Conversational Finance Assistant."""
from __future__ import annotations

import hmac
import json
import os
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db import Invoice, SessionLocal, init_db
from services import (
    InvoiceInputError,
    chat_with_invoices,
    extract_invoice_with_gemini,
    extract_pdf_text,
    invoice_keys,
    invoice_status,
    sha256_bytes,
    to_invoice_context,
    validate_invoice,
)

st.set_page_config(page_title="Invoice Finance Assistant", page_icon="🧾", layout="wide")
init_db()
st.markdown(
    """
    <style>
    .block-container {padding-top: 1.6rem; max-width: 1250px;}
    [data-testid="stMetric"] {background: #f5f7fb; border: 1px solid #e7ebf2; padding: 14px; border-radius: 12px;}
    </style>
    """,
    unsafe_allow_html=True,
)


def require_login() -> bool:
    configured = os.getenv("APP_PASSWORD", "")
    if not configured:
        st.error("APP_PASSWORD is not configured. Add it to .env locally or to your Render environment variables.")
        st.stop()
    if st.session_state.get("authenticated"):
        return True
    st.title("🧾 Invoice Finance Assistant")
    st.caption("Sign in to this workshop demo.")
    with st.form("login_form"):
        password = st.text_input("App password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        if hmac.compare_digest(password.encode("utf-8"), configured.encode("utf-8")):
            st.session_state.authenticated = True
            st.rerun()
        st.error("Incorrect password.")
    st.info("This is a single shared-password demo, not a multi-user identity system.")
    return False


if not require_login():
    st.stop()


def get_all_invoices() -> list[Invoice]:
    with SessionLocal() as session:
        return list(session.scalars(select(Invoice).order_by(Invoice.created_at.desc(), Invoice.id.desc())))


def parse_money(raw: str) -> Decimal | None:
    if not raw.strip():
        return None
    try:
        value = Decimal(raw.strip().replace(",", "").replace("$", "").replace("€", "").replace("£", ""))
        if not value.is_finite():
            raise InvalidOperation
        return value.quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise ValueError("Enter a valid finite number, for example 125.50.") from exc


def parse_date(raw: str) -> date | None:
    if not raw.strip():
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValueError("Enter a date as YYYY-MM-DD or leave it blank.") from exc


def duplicate_for(vendor: str, number: str, digest: str) -> Invoice | None:
    vendor_key, invoice_key = invoice_keys(vendor, number)
    with SessionLocal() as session:
        if vendor_key and invoice_key:
            record = session.scalar(
                select(Invoice).where(Invoice.vendor_key == vendor_key, Invoice.invoice_key == invoice_key)
            )
            if record:
                return record
        return session.scalar(select(Invoice).where(Invoice.file_sha256 == digest))


def save_invoice(values: dict[str, Any], digest: str) -> None:
    vendor_key, invoice_key = invoice_keys(values.get("vendor_name"), values.get("invoice_number"))
    with SessionLocal() as session:
        record = Invoice(
            vendor_name=(values.get("vendor_name") or "").strip() or None,
            vendor_key=vendor_key,
            invoice_number=(values.get("invoice_number") or "").strip() or None,
            invoice_key=invoice_key,
            invoice_date=values.get("invoice_date"),
            due_date=values.get("due_date"),
            currency=(values.get("currency") or "USD").strip().upper()[:12] or "USD",
            subtotal=values.get("subtotal"),
            tax=values.get("tax"),
            total=values.get("total"),
            description=(values.get("description") or "").strip() or None,
            line_items=values.get("line_items") or [],
            validation_issues=values.get("validation_issues") or [],
            file_sha256=digest,
        )
        session.add(record)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise ValueError("This invoice appears to be a duplicate (same vendor + invoice number or same PDF).")


def money_text(value: Any, currency: str) -> str:
    return f"{currency} {Decimal(str(value)):,.2f}" if value is not None else "—"


def render_upload() -> None:
    st.title("Upload an invoice")
    st.caption("Extract a text-based PDF, review the result, correct it, then save the structured record.")
    st.warning(
        "Workshop demo only: use synthetic invoices. The PDF's extracted text is sent to the Gemini API when you run extraction. "
        "The original PDF and raw text are not stored by this app; extracted fields are stored in the database."
    )
    upload = st.file_uploader("Choose a PDF invoice", type=["pdf"])
    if upload is None:
        return
    data = upload.getvalue()
    digest = sha256_bytes(data)
    if st.session_state.get("pending_hash") not in (None, digest):
        st.session_state.pop("pending_invoice", None)
        st.session_state.pop("pending_hash", None)
    st.caption(f"File: {upload.name} · {len(data) / 1024:.0f} KB")
    consent = st.checkbox("I confirm this is synthetic/demo data and consent to sending its text to Gemini.")
    if st.button("Extract with Gemini", type="primary", disabled=not consent):
        existing = duplicate_for("", "", digest)
        if existing:
            st.error(f"This exact PDF was already saved as invoice #{existing.id}.")
            return
        with st.spinner("Reading the PDF and asking Gemini to extract fields…"):
            try:
                text = extract_pdf_text(data)
                extracted = extract_invoice_with_gemini(
                    text, os.getenv("GEMINI_API_KEY", ""), os.getenv("GEMINI_MODEL")
                )
                st.session_state.pending_invoice = extracted
                st.session_state.pending_hash = digest
            except InvoiceInputError as exc:
                st.error(str(exc))
                return
        st.success("Extraction complete. Review every field before saving.")

    pending = st.session_state.get("pending_invoice")
    pending_hash = st.session_state.get("pending_hash")
    if not pending or not pending_hash:
        return
    st.subheader("Review extracted fields")
    with st.form("review_invoice"):
        c1, c2 = st.columns(2)
        vendor = c1.text_input("Vendor name", value=str(pending.get("vendor_name") or ""))
        number = c2.text_input("Invoice number", value=str(pending.get("invoice_number") or ""))
        invoice_date = c1.text_input("Invoice date (YYYY-MM-DD)", value=str(pending.get("invoice_date") or ""))
        due_date = c2.text_input("Due date (YYYY-MM-DD)", value=str(pending.get("due_date") or ""))
        currency = c1.text_input("Currency", value=str(pending.get("currency") or "USD"), max_chars=12)
        subtotal = c2.text_input("Subtotal", value=str(pending.get("subtotal") if pending.get("subtotal") is not None else ""))
        tax = c1.text_input("Tax", value=str(pending.get("tax") if pending.get("tax") is not None else ""))
        total = c2.text_input("Total", value=str(pending.get("total") if pending.get("total") is not None else ""))
        description = st.text_area("Description", value=str(pending.get("description") or ""), height=90)
        line_items_json = st.text_area(
            "Line items (JSON)",
            value=json.dumps(pending.get("line_items") or [], ensure_ascii=False, indent=2),
            height=160,
            help="Edit as a JSON array, or leave as [] if there are no line items.",
        )
        save = st.form_submit_button("Validate and save invoice", type="primary")
    if not save:
        return
    try:
        items = json.loads(line_items_json or "[]")
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise ValueError("Line items must be a JSON array of objects.")
        values = {
            "vendor_name": vendor, "invoice_number": number,
            "invoice_date": parse_date(invoice_date), "due_date": parse_date(due_date),
            "currency": currency, "subtotal": parse_money(subtotal), "tax": parse_money(tax),
            "total": parse_money(total), "description": description, "line_items": items[:100],
        }
        issues = validate_invoice(values)
        values["validation_issues"] = issues
        save_invoice(values, pending_hash)
        st.session_state.pop("pending_invoice", None)
        st.session_state.pop("pending_hash", None)
        st.success(f"Invoice saved. Status: {invoice_status(issues)}")
        for issue in issues:
            st.write(f"- {issue}")
        st.rerun()
    except (ValueError, json.JSONDecodeError) as exc:
        st.error(str(exc))


def render_invoices(invoices: list[Invoice]) -> None:
    st.title("Invoices")
    if not invoices:
        st.info("No invoices yet. Start from **Upload invoice**.")
        return
    query = st.text_input("Search vendor or invoice number")
    filtered = [
        item for item in invoices
        if not query or query.casefold() in (item.vendor_name or "").casefold()
        or query.casefold() in (item.invoice_number or "").casefold()
    ]
    rows = [
        {
            "ID": item.id,
            "Vendor": item.vendor_name or "—",
            "Invoice #": item.invoice_number or "—",
            "Invoice date": item.invoice_date.isoformat() if item.invoice_date else "—",
            "Due date": item.due_date.isoformat() if item.due_date else "—",
            "Currency": item.currency,
            "Total": float(item.total) if item.total is not None else None,
            "Status": invoice_status(item.validation_issues or []),
        }
        for item in filtered
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    if not filtered:
        return
    labels = {
        f"#{item.id} · {item.vendor_name or 'Unknown vendor'} · {item.invoice_number or 'No number'}": item
        for item in filtered
    }
    item = labels[st.selectbox("Inspect an invoice", list(labels))]
    a, b, c = st.columns(3)
    a.metric("Invoice total", money_text(item.total, item.currency))
    b.metric("Invoice date", item.invoice_date.isoformat() if item.invoice_date else "—")
    c.metric("Due date", item.due_date.isoformat() if item.due_date else "—")
    st.write(f"**Description:** {item.description or '—'}")
    st.write(f"**Validation:** {invoice_status(item.validation_issues or [])}")
    for issue in item.validation_issues or []:
        st.write(f"- {issue}")
    st.write("**Line items**")
    st.json(item.line_items or [])
    with st.expander("Delete this demo record"):
        confirm = st.checkbox(f"Confirm deletion of invoice #{item.id}", key=f"delete-confirm-{item.id}")
        if st.button("Delete invoice", disabled=not confirm, key=f"delete-{item.id}"):
            with SessionLocal() as session:
                record = session.get(Invoice, item.id)
                if record:
                    session.delete(record)
                    session.commit()
            st.success("Invoice deleted.")
            st.rerun()


def render_dashboard(invoices: list[Invoice]) -> None:
    st.title("Finance dashboard")
    if not invoices:
        st.info("Add a few demo invoices to see analytics.")
        return
    currencies: dict[str, Decimal] = {}
    for item in invoices:
        if item.total is not None:
            currencies[item.currency] = currencies.get(item.currency, Decimal("0")) + Decimal(item.total)
    st.metric("Invoices stored", len(invoices))
    st.subheader("Recorded total by currency")
    cols = st.columns(max(1, min(4, len(currencies))))
    for idx, (currency, total) in enumerate(sorted(currencies.items())):
        cols[idx % len(cols)].metric(currency, f"{total:,.2f}")
    rows = []
    for item in invoices:
        if item.total is not None and item.invoice_date:
            rows.append({"Month": item.invoice_date.strftime("%Y-%m"), "Currency": item.currency, "Total": float(item.total)})
    if rows:
        st.subheader("Invoice totals by month and currency")
        frame = pd.DataFrame(rows).groupby(["Month", "Currency"], as_index=False)["Total"].sum()
        chart = frame.pivot(index="Month", columns="Currency", values="Total").fillna(0).sort_index()
        st.bar_chart(chart)
        st.dataframe(frame.sort_values(["Month", "Currency"], ascending=[False, True]), hide_index=True, width="stretch")
    vendor_rows = [
        {"Vendor": item.vendor_name, "Currency": item.currency, "Total": float(item.total)}
        for item in invoices if item.vendor_name and item.total is not None
    ]
    if vendor_rows:
        st.subheader("Totals by vendor (currencies remain separate)")
        vendor_frame = pd.DataFrame(vendor_rows).groupby(["Vendor", "Currency"], as_index=False)["Total"].sum()
        st.dataframe(vendor_frame.sort_values("Total", ascending=False), hide_index=True, width="stretch")


def render_assistant(invoices: list[Invoice]) -> None:
    st.title("Ask about invoices")
    st.warning("Only synthetic/demo data. Questions and selected invoice fields are sent to Gemini; do not submit confidential financial data.")
    if not invoices:
        st.info("Save an invoice first to start asking questions.")
        return
    options = ["All invoices (latest 50)"] + [
        f"#{item.id} ? {item.vendor_name or 'Unknown vendor'} ? {item.invoice_number or 'No number'}" for item in invoices
    ]
    choice = st.selectbox("Scope", options)
    if choice == options[0]:
        selected = invoices[:50]
        if len(invoices) > 50:
            st.caption("To keep the prompt manageable, only the 50 most recently added invoices are included.")
    else:
        label = choice.split(" ? ", 1)[0]
        selected = [item for item in invoices if f"#{item.id}" == label]
    key = f"assistant:{choice}"
    chats = st.session_state.setdefault("chats", {})
    chats.setdefault(key, [])
    steps_by_scope = st.session_state.setdefault("interaction_steps", {})
    steps_by_scope.setdefault(key, [])
    if st.button("Clear this conversation", key=f"clear-chat-{choice}"):
        chats[key] = []
        steps_by_scope[key] = []
        st.rerun()
    for message in chats[key]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Ask about totals, vendors, dates, or invoice details")
    if question:
        chats[key].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Checking the selected invoice records?"):
                try:
                    answer, updated_steps = chat_with_invoices(
                        question,
                        [to_invoice_context(item) for item in selected],
                        os.getenv("GEMINI_API_KEY", ""),
                        os.getenv("GEMINI_MODEL"),
                        interaction_history=steps_by_scope[key],
                    )
                    steps_by_scope[key] = updated_steps
                except InvoiceInputError as exc:
                    answer = f"I couldn't complete that request: {exc}"
                st.markdown(answer)
        chats[key].append({"role": "assistant", "content": answer})


def render_settings() -> None:
    st.title("Setup and privacy")
    st.markdown(
        """
        - **Authentication:** one shared `APP_PASSWORD` protects this workshop instance; it is not per-user authentication.
        - **Gemini:** `GEMINI_API_KEY` is read from the environment. `GEMINI_MODEL` can override the default `gemini-3.8-flash`.
        - **Local database:** SQLite at `data/invoices.db`.
        - **Cloud database:** set `DATABASE_URL` to Render Postgres's *Internal Database URL*.
        - **Files:** uploaded PDF bytes and extracted raw text are not saved. Structured invoice values and a file hash are saved.
        - **PDF support:** text-based PDFs only; OCR/scanned PDFs are not included. Limits: 10 MB, 30 pages, 40,000 extracted characters.
        - **Use synthetic data only.** This is a teaching demo, not a production accounting system.
        """
    )
    url = os.getenv("DATABASE_URL", "sqlite:///./data/invoices.db")
    kind = "PostgreSQL" if url.startswith(("postgres://", "postgresql://", "postgresql+")) else "SQLite"
    st.caption(f"Configured database: {kind}")


st.sidebar.title("🧾 Invoice Assistant")
st.sidebar.caption("AI Invoice Processing & Finance Demo")
page = st.sidebar.radio("Navigate", ["Dashboard", "Upload invoice", "Invoices", "Ask assistant", "Setup & privacy"])
invoices = get_all_invoices()
if page == "Dashboard":
    render_dashboard(invoices)
elif page == "Upload invoice":
    render_upload()
elif page == "Invoices":
    render_invoices(invoices)
elif page == "Ask assistant":
    render_assistant(invoices)
else:
    render_settings()

st.sidebar.divider()
if st.sidebar.button("Sign out"):
    st.session_state.authenticated = False
    st.rerun()
st.sidebar.caption("Workshop demo · Do not upload real financial data")
