from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]
env = environ.Env(DEBUG=(bool, False))
for file in (BASE_DIR / ".env", BASE_DIR / "dotsales/.env"):
    if file.exists():
        environ.Env.read_env(file)
DEBUG = env("DEBUG")
SECRET_KEY = env("SECRET_KEY")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
INTERNAL_IPS = env.list("INTERNAL_IPS", default=["127.0.0.1"])
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
CORS_ALLOW_CREDENTIALS = True
if env.bool("TRUST_PROXY", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
DATABASES = {
    "default": env.db("DATABASE_URL", default="sqlite:///db.sqlite3")
    if DEBUG
    else env.db("DATABASE_URL")
}
ROOT_URLCONF = "dotsales.urls"
WSGI_APPLICATION = "dotsales.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Kampala"
USE_I18N = USE_TZ = True
EMAIL_BACKEND = (
    "dotsales.email_backends.ResendEmailBackend"
    if env.bool("USE_RESEND", default=False)
    else env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
)
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=25)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="terekaonline@localhost")
TO_EMAILS = env.list("TO_EMAILS", default=[])
OFFLINE_CHECKOUT = env.bool("OFFLINE_CHECKOUT", default=False)

DAKDOT_URL = env("DAKDOT_URL", default="https://mail.dakdot.com")
DAKDOT_API_KEY = env("DAKDOT_API_KEY", default="")
DAKDOT_FROM_EMAIL = env("DAKDOT_FROM_EMAIL", default="")

# Only the provider receipt ID and status are logged for accepted messages.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"mail_status": {"class": "logging.StreamHandler"}},
    "loggers": {
        "dotsales.dakdot": {
            "handlers": ["mail_status"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
