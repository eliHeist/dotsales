from datetime import timedelta

from .base import ALLOWED_HOSTS, DEBUG, SECRET_KEY, env

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
    "django.contrib.auth.backends.ModelBackend",
    "accounts.c_auth.auth_backends.CPermissionBackend",
]


SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
AUTH_USER_MODEL = "users.User"
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "account_login"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_ADAPTER = "operations.auth.StaffAdapter"
MFA_SUPPORTED_TYPES = ["webauthn", "recovery_codes", "totp"]
MFA_PASSKEY_LOGIN_ENABLED = True
MFA_TOTP_ISSUER = "TerekaOnline"
MFA_WEBAUTHN_ALLOW_INSECURE_ORIGIN = (
    DEBUG
    and set(ALLOWED_HOSTS) <= {"localhost", "127.0.0.1"}
    and env.bool("LOCAL_PASSKEY", default=False)
)


NINJA_JWT = {
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "JWT_AUTH_COOKIE": "refresh_token",  # Cookie name
    "JWT_AUTH_COOKIE_HTTP_ONLY": True,
    "JWT_AUTH_COOKIE_SECURE": True,  # Use False for local dev (HTTP)
    "JWT_AUTH_COOKIE_SAMESITE": "Strict",
    "JWT_AUTH_COOKIE_PATH": "/",
}

MFA_ADAPTER = "operations.auth.WorkspaceMFAAdapter"
MFA_FORMS = {
    "add_webauthn": "operations.auth.PasskeyForm",
    "login_webauthn": "operations.auth.PasskeyLoginForm",
}
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[TerekaOnline] "

SECURE_SSL_REDIRECT = env.bool("HTTPS_REDIRECT", default=False)
SECURE_HSTS_SECONDS = env.int("HSTS_SECONDS", default=0)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool("HSTS_SUBDOMAINS", default=False)
SECURE_HSTS_PRELOAD = env.bool("HSTS_PRELOAD", default=False)
