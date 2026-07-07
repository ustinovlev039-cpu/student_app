from django.conf import settings
from django.db import models


class Course(models.Model):
    name = models.CharField(max_length=200, verbose_name="название")
    preview = models.ImageField(
        upload_to="courses/previews/",
        blank=True,
        null=True,
        verbose_name="превью",
    )
    description = models.TextField(verbose_name="описание")
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        verbose_name="цена",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="courses",
        verbose_name="владелец",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="дата обновления",
    )

    class Meta:
        verbose_name = "курс"
        verbose_name_plural = "курсы"
        ordering = ("id",)

    def __str__(self):
        return self.name


class Lesson(models.Model):
    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="lessons",
        verbose_name="курс",
    )
    name = models.CharField(max_length=200, verbose_name="название")
    description = models.TextField(verbose_name="описание")
    preview = models.ImageField(
        upload_to="lessons/previews/",
        blank=True,
        null=True,
        verbose_name="превью",
    )
    video_url = models.URLField(verbose_name="ссылка на видео")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="lessons",
        verbose_name="владелец",
    )

    class Meta:
        verbose_name = "урок"
        verbose_name_plural = "уроки"
        ordering = ("id",)

    def __str__(self):
        return f"{self.course.name} — {self.name}"


class Subscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions", verbose_name="пользователь")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="subscriptions", verbose_name="курс")

    class Meta:
        verbose_name = "подписка"
        verbose_name_plural = "подписки"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "course"),
                name="unique_user_course_subscription",
            ),
        ]

    def __str__(self):
        return f"{self.user} — {self.course}"


class Payment(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает оплаты"
        PAID = "paid", "Оплачен"
        CANCELED = "canceled", "Отменён"
        FAILED = "failed", "Ошибка оплаты"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="stripe_payments", verbose_name="пользователь")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="stripe_payments", verbose_name="курс")
    amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="сумма")
    currency = models.CharField(max_length=10, default="rub", verbose_name="валюта")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, verbose_name="статус")
    payment_url = models.URLField(blank=True, null=True, verbose_name="ссылка на оплату")
    stripe_product_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="Stripe Product ID")
    stripe_price_id = models.CharField(max_length=255, blank=True, null=True, verbose_name="Stripe Price ID")
    stripe_session_id = models.CharField(max_length=255, blank=True, null=True, unique=True, verbose_name="Stripe Checkout Session ID")
    stripe_payment_status = models.CharField(max_length=50, blank=True, null=True, verbose_name="статус платежа Stripe")
    stripe_session_status = models.CharField(max_length=50, blank=True, null=True, verbose_name="статус Checkout Session")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="дата создания")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="дата обновления")

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Stripe-платёж"
        verbose_name_plural = "Stripe-платежи"

    def __str__(self):
        return f"{self.user} — {self.course} — {self.amount} {self.currency}"
