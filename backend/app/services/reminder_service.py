"""Payment reminder queries, email dispatch, and APScheduler integration."""

import logging
import smtplib
from datetime import date, timedelta
from email.message import EmailMessage

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.app.database import SessionLocal
from backend.app.models import Prestamo, PrestamoCuota, Usuario
from backend.app.schemas import ReminderOut, ReminderSendResponse

logger = logging.getLogger(__name__)


def get_due_tomorrow_reminders(
    db: Session,
    reference_date: date | None = None,
) -> list[ReminderOut]:
    """Return all loan installments due on reference_date + 1 day."""
    ref_date = reference_date or date.today()
    target_date = ref_date + timedelta(days=1)

    stmt = (
        select(PrestamoCuota, Prestamo, Usuario)
        .join(Prestamo, PrestamoCuota.prestamo_id == Prestamo.prestamo_id)
        .join(Usuario, Prestamo.usuario_id == Usuario.usuario_id)
        .where(PrestamoCuota.fecha_pago == target_date)
        .order_by(PrestamoCuota.fecha_pago.asc(), PrestamoCuota.cuota_id.asc())
    )
    rows = db.execute(stmt).all()
    return [
        ReminderOut(
            cuota_id=cuota.cuota_id,
            prestamo_id=prestamo.prestamo_id,
            numero_cuota=cuota.numero_cuota,
            usuario_id=usuario.usuario_id,
            nombre=usuario.nombre,
            email=usuario.email,
            fecha_pago=cuota.fecha_pago,
            monto_cuota=float(cuota.monto_cuota),
            tipo_cuenta=(
                "Ahorros" if prestamo.tipo_cuenta == "Ahorros" else "Aportaciones"
            ),
        )
        for cuota, prestamo, usuario in rows
    ]


def _build_reminder_message(reminder: ReminderOut) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = (
        f"Recordatorio de pago CoopFinance - Cuota #{reminder.numero_cuota}"
    )
    message["From"] = settings.SMTP_USER or "no-reply@coopfinance.do"
    message["To"] = reminder.email
    message.set_content(
        f"Hola {reminder.nombre},\n\n"
        f"Te recordamos que tu cuota #{reminder.numero_cuota} del préstamo "
        f"#{reminder.prestamo_id} ({reminder.tipo_cuenta}) vence el "
        f"{reminder.fecha_pago.isoformat()} por un monto de "
        f"${reminder.monto_cuota:,.2f}.\n\n"
        "Gracias por ser parte de CoopFinance."
    )
    return message


def dispatch_reminder_emails(
    db: Session,
    reference_date: date | None = None,
) -> ReminderSendResponse:
    """Send due-tomorrow reminders via SMTP when configured, or simulate cleanly."""
    ref_date = reference_date or date.today()
    reminders = get_due_tomorrow_reminders(db, reference_date=ref_date)

    if not settings.SMTP_HOST:
        for reminder in reminders:
            logger.info(
                "Simulated reminder email for user=%s cuota=%s due=%s amount=%.2f",
                reminder.usuario_id,
                reminder.cuota_id,
                reminder.fecha_pago.isoformat(),
                reminder.monto_cuota,
            )
        return ReminderSendResponse(
            sent_count=len(reminders),
            skipped_count=0,
            mode="simulated",
            reference_date=ref_date,
            recipients=reminders,
        )

    sent_count = 0
    skipped_count = 0
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
        if settings.SMTP_USE_TLS:
            client.starttls()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            client.login(settings.SMTP_USER, settings.SMTP_PASSWORD)

        for reminder in reminders:
            try:
                client.send_message(_build_reminder_message(reminder))
                sent_count += 1
            except smtplib.SMTPException as exc:
                skipped_count += 1
                logger.warning(
                    "Failed to send reminder email for cuota=%s: %s",
                    reminder.cuota_id,
                    exc,
                )

    return ReminderSendResponse(
        sent_count=sent_count,
        skipped_count=skipped_count,
        mode="smtp",
        reference_date=ref_date,
        recipients=reminders,
    )


def _run_scheduled_reminders() -> None:
    db = SessionLocal()
    try:
        result = dispatch_reminder_emails(db)
        logger.info(
            "Scheduled reminder job completed mode=%s sent=%s skipped=%s",
            result.mode,
            result.sent_count,
            result.skipped_count,
        )
    except Exception:
        logger.exception("Scheduled reminder job failed")
    finally:
        db.close()


def start_scheduler() -> BackgroundScheduler:
    """Start the daily background scheduler for due-tomorrow payment reminders."""
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _run_scheduled_reminders,
        trigger=CronTrigger(hour=8, minute=0),
        id="daily_payment_reminders",
        replace_existing=True,
    )
    scheduler.start()
    return scheduler
