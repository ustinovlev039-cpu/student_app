from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from rest_framework.generics import (
    ListCreateAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from lms.models import Course, Lesson, Subscription
from lms.paginators import CourseLessonPagination
from lms.permissions import (
    IsNotModerator,
    IsOwner,
    IsOwnerOrModerator,
    is_moderator,
)
from lms.serializers import (
    CourseSerializer,
    LessonSerializer,
    SubscriptionRequestSerializer,
)


class CourseViewSet(ModelViewSet):
    """Полный CRUD для курсов через ViewSet"""

    queryset = Course.objects.select_related("owner").prefetch_related("lessons")
    serializer_class = CourseSerializer
    pagination_class = CourseLessonPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_authenticated:
            queryset = queryset.annotate(
                is_subscribed=Exists(
                    Subscription.objects.filter(
                        user=self.request.user,
                        course_id=OuterRef("pk"),
                    )
                )
            )
        if is_moderator(self.request.user):
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        permission_classes = {
            "create": (IsAuthenticated, IsNotModerator),
            "list": (IsAuthenticated,),
            "retrieve": (IsAuthenticated, IsOwnerOrModerator),
            "update": (IsAuthenticated, IsOwnerOrModerator),
            "partial_update": (IsAuthenticated, IsOwnerOrModerator),
            "destroy": (IsAuthenticated, IsNotModerator, IsOwner),
        }.get(self.action, (IsAuthenticated,))
        return [permission() for permission in permission_classes]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonListCreateAPIView(ListCreateAPIView):
    """Получение списка уроков и создание нового урока"""

    queryset = Lesson.objects.select_related("course", "owner")
    serializer_class = LessonSerializer
    pagination_class = CourseLessonPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_moderator(self.request.user):
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        if self.request.method == "POST":
            permission_classes.append(IsNotModerator)
        return [permission() for permission in permission_classes]

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class LessonRetrieveUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    """Получение, изменение и удаление одного урока"""

    queryset = Lesson.objects.select_related("course", "owner")
    serializer_class = LessonSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if is_moderator(self.request.user):
            return queryset
        return queryset.filter(owner=self.request.user)

    def get_permissions(self):
        permission_classes = [IsAuthenticated]
        if self.request.method == "DELETE":
            permission_classes.extend((IsNotModerator, IsOwner))
        else:
            permission_classes.append(IsOwnerOrModerator)
        return [permission() for permission in permission_classes]


class SubscriptionAPIView(APIView):
    """Включение и отключение подписки текущего пользователя на курс"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        request_serializer = SubscriptionRequestSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        course_id = request_serializer.validated_data["course_id"]

        course = get_object_or_404(Course, pk=course_id)
        subscription, created = Subscription.objects.get_or_create(user=request.user, course=course)

        if created:
            return Response({"message": "Подписка добавлена"})

        subscription.delete()
        return Response({"message": "Подписка удалена"})
