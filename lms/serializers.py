from rest_framework import serializers

from lms.models import Course, Lesson
from lms.permissions import is_moderator
class LessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = (
            "id",
            "course",
            "name",
            "description",
            "preview",
            "video_url",
            "owner",
        )
        read_only_fields = ("id", "owner")

    def validate_course(self, course):
        request = self.context.get("request")
        if (
            request
            and request.user.is_authenticated
            and not is_moderator(request.user)
            and course.owner_id != request.user.id
        ):
            raise serializers.ValidationError(
                "Урок можно добавить только в собственный курс."
            )
        return course


class CourseSerializer(serializers.ModelSerializer):
    lessons_count = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)

    class Meta:
        model = Course
        fields = (
            "id",
            "name",
            "preview",
            "description",
            "owner",
            "lessons_count",
            "lessons",
        )
        read_only_fields = ("id", "owner", "lessons_count", "lessons")

    def get_lessons_count(self, course):
        return course.lessons.count()
