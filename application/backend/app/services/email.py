"""Customer emails, sent through an outbox.

1. queue_*() adds a row to email_outbox in the same transaction as the order change,
   so an email is queued if and only if the order is saved.
2. send_due() claims due rows (FOR UPDATE SKIP LOCKED, so several workers never send
   the same email) and sends them with Amazon SES (EMAIL_BACKEND=ses) or writes them to
   the log (EMAIL_BACKEND=log, for local development).
3. A failed send is retried with growing delays (1, 2, 4, 8 minutes) and marked failed
   after EMAIL_MAX_ATTEMPTS tries.

send_due() runs right after checkout (as a background task) and every
EMAIL_WORKER_INTERVAL_SECONDS in each API worker.
"""

import html
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.aws import client
from app.config import get_settings
from app.constants import NOT_DELIVERED_REASONS
from app.db import new_session
from app.models import EmailOutbox, Order
from app.services.slots import window_label

log = logging.getLogger("foodfast.email")


def _money(value) -> str:
    return f"${value:,.2f}"


def _track_url(order: Order) -> str:
    query = urlencode({"order": order.order_number, "email": order.customer_email})
    return f"{get_settings().app_base_url.rstrip('/')}/track?{query}"


def _when(order: Order) -> str:
    return f"{order.delivery_date:%A, %B} {order.delivery_date.day}, {window_label(order.window_start, order.window_end)}"


def _invoice_rows(order: Order) -> list[tuple[str, str]]:
    rows = [("Subtotal", _money(order.subtotal))]
    if order.discount_amount:
        rows.append((f"Discount ({order.discount_code})", "-" + _money(order.discount_amount)))
    rows.append((f"Tax ({order.tax_rate * 100:.0f}%)", _money(order.tax_amount)))
    rows.append(("Delivery fee", _money(order.delivery_fee)))
    rows.append(("Total", _money(order.total)))
    return rows


def order_confirmation(order: Order) -> tuple[str, str, str]:
    """(subject, text body, HTML body) for a new order."""
    subject = f"Food Fast order {order.order_number} confirmed"
    lines_text = "\n".join(
        f"  {line.quantity} x {line.product_name} ({line.unit}) @ {_money(line.unit_price)} = {_money(line.line_total)}"
        for line in order.lines
    )
    totals_text = "\n".join(f"  {label}: {amount}" for label, amount in _invoice_rows(order))
    text = (
        f"Hi {order.customer_name},\n\n"
        f"Thanks for your order! Here are the details.\n\n"
        f"Order number: {order.order_number}\n"
        f"Delivery: {_when(order)}\n"
        f"Address: {order.address}\n"
        + (f"Notes: {order.notes}\n" if order.notes else "")
        + f"\nItems:\n{lines_text}\n\nInvoice:\n{totals_text}\n\n"
        f"Track your order: {_track_url(order)}\n\n"
        "Food Fast Distribution\n"
    )

    e = html.escape
    line_rows = "".join(
        f"<tr><td>{line.quantity} &times; {e(line.product_name)} <small>({e(line.unit)})</small></td>"
        f"<td align='right'>{_money(line.unit_price)}</td><td align='right'>{_money(line.line_total)}</td></tr>"
        for line in order.lines
    )
    total_rows = "".join(
        f"<tr><td colspan='2'{' style=\"font-weight:bold\"' if label == 'Total' else ''}>{e(label)}</td>"
        f"<td align='right'{' style=\"font-weight:bold\"' if label == 'Total' else ''}>{amount}</td></tr>"
        for label, amount in _invoice_rows(order)
    )
    notes = f"<p><strong>Notes:</strong> {e(order.notes)}</p>" if order.notes else ""
    body_html = f"""<!DOCTYPE html>
<html><body style="font-family:Arial,Helvetica,sans-serif;color:#1d2b22;max-width:600px">
<h2 style="color:#1f5c38">Thanks for your order, {e(order.customer_name)}!</h2>
<p>Order number: <strong>{e(order.order_number)}</strong></p>
<p><strong>Delivery:</strong> {e(_when(order))}<br><strong>Address:</strong> {e(order.address)}</p>
{notes}
<table width="100%" cellpadding="6" style="border-collapse:collapse;border-top:1px solid #ddd">
<tr><th align="left">Item</th><th align="right">Price</th><th align="right">Amount</th></tr>
{line_rows}
{total_rows}
</table>
<p><a href="{e(_track_url(order))}" style="color:#1f5c38">Track your order</a></p>
<p style="color:#666;font-size:12px">Food Fast Distribution</p>
</body></html>"""
    return subject, text, body_html


def not_delivered_notice(order: Order) -> tuple[str, str, str]:
    reason = NOT_DELIVERED_REASONS.get(order.not_delivered_reason or "", "Delivery could not be completed")
    subject = f"We couldn't deliver Food Fast order {order.order_number}"
    text = (
        f"Hi {order.customer_name},\n\n"
        f"Our driver wasn't able to deliver order {order.order_number} today.\n"
        f"Reason: {reason}\n\n"
        "Our dispatch team will contact you to arrange a new delivery time.\n\n"
        f"Order status: {_track_url(order)}\n\nFood Fast Distribution\n"
    )
    e = html.escape
    body_html = (
        f"<!DOCTYPE html><html><body style='font-family:Arial,Helvetica,sans-serif'>"
        f"<p>Hi {e(order.customer_name)},</p>"
        f"<p>Our driver wasn't able to deliver order <strong>{e(order.order_number)}</strong> today.</p>"
        f"<p><strong>Reason:</strong> {e(reason)}</p>"
        f"<p>Our dispatch team will contact you to arrange a new delivery time.</p>"
        f"<p><a href='{e(_track_url(order))}'>Check your order status</a></p>"
        f"<p style='color:#666;font-size:12px'>Food Fast Distribution</p></body></html>"
    )
    return subject, text, body_html


def queue(db: Session, kind: str, order: Order, content: tuple[str, str, str]) -> EmailOutbox:
    subject, text, body_html = content
    message = EmailOutbox(
        kind=kind, order_id=order.id, to_address=order.customer_email,
        subject=subject, body_text=text, body_html=body_html,
    )
    db.add(message)
    return message


def _send(message: EmailOutbox) -> str | None:
    s = get_settings()
    if s.email_backend == "log":
        log.info("EMAIL to=%s subject=%r\n%s", message.to_address, message.subject, message.body_text)
        return None
    response = client("sesv2").send_email(
        FromEmailAddress=s.email_sender,
        Destination={"ToAddresses": [message.to_address]},
        Content={
            "Simple": {
                "Subject": {"Data": message.subject, "Charset": "UTF-8"},
                "Body": {
                    "Text": {"Data": message.body_text, "Charset": "UTF-8"},
                    "Html": {"Data": message.body_html, "Charset": "UTF-8"},
                },
            }
        },
    )
    return response.get("MessageId")


def send_due(limit: int = 20) -> int:
    """Send queued emails that are due. Returns how many were sent."""
    s = get_settings()
    sent = 0
    with new_session() as db:
        now = datetime.now(UTC)
        due = db.scalars(
            select(EmailOutbox)
            .where(EmailOutbox.status == "pending", EmailOutbox.next_attempt_at <= now)
            .order_by(EmailOutbox.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        ).all()
        for message in due:
            message.attempts += 1
            try:
                message.provider_message_id = _send(message)
            except Exception as exc:  # noqa: BLE001 - any failure is retried later
                message.last_error = f"{type(exc).__name__}: {exc}"[:2000]
                if message.attempts >= s.email_max_attempts:
                    message.status = "failed"
                    log.error("Giving up on email %s to %s: %s", message.id, message.to_address, message.last_error)
                else:
                    message.next_attempt_at = now + timedelta(minutes=2 ** (message.attempts - 1))
                    log.warning("Email %s failed (attempt %s), will retry: %s", message.id, message.attempts, message.last_error)
            else:
                message.status, message.sent_at, message.last_error = "sent", now, None
                sent += 1
        db.commit()
    return sent
