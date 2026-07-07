from django.db.models import Exists, OuterRef
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.generics import (
    ListCreateAPIView,
    RetrieveUpdateDestroyAPIView,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from lms.models import Course, Lesson, Payment, Subscription
from lms.paginators import CourseLessonPagination
from lms.permissions import (
    IsNotModerator,
    IsOwner,
    IsOwnerOrModerator,
    is_moderator,
)
from lms.serializers import (
    CourseSerializer,
    ErrorSerializer,
    LessonSerializer,
    MessageSerializer,
    PaymentCreateSerializer,
    PaymentSerializer,
    PaymentStatusSerializer,
    SubscriptionRequestSerializer,
)
from lms.services.stripe_service import (
    StripeServiceError,
    create_checkout_session,
    create_stripe_price,
    create_stripe_product,
    retrieve_checkout_session,
)
from lms.tasks import (
    send_course_update_email,
    should_notify_course,
)


JWT_AUTH = [{"BearerAuth": []}]
PAGINATION_PARAMETERS = [
    OpenApiParameter(
        "page",
        int,
        description="Номер страницы.",
        required=False,
    ),
    OpenApiParameter(
        "page_size",
        int,
        description="Размер страницы (не более 20).",
        required=False,
    ),
]


def sync_payment_status(payment, stripe_data):
    """Синхронизировать локальный платёж с Checkout Session."""
    payment.stripe_payment_status = stripe_data.get("stripe_payment_status")
    payment.stripe_session_status = stripe_data.get("stripe_session_status")

    if payment.stripe_payment_status in ("paid", "no_payment_required"):
        payment.status = Payment.Status.PAID
    elif payment.stripe_session_status == "expired":
        payment.status = Payment.Status.CANCELED
    elif payment.stripe_payment_status == "unpaid":
        payment.status = Payment.Status.PENDING


@extend_schema_view(
    list=extend_schema(
        summary="Список курсов",
        description=(
            "Обычный пользователь видит только свои курсы; модератор — все. "
            "Требуется JWT."
        ),
        parameters=PAGINATION_PARAMETERS,
        responses={200: CourseSerializer(many=True), 401: ErrorSerializer},
        auth=JWT_AUTH,
    ),
    create=extend_schema(
        summary="Создать курс",
        description=(
            "Создаёт курс от имени текущего пользователя. Модераторам "
            "создание запрещено. Требуется JWT."
        ),
        request=CourseSerializer,
        responses={
            201: CourseSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                "Платный курс",
                value={
                    "name": "Python для начинающих",
                    "description": "Основы Python",
                    "price": "1990.00",
                },
                request_only=True,
            )
        ],
        auth=JWT_AUTH,
    ),
    retrieve=extend_schema(
        summary="Получить курс",
        description=(
            "Доступно владельцу курса и модератору. Для остальных объект "
            "не раскрывается и возвращается 404. Требуется JWT."
        ),
        responses={200: CourseSerializer, 401: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    ),
    update=extend_schema(
        summary="Полностью изменить курс",
        description="Доступно владельцу или модератору. Требуется JWT.",
        request=CourseSerializer,
        responses={
            200: CourseSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    partial_update=extend_schema(
        summary="Частично изменить курс",
        description="Доступно владельцу или модератору. Требуется JWT.",
        request=CourseSerializer,
        responses={
            200: CourseSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    ),
    destroy=extend_schema(
        summary="Удалить курс",
        description=(
            "Доступно только владельцу. Модератору удаление запрещено. "
            "Требуется JWT."
        ),
        responses={204: None, 401: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    ),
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

    def perform_update(self, serializer):
        previous_updated_at = serializer.instance.updated_at
        course = serializer.save()
        if should_notify_course(course.pk, previous_updated_at):
            send_course_update_email.delay_on_commit(course.pk)


class LessonListCreateAPIView(ListCreateAPIView):
    """Получение списка уроков и создание нового урока"""

    queryset = Lesson.objects.select_related("course", "owner")
    serializer_class = LessonSerializer
    pagination_class = CourseLessonPagination

    @extend_schema(
        summary="Список уроков",
        description=(
            "Обычный пользователь видит свои уроки; модератор — все. "
            "Требуется JWT."
        ),
        parameters=PAGINATION_PARAMETERS,
        responses={200: LessonSerializer(many=True), 401: ErrorSerializer},
        auth=JWT_AUTH,
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Создать урок",
        description=(
            "Создаёт урок в собственном курсе. Модератору создание "
            "запрещено. Требуется JWT."
        ),
        request=LessonSerializer,
        responses={
            201: LessonSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                "Урок",
                value={
                    "course": 1,
                    "name": "Введение",
                    "description": "Первый урок",
                    "video_url": "https://youtube.com/watch?v=example",
                },
                request_only=True,
            )
        ],
        auth=JWT_AUTH,
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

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

    @extend_schema(
        summary="Получить урок",
        description="Доступно владельцу или модератору. Требуется JWT.",
        responses={200: LessonSerializer, 401: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        summary="Полностью изменить урок",
        description="Доступно владельцу или модератору. Требуется JWT.",
        request=LessonSerializer,
        responses={
            200: LessonSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    )
    def put(self, request, *args, **kwargs):
        return super().put(request, *args, **kwargs)

    @extend_schema(
        summary="Частично изменить урок",
        description="Доступно владельцу или модератору. Требуется JWT.",
        request=LessonSerializer,
        responses={
            200: LessonSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
        },
        auth=JWT_AUTH,
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    @extend_schema(
        summary="Удалить урок",
        description=(
            "Доступно только владельцу. Модератору удаление запрещено. "
            "Требуется JWT."
        ),
        responses={204: None, 401: ErrorSerializer, 403: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    )
    def delete(self, request, *args, **kwargs):
        return super().delete(request, *args, **kwargs)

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

    def perform_update(self, serializer):
        previous_course_id = serializer.instance.course_id
        previous_updated_at = {
            previous_course_id: Course.objects.values_list(
                "updated_at",
                flat=True,
            ).get(pk=previous_course_id)
        }
        lesson = serializer.save()

        course_ids = {previous_course_id, lesson.course_id}
        if lesson.course_id not in previous_updated_at:
            previous_updated_at[lesson.course_id] = (
                Course.objects.values_list(
                    "updated_at",
                    flat=True,
                ).get(pk=lesson.course_id)
            )

        Course.objects.filter(pk__in=course_ids).update(
            updated_at=timezone.now()
        )
        for course_id in course_ids:
            if should_notify_course(
                course_id,
                previous_updated_at[course_id],
            ):
                send_course_update_email.delay_on_commit(course_id)


class SubscriptionAPIView(APIView):
    """Включение и отключение подписки текущего пользователя на курс"""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Переключить подписку на курс",
        description=(
            "Создаёт подписку, если её нет, либо удаляет существующую. "
            "Доступно любому авторизованному пользователю. Требуется JWT."
        ),
        request=SubscriptionRequestSerializer,
        responses={
            200: MessageSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            404: ErrorSerializer,
        },
        examples=[
            OpenApiExample("Запрос", value={"course_id": 1}, request_only=True),
            OpenApiExample(
                "Подписка добавлена",
                value={"message": "Подписка добавлена"},
                response_only=True,
                status_codes=["200"],
            ),
        ],
        auth=JWT_AUTH,
    )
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


@extend_schema_view(
    list=extend_schema(
        summary="Список своих Stripe-платежей",
        description=(
            "Обычный пользователь видит только собственные платежи; "
            "администратор — все. Требуется JWT."
        ),
        responses={200: PaymentSerializer(many=True), 401: ErrorSerializer},
        auth=JWT_AUTH,
    ),
    retrieve=extend_schema(
        summary="Получить Stripe-платёж",
        description=(
            "Доступно владельцу платежа или администратору. Чужой платёж "
            "возвращает 404, чтобы не раскрывать его существование. Требуется JWT."
        ),
        responses={200: PaymentSerializer, 401: ErrorSerializer, 404: ErrorSerializer},
        auth=JWT_AUTH,
    ),
)
class PaymentViewSet(ModelViewSet):
    """Создание, просмотр и синхронизация Stripe-платежей."""

    queryset = Payment.objects.select_related("user", "course")
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ("get", "post", "head", "options")

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_staff or self.request.user.is_superuser:
            return queryset
        return queryset.filter(user=self.request.user)

    def get_serializer_class(self):
        if self.action == "create":
            return PaymentCreateSerializer
        if self.action == "status":
            return PaymentStatusSerializer
        return PaymentSerializer

    @extend_schema(
        summary="Создать платёж за курс",
        description=(
            "Создаёт локальный платёж, Stripe Product, Stripe Price и Stripe "
            "Checkout Session. Клиент передаёт только ID платного курса. "
            "Требуется JWT; пользователь, сумма и Stripe ID задаются сервером."
        ),
        request=PaymentCreateSerializer,
        responses={
            201: PaymentSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            502: ErrorSerializer,
            503: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                "Создание платежа",
                value={"course": 1},
                request_only=True,
            ),
            OpenApiExample(
                "Checkout создан",
                value={
                    "id": 1,
                    "course": 1,
                    "course_name": "Python для начинающих",
                    "amount": "1990.00",
                    "currency": "rub",
                    "status": "pending",
                    "payment_url": "https://checkout.stripe.com/example",
                    "stripe_product_id": "prod_example",
                    "stripe_price_id": "price_example",
                    "stripe_session_id": "cs_test_example",
                    "stripe_payment_status": "unpaid",
                    "stripe_session_status": "open",
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
        auth=JWT_AUTH,
    )
    def create(self, request, *args, **kwargs):
        request_serializer = PaymentCreateSerializer(
            data=request.data,
            context=self.get_serializer_context(),
        )
        request_serializer.is_valid(raise_exception=True)
        course = request_serializer.validated_data["course"]

        payment = Payment.objects.create(
            user=request.user,
            course=course,
            amount=course.price,
            currency=settings.STRIPE_CURRENCY,
        )

        try:
            product_data = create_stripe_product(payment)
            payment.stripe_product_id = product_data["stripe_product_id"]
            payment.save(update_fields=("stripe_product_id", "updated_at"))

            price_data = create_stripe_price(
                payment,
                payment.stripe_product_id,
            )
            payment.stripe_price_id = price_data["stripe_price_id"]
            payment.save(update_fields=("stripe_price_id", "updated_at"))

            session_data = create_checkout_session(
                payment,
                payment.stripe_price_id,
            )
            payment.stripe_session_id = session_data["stripe_session_id"]
            payment.payment_url = session_data["payment_url"]
            sync_payment_status(payment, session_data)
            payment.save(
                update_fields=(
                    "stripe_session_id",
                    "payment_url",
                    "stripe_payment_status",
                    "stripe_session_status",
                    "status",
                    "updated_at",
                )
            )
        except StripeServiceError as error:
            payment.status = Payment.Status.FAILED
            payment.save(update_fields=("status", "updated_at"))
            return Response(
                {"detail": str(error)},
                status=error.status_code,
            )

        return Response(
            PaymentSerializer(payment, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Проверить статус Stripe Checkout Session",
        description=(
            "Запрашивает актуальный payment_status у Stripe и обновляет "
            "локальный статус. Доступно владельцу платежа или администратору. "
            "Требуется JWT."
        ),
        request=None,
        responses={
            200: PaymentStatusSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
            404: ErrorSerializer,
            502: ErrorSerializer,
            503: ErrorSerializer,
        },
        examples=[
            OpenApiExample(
                "Оплата завершена",
                value={
                    "id": 1,
                    "status": "paid",
                    "stripe_payment_status": "paid",
                    "stripe_session_status": "complete",
                    "stripe_session_id": "cs_test_example",
                },
                response_only=True,
                status_codes=["200"],
            )
        ],
        auth=JWT_AUTH,
    )
    @action(detail=True, methods=("get",), url_path="status")
    def status(self, request, pk=None):
        payment = self.get_object()
        if not payment.stripe_session_id:
            return Response(
                {"detail": "Для платежа ещё не создана Stripe-сессия."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            session_data = retrieve_checkout_session(
                payment.stripe_session_id
            )
        except StripeServiceError as error:
            return Response(
                {"detail": str(error)},
                status=error.status_code,
            )

        sync_payment_status(payment, session_data)
        payment.save(
            update_fields=(
                "stripe_payment_status",
                "stripe_session_status",
                "status",
                "updated_at",
            )
        )
        return Response(PaymentStatusSerializer(payment).data)


class PaymentSuccessAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Возврат после успешной оплаты",
        description=(
            "Публичный адрес возврата Stripe Checkout. Факт оплаты следует "
            "проверять через endpoint статуса, а не по одному редиректу."
        ),
        responses={200: MessageSerializer},
        auth=[],
    )
    def get(self, request):
        return Response({"message": "Платёж принят. Проверьте его статус."})


class PaymentCancelAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Возврат после отмены оплаты",
        description="Публичный адрес возврата при отмене Stripe Checkout.",
        responses={200: MessageSerializer},
        auth=[],
    )
    def get(self, request):
        return Response({"message": "Оплата отменена."})
