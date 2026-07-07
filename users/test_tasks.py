from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from users.tasks import deactivate_inactive_users


User = get_user_model()


class DeactivateInactiveUsersTaskTests(TestCase):
    def test_task_deactivates_only_inactive_regular_users(self):
        old_login = timezone.now() - timedelta(days=31)
        recent_login = timezone.now() - timedelta(days=29)
        old_user = User.objects.create_user(
            email="old@example.com",
            last_login=old_login,
        )
        recent_user = User.objects.create_user(
            email="recent@example.com",
            last_login=recent_login,
        )
        never_logged_in = User.objects.create_user(email="never@example.com")
        staff_user = User.objects.create_user(
            email="staff@example.com",
            last_login=old_login,
            is_staff=True,
        )

        deactivated_count = deactivate_inactive_users()

        self.assertEqual(deactivated_count, 1)
        old_user.refresh_from_db()
        recent_user.refresh_from_db()
        never_logged_in.refresh_from_db()
        staff_user.refresh_from_db()
        self.assertFalse(old_user.is_active)
        self.assertTrue(recent_user.is_active)
        self.assertTrue(never_logged_in.is_active)
        self.assertTrue(staff_user.is_active)

    def test_celery_and_django_use_the_same_timezone(self):
        self.assertEqual(settings.CELERY_TIMEZONE, settings.TIME_ZONE)

    def test_deactivation_task_is_in_beat_schedule(self):
        task_settings = settings.CELERY_BEAT_SCHEDULE[
            "deactivate-inactive-users-daily"
        ]

        self.assertEqual(
            task_settings["task"],
            "users.tasks.deactivate_inactive_users",
        )
