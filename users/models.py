from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models import Q
from django.utils import timezone


class UserManager(BaseUserManager):
    """Менеджер пользователей с авторизацией по email."""

    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email обязателен для создания пользователя.")

        email = self.normalize_email(email).lower()

        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)

        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Суперпользователь должен иметь is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Суперпользователь должен иметь is_superuser=True.")

        return self.create_user(email=email, password=password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True, verbose_name="электронная почта")
    phone = models.CharField(max_length=30, blank=True, verbose_name="телефон")
    city = models.CharField(max_length=100, blank=True, verbose_name="город")
    avatar = models.ImageField(upload_to="avatars/", blank=True, null=True, verbose_name="аватарка")
    is_staff = models.BooleanField(default=False, verbose_name="статус персонала")
    is_active = models.BooleanField(default=True, verbose_name="активен")

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email


class Payment(models.Model):
    """Оплата отдельного курса либо отдельного урока"""
    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Наличные"
        TRANSFER = "transfer", "Перевод на счет"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="legacy_payments", verbose_name="пользователь")
    payment_date = models.DateTimeField(default=timezone.now, verbose_name="дата оплаты")
    paid_course = models.ForeignKey("lms.Course", on_delete=models.SET_NULL, null=True, blank=True, related_name="legacy_payments", verbose_name="оплаченный курс")
    paid_lesson = models.ForeignKey("lms.Lesson", on_delete=models.SET_NULL, null=True, blank=True, related_name="legacy_payments", verbose_name="оплаченный урок")
    amount = models.PositiveIntegerField(verbose_name="сумма оплаты",)
    payment_method = models.CharField(max_length=10, choices=PaymentMethod.choices, verbose_name="способ оплаты")
    class Meta:
        verbose_name = "Платеж"
        verbose_name_plural = "Платежи"
        ordering = ["-payment_date"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(paid_course__isnull=False, paid_lesson__isnull=True)
                    | Q(paid_course__isnull=True, paid_lesson__isnull=False)
                ),
                name="payment_has_exactly_one_paid_item",
            )
        ]

    def __str__(self):
        paid_item = self.paid_course or self.paid_lesson
        return f"{self.user} — {paid_item} — {self.amount} ₽"
