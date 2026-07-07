from datetime import timedelta

from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone


@shared_task
def deactivate_inactive_users():
    inactivity_threshold = timezone.now() - timedelta(days=30)
    return (
        get_user_model()
        .objects.filter(
            is_active=True,
            is_staff=False,
            is_superuser=False,
            last_login__lt=inactivity_threshold,
        )
        .update(is_active=False)
    )
