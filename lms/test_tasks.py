from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from lms.models import Course, Lesson, Subscription
from lms.tasks import send_course_update_email


User = get_user_model()


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"
)
class CourseUpdateNotificationTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.subscriber = User.objects.create_user(
            email="subscriber@example.com"
        )
        self.inactive_subscriber = User.objects.create_user(
            email="inactive@example.com",
            is_active=False,
        )
        self.course = Course.objects.create(
            name="Курс",
            description="Описание",
            owner=self.owner,
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            name="Урок",
            description="Описание",
            video_url="https://youtube.com/watch?v=test",
            owner=self.owner,
        )
        Subscription.objects.create(
            user=self.subscriber,
            course=self.course,
        )
        Subscription.objects.create(
            user=self.inactive_subscriber,
            course=self.course,
        )

    def test_task_sends_separate_email_only_to_active_subscribers(self):
        sent_count = send_course_update_email(self.course.pk)

        self.assertEqual(sent_count, 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.subscriber.email])
        self.assertIn(self.course.name, mail.outbox[0].subject)

    def test_course_update_after_four_hours_enqueues_notification(self):
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now() - timedelta(hours=4, seconds=1)
        )
        self.client.force_authenticate(self.owner)

        with patch(
            "lms.views.send_course_update_email.delay_on_commit"
        ) as enqueue:
            response = self.client.patch(
                reverse("course-detail", args=[self.course.pk]),
                {"name": "Обновлённый курс"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_called_once_with(self.course.pk)

    def test_course_update_within_four_hours_is_suppressed(self):
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now()
        )
        self.client.force_authenticate(self.owner)

        with patch(
            "lms.views.send_course_update_email.delay_on_commit"
        ) as enqueue:
            response = self.client.patch(
                reverse("course-detail", args=[self.course.pk]),
                {"description": "Новое описание"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_not_called()

    def test_course_update_at_four_hours_enqueues_notification(self):
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now() - timedelta(hours=4)
        )
        self.client.force_authenticate(self.owner)

        with patch(
            "lms.views.send_course_update_email.delay_on_commit"
        ) as enqueue:
            response = self.client.patch(
                reverse("course-detail", args=[self.course.pk]),
                {"description": "Описание после паузы"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_called_once_with(self.course.pk)

    def test_lesson_update_enqueues_course_notification(self):
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now() - timedelta(hours=4, seconds=1)
        )
        self.client.force_authenticate(self.owner)

        with patch(
            "lms.views.send_course_update_email.delay_on_commit"
        ) as enqueue:
            response = self.client.patch(
                reverse("lesson_detail", args=[self.lesson.pk]),
                {"name": "Обновлённый урок"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_called_once_with(self.course.pk)

    def test_update_without_subscribers_does_not_enqueue_notification(self):
        Subscription.objects.filter(course=self.course).delete()
        Course.objects.filter(pk=self.course.pk).update(
            updated_at=timezone.now() - timedelta(hours=4, seconds=1)
        )
        self.client.force_authenticate(self.owner)

        with patch(
            "lms.views.send_course_update_email.delay_on_commit"
        ) as enqueue:
            response = self.client.patch(
                reverse("course-detail", args=[self.course.pk]),
                {"description": "Описание без подписчиков"},
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        enqueue.assert_not_called()
