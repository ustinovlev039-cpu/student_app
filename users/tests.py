from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


User = get_user_model()


class UserAPITests(APITestCase):
    password = "StrongPass_42"

    def setUp(self):
        self.user = User.objects.create_user(
            email="owner@example.com",
            password=self.password,
            city="Москва",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password=self.password,
        )

    def test_registration_creates_user_with_hashed_password(self):
        response = self.client.post(
            reverse("user-register"),
            {
                "email": "new@example.com",
                "password": self.password,
                "password_confirm": self.password,
                "phone": "+79990000000",
                "city": "Казань",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        created_user = User.objects.get(email="new@example.com")
        self.assertTrue(created_user.check_password(self.password))
        self.assertNotIn("password", response.data)
        self.assertNotIn("password_confirm", response.data)

    def test_registration_rejects_duplicate_email_ignoring_case(self):
        response = self.client.post(
            reverse("user-register"),
            {
                "email": "OWNER@example.com",
                "password": self.password,
                "password_confirm": self.password,
            },
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.count(), 2)

    def test_token_pair_and_refresh_are_available(self):
        token_response = self.client.post(
            reverse("token-obtain-pair"),
            {"email": self.user.email, "password": self.password},
        )

        self.assertEqual(token_response.status_code, status.HTTP_200_OK)
        self.assertIn("access", token_response.data)
        self.assertIn("refresh", token_response.data)
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.last_login)

        refresh_response = self.client.post(
            reverse("token-refresh"),
            {"refresh": token_response.data["refresh"]},
        )
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_response.data)

    def test_user_can_list_retrieve_and_update_only_self(self):
        self.client.force_authenticate(self.user)

        list_response = self.client.get(reverse("user-list"))
        own_response = self.client.get(
            reverse("user-detail", args=[self.user.pk])
        )
        foreign_response = self.client.get(
            reverse("user-detail", args=[self.other_user.pk])
        )
        update_response = self.client.patch(
            reverse("user-detail", args=[self.user.pk]),
            {"city": "Владивосток"},
        )

        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_response.data), 1)
        self.assertEqual(own_response.status_code, status.HTTP_200_OK)
        self.assertEqual(foreign_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(update_response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.city, "Владивосток")

    def test_user_can_delete_self_but_not_another_user(self):
        self.client.force_authenticate(self.user)

        foreign_response = self.client.delete(
            reverse("user-detail", args=[self.other_user.pk])
        )
        own_response = self.client.delete(
            reverse("user-detail", args=[self.user.pk])
        )

        self.assertEqual(foreign_response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(own_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())
