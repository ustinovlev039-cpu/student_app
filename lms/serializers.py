from rest_framework import serializers

from lms.models import Course, Lesson, Subscription
from lms.permissions import is_moderator
from lms.validators import validate_youtube_url


class SubscriptionRequestSerializer(serializers.Serializer):
    course_id = serializers.IntegerField(min_value=1)


class LessonSerializer(serializers.ModelSerializer):
    video_url = serializers.URLField(validators=[validate_youtube_url])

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
    is_subscribed = serializers.SerializerMethodField()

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
            "is_subscribed",
        )
        read_only_fields = (
            "id",
            "owner",
            "lessons_count",
            "lessons",
            "is_subscribed",
        )

    def get_lessons_count(self, course):
        return course.lessons.count()

    def get_is_subscribed(self, course):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False

        annotated_value = getattr(course, "is_subscribed", None)
        if annotated_value is not None:
            return annotated_value

        return Subscription.objects.filter(
            user=request.user,
            course=course,
        ).exists()
