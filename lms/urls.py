from django.urls import include, path
from rest_framework.routers import DefaultRouter

from lms.views import (
    CourseViewSet,
    LessonListCreateAPIView,
    LessonRetrieveUpdateDestroyAPIView,
    PaymentCancelAPIView,
    PaymentSuccessAPIView,
    PaymentViewSet,
    SubscriptionAPIView,
)

router = DefaultRouter()
router.register("courses", CourseViewSet, basename="course")
router.register("payments", PaymentViewSet, basename="payment")


urlpatterns = [
    path("lessons/", LessonListCreateAPIView.as_view(), name="lesson_list_create"),
    path("lessons/<int:pk>/", LessonRetrieveUpdateDestroyAPIView.as_view(), name="lesson_detail"),
    path("subscriptions/", SubscriptionAPIView.as_view(), name="subscription"),
    path("payments/success/", PaymentSuccessAPIView.as_view(), name="payment-success"),
    path("payments/cancel/", PaymentCancelAPIView.as_view(), name="payment-cancel"),
    path("", include(router.urls)),
]
