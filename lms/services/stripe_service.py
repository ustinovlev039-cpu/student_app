from decimal import Decimal, ROUND_HALF_UP

import stripe
from django.conf import settings


class StripeServiceError(Exception):
    """Безопасная для API ошибка взаимодействия со Stripe"""

    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _configure_stripe():
    if not settings.STRIPE_SECRET_KEY:
        raise StripeServiceError("Сервис оплаты временно не настроен.", status_code=503)
    stripe.api_key = settings.STRIPE_SECRET_KEY


def _value(stripe_object, key):
    if isinstance(stripe_object, dict):
        return stripe_object.get(key)
    return getattr(stripe_object, key, None)


def _required_value(stripe_object, key, object_name):
    value = _value(stripe_object, key)
    if not value:
        raise StripeServiceError(
            f"Stripe не вернул {key} для {object_name}."
        )
    return value


def _stripe_call(callback, **kwargs):
    _configure_stripe()
    try:
        return callback(**kwargs)
    except stripe.StripeError as error:
        raise StripeServiceError("Stripe временно недоступен. Попробуйте позже.") from error


def create_stripe_product(payment):
    product = _stripe_call(
        stripe.Product.create,
        name=payment.course.name,
        description=payment.course.description or None,
        metadata={
            "payment_id": str(payment.pk),
            "course_id": str(payment.course_id),
        },
    )
    return {
        "stripe_product_id": _required_value(product, "id", "Product")
    }


def create_stripe_price(payment, stripe_product_id):
    if payment.amount <= Decimal("0"):
        raise StripeServiceError("Стоимость курса должна быть больше нуля.", status_code=400)

    amount_in_minor_units = int(
        (payment.amount * Decimal("100")).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )
    price = _stripe_call(stripe.Price.create, product=stripe_product_id, unit_amount=amount_in_minor_units, currency=payment.currency)
    return {"stripe_price_id": _required_value(price, "id", "Price")}


def create_checkout_session(payment, stripe_price_id):
    session = _stripe_call(
        stripe.checkout.Session.create,
        mode="payment",
        line_items=[{"price": stripe_price_id, "quantity": 1}],
        success_url=settings.STRIPE_SUCCESS_URL,
        cancel_url=settings.STRIPE_CANCEL_URL,
        client_reference_id=str(payment.pk),
        metadata={
            "payment_id": str(payment.pk),
            "course_id": str(payment.course_id),
        },
    )
    return {
        "stripe_session_id": _required_value(session, "id", "Checkout Session"),
        "payment_url": _required_value(session, "url", "Checkout Session"),
        "stripe_payment_status": _value(session, "payment_status"),
        "stripe_session_status": _value(session, "status"),
    }


def retrieve_checkout_session(stripe_session_id):
    session = _stripe_call(
        stripe.checkout.Session.retrieve,
        id=stripe_session_id,
    )
    return {
        "stripe_session_id": _value(session, "id"),
        "stripe_payment_status": _value(session, "payment_status"),
        "stripe_session_status": _value(session, "status"),
    }
