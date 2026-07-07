from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from lms.models import Course, Lesson, Subscription
from lms.permissions import MODERATOR_GROUP_NAME
from lms.serializers import CourseSerializer
from lms.validators import validate_youtube_url


User = get_user_model()


class YoutubeValidatorTests(SimpleTestCase):
    def test_empty_value_is_allowed_by_validator(self):
        self.assertIsNone(validate_youtube_url(None))
        self.assertIsNone(validate_youtube_url(""))


class LessonAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.other_user = User.objects.create_user(email="other@example.com")
        self.moderator = User.objects.create_user(email="moderator@example.com")
        moderator_group, _ = Group.objects.get_or_create(
            name=MODERATOR_GROUP_NAME
        )
        self.moderator.groups.add(moderator_group)

        self.course = Course.objects.create(
            name="Курс владельца",
            description="Описание",
            owner=self.owner,
        )
        self.foreign_course = Course.objects.create(
            name="Чужой курс",
            description="Описание",
            owner=self.other_user,
        )
        self.lesson = Lesson.objects.create(
            course=self.course,
            name="Урок владельца",
            description="Описание",
            video_url="https://youtube.com/watch?v=owner",
            owner=self.owner,
        )
        self.foreign_lesson = Lesson.objects.create(
            course=self.foreign_course,
            name="Чужой урок",
            description="Описание",
            video_url="https://youtube.com/watch?v=foreign",
            owner=self.other_user,
        )

    def lesson_data(self, **overrides):
        data = {
            "course": self.course.pk,
            "name": "Новый урок",
            "description": "Описание",
            "video_url": "https://www.youtube.com/watch?v=new",
        }
        data.update(overrides)
        return data

    def test_owner_can_create_lesson_for_own_course(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(),
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_lesson = Lesson.objects.get(pk=response.data["id"])
        self.assertEqual(created_lesson.owner, self.owner)
        self.assertEqual(created_lesson.course, self.course)

    def test_unauthenticated_user_cannot_create_lesson(self):
        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(),
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_owner_cannot_create_lesson_for_foreign_course(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(course=self.foreign_course.pk),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_other_user_cannot_update_foreign_lesson(self):
        self.client.force_authenticate(self.other_user)

        response = self.client.patch(
            reverse("lesson_detail", args=[self.lesson.pk]),
            {"name": "Попытка изменения"},
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_owner_can_update_own_lesson(self):
        self.client.force_authenticate(self.owner)

        response = self.client.patch(
            reverse("lesson_detail", args=[self.lesson.pk]),
            {"name": "Обновлённый урок"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.name, "Обновлённый урок")

    def test_owner_can_retrieve_own_lesson(self):
        self.client.force_authenticate(self.owner)

        response = self.client.get(
            reverse("lesson_detail", args=[self.lesson.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.lesson.pk)

    def test_other_user_cannot_retrieve_foreign_lesson(self):
        self.client.force_authenticate(self.other_user)

        response = self.client.get(
            reverse("lesson_detail", args=[self.lesson.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_owner_can_delete_own_lesson(self):
        self.client.force_authenticate(self.owner)

        response = self.client.delete(
            reverse("lesson_detail", args=[self.lesson.pk])
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Lesson.objects.filter(pk=self.lesson.pk).exists())

    def test_moderator_can_view_and_update_any_lesson(self):
        self.client.force_authenticate(self.moderator)

        list_response = self.client.get(reverse("lesson_list_create"))
        update_response = self.client.patch(
            reverse("lesson_detail", args=[self.lesson.pk]),
            {"name": "Исправленный урок"},
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 2)
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)

    def test_moderator_cannot_create_or_delete_lesson(self):
        self.client.force_authenticate(self.moderator)

        create_response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(),
        )
        delete_response = self.client.delete(
            reverse("lesson_detail", args=[self.lesson.pk])
        )

        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_youtube_url_is_accepted(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(video_url="https://m.youtube.com/watch?v=test"),
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_external_url_is_rejected_with_clear_message(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(video_url="https://skillbox.ru/course"),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("video_url", response.data)
        self.assertIn(
            "Разрешены только ссылки на youtube.com.",
            str(response.data["video_url"][0]),
        )

    def test_youtu_be_url_is_rejected(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("lesson_list_create"),
            self.lesson_data(video_url="https://youtu.be/not-allowed"),
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("video_url", response.data)


class CoursePermissionTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@example.com")
        self.other_user = User.objects.create_user(email="other@example.com")
        self.moderator = User.objects.create_user(email="moderator@example.com")
        moderator_group, _ = Group.objects.get_or_create(
            name=MODERATOR_GROUP_NAME
        )
        self.moderator.groups.add(moderator_group)
        self.course = Course.objects.create(
            name="Курс владельца",
            description="Описание",
            owner=self.owner,
        )
        self.foreign_course = Course.objects.create(
            name="Чужой курс",
            description="Описание",
            owner=self.other_user,
        )

    def test_course_owner_is_filled_from_authenticated_user(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("course-list"),
            {"name": "Новый курс", "description": "Описание"},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            Course.objects.get(pk=response.data["id"]).owner,
            self.owner,
        )

    def test_regular_user_sees_only_own_courses(self):
        self.client.force_authenticate(self.owner)

        list_response = self.client.get(reverse("course-list"))
        detail_response = self.client.get(
            reverse("course-detail", args=[self.foreign_course.pk])
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(list_response.data["count"], 1)
        self.assertEqual(
            list_response.data["results"][0]["id"],
            self.course.pk,
        )
        self.assertEqual(detail_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_moderator_can_update_but_not_create_or_delete_course(self):
        self.client.force_authenticate(self.moderator)

        update_response = self.client.patch(
            reverse("course-detail", args=[self.course.pk]),
            {"name": "Исправленное название"},
        )
        create_response = self.client.post(
            reverse("course-list"),
            {"name": "Запрещённый курс", "description": "Описание"},
        )
        delete_response = self.client.delete(
            reverse("course-detail", args=[self.course.pk])
        )

        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)


class SubscriptionAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="user@example.com")
        self.course = Course.objects.create(
            name="Курс",
            description="Описание",
            owner=self.user,
        )
        self.url = reverse("subscription")

    def test_authenticated_user_can_toggle_subscription(self):
        self.client.force_authenticate(self.user)

        create_response = self.client.post(
            self.url,
            {"course_id": self.course.pk},
        )

        self.assertEqual(create_response.status_code, status.HTTP_200_OK)
        self.assertEqual(create_response.data["message"], "Подписка добавлена")
        self.assertTrue(
            Subscription.objects.filter(
                user=self.user,
                course=self.course,
            ).exists()
        )

        delete_response = self.client.post(
            self.url,
            {"course_id": self.course.pk},
        )

        self.assertEqual(delete_response.status_code, status.HTTP_200_OK)
        self.assertEqual(delete_response.data["message"], "Подписка удалена")
        self.assertFalse(Subscription.objects.exists())

    def test_unauthenticated_user_cannot_toggle_subscription(self):
        response = self.client.post(
            self.url,
            {"course_id": self.course.pk},
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_course_id_returns_bad_request(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("course_id", response.data)

    def test_unknown_course_returns_not_found(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(self.url, {"course_id": 999999})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_invalid_course_id_returns_bad_request(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(self.url, {"course_id": "не число"})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("course_id", response.data)

    def test_course_detail_contains_subscription_state(self):
        self.client.force_authenticate(self.user)
        detail_url = reverse("course-detail", args=[self.course.pk])

        unsubscribed_response = self.client.get(detail_url)
        Subscription.objects.create(user=self.user, course=self.course)
        subscribed_response = self.client.get(detail_url)

        self.assertIs(unsubscribed_response.data["is_subscribed"], False)
        self.assertIs(subscribed_response.data["is_subscribed"], True)

    def test_course_serializer_without_request_is_not_subscribed(self):
        serialized_course = CourseSerializer(self.course).data

        self.assertIs(serialized_course["is_subscribed"], False)

    def test_duplicate_subscription_is_prevented_by_database(self):
        Subscription.objects.create(user=self.user, course=self.course)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Subscription.objects.create(user=self.user, course=self.course)


class LMSPaginationTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="user@example.com")
        self.course = Course.objects.create(
            name="Основной курс",
            description="Описание",
            owner=self.user,
        )
        Course.objects.bulk_create(
            [
                Course(
                    name=f"Курс {number}",
                    description="Описание",
                    owner=self.user,
                )
                for number in range(24)
            ]
        )
        Lesson.objects.bulk_create(
            [
                Lesson(
                    course=self.course,
                    name=f"Урок {number}",
                    description="Описание",
                    video_url=f"https://youtube.com/watch?v={number}",
                    owner=self.user,
                )
                for number in range(25)
            ]
        )
        self.client.force_authenticate(self.user)

    def assert_paginated(self, response, expected_count):
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            set(response.data),
            {"count", "next", "previous", "results"},
        )
        self.assertEqual(response.data["count"], expected_count)

    def test_course_list_is_paginated(self):
        response = self.client.get(reverse("course-list"))

        self.assert_paginated(response, 25)
        self.assertEqual(len(response.data["results"]), 5)

    def test_lesson_list_is_paginated(self):
        response = self.client.get(reverse("lesson_list_create"))

        self.assert_paginated(response, 25)
        self.assertEqual(len(response.data["results"]), 5)

    def test_page_size_changes_results_length(self):
        response = self.client.get(
            reverse("lesson_list_create"),
            {"page": 1, "page_size": 10},
        )

        self.assertEqual(len(response.data["results"]), 10)

    def test_page_size_cannot_exceed_maximum(self):
        response = self.client.get(
            reverse("course-list"),
            {"page": 1, "page_size": 100},
        )

        self.assertEqual(len(response.data["results"]), 20)
