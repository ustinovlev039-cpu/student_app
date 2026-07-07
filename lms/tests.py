from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from lms.models import Course, Lesson
from lms.permissions import MODERATOR_GROUP_NAME


User = get_user_model()


class LMSPermissionsTests(APITestCase):
    fixtures = ["moderators.json"]

    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com",
            password="StrongPass_42",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="StrongPass_42",
        )
        self.moderator = User.objects.create_user(
            email="moderator@example.com",
            password="StrongPass_42",
        )
        self.moderator.groups.add(Group.objects.get(name=MODERATOR_GROUP_NAME))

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
            video_url="https://example.com/lesson",
            owner=self.owner,
        )
        self.foreign_lesson = Lesson.objects.create(
            course=self.foreign_course,
            name="Чужой урок",
            description="Описание",
            video_url="https://example.com/foreign-lesson",
            owner=self.other_user,
        )

    def test_course_owner_is_filled_from_authenticated_user(self):
        self.client.force_authenticate(self.owner)

        response = self.client.post(
            reverse("course-list"),
            {"name": "Новый курс", "description": "Описание"},
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_course = Course.objects.get(pk=response.data["id"])
        self.assertEqual(created_course.owner, self.owner)

    def test_regular_user_sees_only_own_courses_and_cannot_access_foreign(self):
        self.client.force_authenticate(self.owner)

        list_response = self.client.get(reverse("course-list"))
        retrieve_response = self.client.get(
            reverse("course-detail", args=[self.foreign_course.pk])
        )
        update_response = self.client.patch(
            reverse("course-detail", args=[self.foreign_course.pk]),
            {"name": "Попытка изменения"},
        )
        delete_response = self.client.delete(
            reverse("course-detail", args=[self.foreign_course.pk])
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [course["id"] for course in list_response.data],
            [self.course.pk],
        )
        self.assertEqual(retrieve_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(update_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(delete_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_moderator_can_view_and_update_but_not_create_or_delete_course(self):
        self.client.force_authenticate(self.moderator)

        list_response = self.client.get(reverse("course-list"))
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

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_response.data), 2)
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)

    def test_lesson_owner_is_filled_and_foreign_course_is_rejected(self):
        self.client.force_authenticate(self.owner)

        create_response = self.client.post(
            reverse("lesson_list_create"),
            {
                "course": self.course.pk,
                "name": "Новый урок",
                "description": "Описание",
                "video_url": "https://example.com/new-lesson",
            },
        )
        foreign_course_response = self.client.post(
            reverse("lesson_list_create"),
            {
                "course": self.foreign_course.pk,
                "name": "Новый урок",
                "description": "Описание",
                "video_url": "https://example.com/new-lesson",
            },
        )

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        created_lesson = Lesson.objects.get(pk=create_response.data["id"])
        self.assertEqual(created_lesson.owner, self.owner)
        self.assertEqual(
            foreign_course_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_regular_user_can_access_only_own_lessons(self):
        self.client.force_authenticate(self.owner)

        list_response = self.client.get(reverse("lesson_list_create"))
        retrieve_response = self.client.get(
            reverse("lesson_detail", args=[self.foreign_lesson.pk])
        )
        update_response = self.client.patch(
            reverse("lesson_detail", args=[self.foreign_lesson.pk]),
            {"name": "Попытка изменения"},
        )
        delete_response = self.client.delete(
            reverse("lesson_detail", args=[self.foreign_lesson.pk])
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [lesson["id"] for lesson in list_response.data],
            [self.lesson.pk],
        )
        self.assertEqual(retrieve_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(update_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(delete_response.status_code, status.HTTP_404_NOT_FOUND)

    def test_moderator_can_update_but_not_create_or_delete_lesson(self):
        self.client.force_authenticate(self.moderator)

        update_response = self.client.patch(
            reverse("lesson_detail", args=[self.lesson.pk]),
            {"name": "Исправленный урок"},
        )
        create_response = self.client.post(
            reverse("lesson_list_create"),
            {
                "course": self.course.pk,
                "name": "Запрещённый урок",
                "description": "Описание",
                "video_url": "https://example.com/forbidden",
            },
        )
        delete_response = self.client.delete(
            reverse("lesson_detail", args=[self.lesson.pk])
        )

        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.assertEqual(create_response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(delete_response.status_code, status.HTTP_403_FORBIDDEN)
