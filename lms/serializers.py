from rest_framework import serializers

from lms.models import Course, Lesson

class LessonSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lesson
        fields = ("id", "course", "name", "description", "preview", "video_url")
class CourseSerializer(serializers.ModelSerializer):
    lessons_count = serializers.SerializerMethodField()
    lessons = LessonSerializer(many=True, read_only=True)
    class Meta:
        model = Course
        fields = ("id", "name", "preview", "description", "lessons_count", "lessons")

    def get_lessons_count(self, course):
        return course.lessons.count()