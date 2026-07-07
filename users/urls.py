from django.urls import path
from rest_framework.routers import SimpleRouter
from users.views import (
    LegacyPaymentViewSet,
    UserRegisterAPIView,
    UserTokenObtainPairView,
    UserTokenRefreshView,
    UserViewSet,
)


router = SimpleRouter()
router.register(
    "legacy-payments",
    LegacyPaymentViewSet,
    basename="legacy-payment",
)
router.register("users", UserViewSet, basename="user")


urlpatterns = [
    path("users/register/", UserRegisterAPIView.as_view(), name="user-register"),
    path("users/token/", UserTokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("users/token/refresh/", UserTokenRefreshView.as_view(), name="token-refresh"),
]

urlpatterns += router.urls
