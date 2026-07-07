from django.urls import path
from rest_framework.routers import SimpleRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from users.views import PaymentViewSet, UserRegisterAPIView, UserViewSet


router = SimpleRouter()
router.register("payments", PaymentViewSet, basename="payment")
router.register("users", UserViewSet, basename="user")


urlpatterns = [
    path("users/register/", UserRegisterAPIView.as_view(), name="user-register"),
    path("users/token/", TokenObtainPairView.as_view(), name="token-obtain-pair"),
    path("users/token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
]

urlpatterns += router.urls
