import time
from dataclasses import dataclass

from app.models import NotificationTemplate, NotificationType, ScheduledNotification


@dataclass
class SendResult:
    ok: bool
    message: str


def simulate_deliver(scheduled: ScheduledNotification, template: NotificationTemplate) -> SendResult:
    """
    Simulated delivery with a short delay.
    If the recipient contains ``fail`` (case-insensitive), delivery fails for testing.
    """
    time.sleep(0.05)

    if "fail" in scheduled.recipient.lower():
        return SendResult(ok=False, message="Simulated provider failure (recipient contains 'fail').")

    channel = template.notification_type
    if channel == NotificationType.EMAIL:
        msg = f"[EMAIL] to={scheduled.recipient} subject={template.title!r} body_len={len(template.body)}"
    elif channel == NotificationType.SMS:
        msg = f"[SMS] to={scheduled.recipient} text_len={len(template.body)}"
    else:
        msg = f"[IN_APP] user={scheduled.recipient} title={template.title!r}"

    return SendResult(ok=True, message=msg)
