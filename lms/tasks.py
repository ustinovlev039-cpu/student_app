from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core import mail
from django.core.mail import EmailMessage
from django.utils import timezone

from lms.models import Course, Subscription


NOTIFICATION_COOLDOWN = timedelta(hours=4)


def should_notify_course(course_id, updated_at):
    """Разрешить рассылку, если курс не обновлялся четыре часа."""
    if timezone.now() - updated_at < NOTIFICATION_COOLDOWN:
        return False

    has_recipients = (
        Subscription.objects.filter(
            course_id=course_id,
            user__is_active=True,
        )
        .exclude(user__email="")
        .exists()
    )
    return has_recipients


@shared_task
def send_course_update_email(course_id):
    try:
        course = Course.objects.get(pk=course_id)
    except Course.DoesNotExist:
        return 0

    recipients = list(
        course.subscriptions.filter(user__is_active=True)
        .exclude(user__email="")
        .values_list("user__email", flat=True)
        .distinct()
    )
    if not recipients:
        return 0

    messages = [
        EmailMessage(
            subject=f"Обновление курса «{course.name}»",
            body=(
                f"Материалы курса «{course.name}» были обновлены. "
                "Зайдите на платформу, чтобы посмотреть изменения."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[email],
        )
        for email in recipients
    ]

    with mail.get_connection() as connection:
        return connection.send_messages(messages)
