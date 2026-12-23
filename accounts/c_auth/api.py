"""Compatibility access tokens for clients without enrolled second factors."""

from allauth.mfa.adapter import get_adapter
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import transaction
from django.http import JsonResponse
from ninja_extra import api_controller, http_get, http_post
from ninja_jwt.authentication import JWTAuth
from ninja_jwt.exceptions import TokenError
from ninja_jwt.tokens import RefreshToken

from .schemas import TokenObtainPairIn, UserDetailsOut


def issue(user):
    if not user or get_adapter().is_mfa_enabled(user):
        return JsonResponse({"detail": "Use workspace sign-in."}, status=401)
    refresh = RefreshToken.for_user(user)
    response = JsonResponse({"access": str(refresh.access_token)})
    response.set_cookie(
        "refresh_token",
        str(refresh),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        max_age=int(settings.NINJA_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
    )
    return response


@api_controller("/auth", tags=["Auth & Users"])
class AuthController:
    @http_post("/token/pair", auth=None, url_name="login")
    def obtain_token(self, request, payload: TokenObtainPairIn):
        return issue(
            authenticate(request, email=payload.email, password=payload.password)
        )

    @http_post("/token/refresh", auth=None, url_name="token_refresh")
    @transaction.atomic
    def refresh_token(self, request):
        try:
            refresh = RefreshToken(request.COOKIES["refresh_token"])
            user = (
                get_user_model()
                .objects.filter(pk=refresh["user_id"], is_active=True)
                .first()
            )
            refresh.blacklist()
            return issue(user)
        except (KeyError, TokenError):
            return JsonResponse({"detail": "Sign in again."}, status=401)

    @http_post("/token/blacklist", auth=None, url_name="logout")
    def logout(self, request):
        try:
            RefreshToken(request.COOKIES["refresh_token"]).blacklist()
        except (KeyError, TokenError):
            pass
        response = JsonResponse({"message": "Signed out"})
        response.delete_cookie("refresh_token")
        return response

    @http_get("/me", auth=JWTAuth(), response=UserDetailsOut)
    def get_user_details(self, request):
        if get_adapter().is_mfa_enabled(request.auth):
            return JsonResponse({"detail": "Use workspace sign-in."}, status=401)
        return request.auth
