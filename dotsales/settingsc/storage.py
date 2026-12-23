from .base import BASE_DIR, DEBUG, env

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "dotsales/assets/staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "dotsales/assets/media"
USE_AZURE = env.bool("USE_AZURE", default=False)
if not DEBUG and USE_AZURE:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.azure_storage.AzureStorage",
            "OPTIONS": {
                "connection_string": env("AZURE_CONNECTION_STRING"),
                "account_name": env("AZURE_ACCOUNT_NAME"),
                "account_key": env("AZURE_ACCOUNT_KEY"),
                "azure_container": env("AZURE_MEDIA_CONTAINER"),
                "expiration_secs": int(env("AZURE_URL_EXPIRATION_SECS")),
            },
        },
        "staticfiles": {
            "BACKEND": "storages.backends.azure_storage.AzureStorage",
            "OPTIONS": {
                "connection_string": env("AZURE_CONNECTION_STRING"),
                "account_name": env("AZURE_ACCOUNT_NAME"),
                "account_key": env("AZURE_ACCOUNT_KEY"),
                "azure_container": env("AZURE_STATIC_CONTAINER"),
            },
        },
    }
