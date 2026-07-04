from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from users.models import Payment, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("id", "email", "phone", "city", "is_staff", "is_active")
    list_filter = ("is_staff", "is_active", "is_superuser")
    search_fields = ("email", "phone", "city")
    ordering = ("id",)

    fieldsets = (
        (
            "Основная информация",
            {
                "fields": (
                    "email",
                    "password",
                )
            },
        ),
        (
            "Профиль",
            {
                "fields": (
                    "phone",
                    "city",
                    "avatar",
                )
            },
        ),
        (
            "Права доступа",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Служебная информация",
            {
                "fields": (
                    "last_login",
                )
            },
        ),
    )

    add_fieldsets = (
        (
            "Создание пользователя",
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "phone",
                    "city",
                    "avatar",
                    "password1",
                    "password2",
                    "is_staff",
                    "is_active",
                ),
            },
        ),
    )


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "paid_course", "paid_lesson", "amount", "payment_method", "payment_date")
    list_filter = ("payment_method", "payment_date")
    search_fields = ("user__email", "paid_course__name", "paid_lesson__name")
    ordering = ("-payment_date",)
    readonly_fields = ("payment_date",)