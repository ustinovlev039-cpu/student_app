from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from rest_framework import serializers

from users.models import Payment

User = get_user_model()


class TokenPairResponseSerializer(serializers.Serializer):
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)


class TokenRefreshResponseSerializer(serializers.Serializer):
    access = serializers.CharField(read_only=True)


class UserRegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "password",
            "password_confirm",
            "phone",
            "city",
            "avatar",
        )
        read_only_fields = ("id",)

    def validate_email(self, value):
        email = User.objects.normalize_email(value).lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "Пользователь с таким email уже существует."
            )
        return email

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError(
                {
                    "password_confirm": (
                        "Пароли не совпадают."
                    )
                }
            )

        candidate = User(
            email=attrs.get("email"),
            phone=attrs.get("phone", ""),
            city=attrs.get("city", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError(
                {"password": list(error.messages)}
            ) from error

        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")

        try:
            return User.objects.create_user(password=password, **validated_data)
        except IntegrityError as error:
            raise serializers.ValidationError(
                {"email": "Пользователь с таким email уже существует."}
            ) from error


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "phone", "city", "avatar")
        read_only_fields = ("id",)

    def validate_email(self, value):
        email = User.objects.normalize_email(value).lower()
        users = User.objects.filter(email__iexact=email)
        if self.instance:
            users = users.exclude(pk=self.instance.pk)
        if users.exists():
            raise serializers.ValidationError(
                "Пользователь с таким email уже существует."
            )
        return email


class LegacyPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = (
            "id",
            "user",
            "payment_date",
            "paid_course",
            "paid_lesson",
            "amount",
            "payment_method",
        )
        read_only_fields = ("id", "user", "payment_date")

    def validate(self, attrs):
        current_course = getattr(self.instance, "paid_course", None)
        current_lesson = getattr(self.instance, "paid_lesson", None)

        paid_course = attrs.get("paid_course", current_course)
        paid_lesson = attrs.get("paid_lesson", current_lesson)

        if (
            paid_course is None
            and paid_lesson is None
        ) or (
            paid_course is not None
            and paid_lesson is not None
        ):
            raise serializers.ValidationError(
                "Нужно указать либо оплаченный курс, "
                "либо оплаченный урок."
            )

        return attrs
