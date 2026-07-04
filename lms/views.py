from rest_framework.generics import (ListCreateAPIView, RetrieveUpdateDestroyAPIView)
from rest_framework.viewsets import ModelViewSet

from lms.models import Course, Lesson
from lms.serializers import CourseSerializer, LessonSerializer


class CourseViewSet(ModelViewSet):
    """Полный CRUD для курсов через ViewSet"""

    queryset = Course.objects.all()
    serializer_class = CourseSerializer


class LessonListCreateAPIView(ListCreateAPIView):
    """Получение списка уроков и создание нового урока"""

    queryset = Lesson.objects.select_related("course").all()
    serializer_class = LessonSerializer

class LessonRetrieveUpdateDestroyAPIView(RetrieveUpdateDestroyAPIView):
    """Получение, изменение и удаление одного урока"""

    queryset = Lesson.objects.select_related("course").all()
    serializer_class = LessonSerializer