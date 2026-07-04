from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from rest_framework.viewsets import ModelViewSet

from users.models import Payment
from users.serializers import PaymentSerializer


class PaymentViewSet(ModelViewSet):
    """CRUD для платежей с фильтрацией и сортировкой."""

    queryset = Payment.objects.select_related("user", "paid_course", "paid_lesson").all()

    serializer_class = PaymentSerializer

    filter_backends = (DjangoFilterBackend, OrderingFilter)

    filterset_fields = ("paid_course", "paid_lesson", "payment_method")

    ordering_fields = ("payment_date",)

    ordering = ("-payment_date",)