from rest_framework import serializers

from users.models import Payment


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ("id", "user", "payment_date", "paid_course", "paid_lesson", "amount", "payment_method")
        read_only_fields = ("id", "payment_date",)

    def validate(self, attrs):
        current_course = getattr(self.instance, "paid_course", None)
        current_lesson = getattr(self.instance, "paid_lesson", None)

        paid_course = attrs.get("paid_course", current_course)
        paid_lesson = attrs.get("paid_lesson", current_lesson)

        if (paid_course is None and paid_lesson is None) or (
            paid_course is not None and paid_lesson is not None
        ):
            raise serializers.ValidationError(
                "Нужно указать либо оплаченный курс, либо оплаченный урок."
            )

        return attrs