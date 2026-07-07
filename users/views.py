from django.contrib.auth import get_user_model
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.filters import OrderingFilter
from rest_framework.mixins import (
    DestroyModelMixin,
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from lms.serializers import ErrorSerializer
from users.models import Payment
from users.serializers import (
    LegacyPaymentSerializer,
    TokenPairResponseSerializer,
    TokenRefreshResponseSerializer,
    UserRegisterSerializer,
    UserSerializer,
)

User = get_user_model()
JWT_AUTH = [{"BearerAuth": []}]
VALIDATION_ERROR = OpenApiResponse(
    response=OpenApiTypes.OBJECT,
    description="Ошибки валидации по именам полей.",
)
LEGACY_PAYMENT_PARAMETERS = [
    OpenApiParameter(
        "paid_course",
        int,
        description="ID оплаченного курса.",
        required=False,
    ),
    OpenApiParameter(
        "paid_lesson",
        int,
        description="ID оплаченного урока.",
        required=False,
    ),
    OpenApiParameter(
        "payment_method",
        str,
        description="Способ оплаты.",
        enum=(Payment.PaymentMethod.CASH, Payment.PaymentMethod.TRANSFER),
        required=False,
    ),
    OpenApiParameter(
        "ordering",
        str,
        description="Сортировка по дате: payment_date или -payment_date.",
        enum=("payment_date", "-payment_date"),
        required=False,
    ),
]


class UserRegisterAPIView(APIView):
    """Регистрация нового пользователя без JWT."""

    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Зарегистрировать пользователя",
        description="Создаёт пользователя. JWT не требуется.",
        request=UserRegisterSerializer,
        responses={201: UserRegisterSerializer, 400: VALIDATION_ERROR},
        examples=[
            OpenApiExample(
                "Регистрация",
                value={
                    "email": "student@example.com",
                    "password": "StrongPass_42",
                    "password_confirm": "StrongPass_42",
                    "city": "Владивосток",
                },
                request_only=True,
            )
        ],
        auth=[],
    )
    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        return Response(
            UserRegisterSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )


@extend_schema_view(
    list=extend_schema(
        summary="Получить свой профиль",
        responses={200: UserSerializer(many=True), 401: ErrorSerializer},
        auth=JWT_AUTH,
    ),
    retrieve=extend_schema(
        summary="Получить профиль по ID",
        description="Доступен только собственный профиль.",
        responses={
            200: UserSerializer,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    update=extend_schema(
        summary="Полностью изменить свой профиль",
        request=UserSerializer,
        responses={
            200: UserSerializer,
            400: VALIDATION_ERROR,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    partial_update=extend_schema(
        summary="Частично изменить свой профиль",
        request=UserSerializer,
        responses={
            200: UserSerializer,
            400: VALIDATION_ERROR,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    destroy=extend_schema(
        summary="Удалить свой профиль",
        responses={204: None, 401: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    ),
)
class UserViewSet(
    ListModelMixin,
    RetrieveModelMixin,
    UpdateModelMixin,
    DestroyModelMixin,
    GenericViewSet,
):
    """Получение, изменение и удаление собственной учётной записи."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return User.objects.filter(pk=self.request.user.pk)


@extend_schema_view(
    list=extend_schema(
        summary="Список старых платежей",
        description="Возвращает только платежи текущего пользователя.",
        parameters=LEGACY_PAYMENT_PARAMETERS,
        responses={200: LegacyPaymentSerializer(many=True), 401: ErrorSerializer},
        auth=JWT_AUTH,
    ),
    create=extend_schema(
        summary="Создать старый платёж",
        request=LegacyPaymentSerializer,
        responses={
            201: LegacyPaymentSerializer,
            400: VALIDATION_ERROR,
            401: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    retrieve=extend_schema(
        summary="Получить старый платёж",
        responses={
            200: LegacyPaymentSerializer,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    update=extend_schema(
        summary="Полностью изменить старый платёж",
        request=LegacyPaymentSerializer,
        responses={
            200: LegacyPaymentSerializer,
            400: VALIDATION_ERROR,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    partial_update=extend_schema(
        summary="Частично изменить старый платёж",
        request=LegacyPaymentSerializer,
        responses={
            200: LegacyPaymentSerializer,
            400: VALIDATION_ERROR,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    destroy=extend_schema(
        summary="Удалить старый платёж",
        responses={204: None, 401: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    ),
)
class LegacyPaymentViewSet(ModelViewSet):
    """CRUD платежей с фильтрацией и сортировкой."""

    queryset = Payment.objects.select_related(
        "user",
        "paid_course",
        "paid_lesson",
    )

    serializer_class = LegacyPaymentSerializer

    filter_backends = (DjangoFilterBackend, OrderingFilter)

    filterset_fields = ("paid_course", "paid_lesson", "payment_method")

    ordering_fields = ("payment_date",)
    ordering = ("-payment_date",)

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class UserTokenObtainPairView(TokenObtainPairView):
    @extend_schema(
        summary="Получить JWT-токены",
        request=TokenObtainPairSerializer,
        responses={200: TokenPairResponseSerializer, 401: ErrorSerializer},
        auth=[],
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class UserTokenRefreshView(TokenRefreshView):
    @extend_schema(
        summary="Обновить JWT access-токен",
        request=TokenRefreshSerializer,
        responses={
            200: TokenRefreshResponseSerializer,
            401: ErrorSerializer,
        },
        auth=[],
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)
