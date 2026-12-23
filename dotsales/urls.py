from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from api.api import global_api
from operations.views import router

urlpatterns = [
    path(
        "admin/login/",
        RedirectView.as_view(pattern_name="account_login", query_string=True),
    ),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("api/", global_api.urls),
    path("", include("operations.legacy")),
    *router.patterns,
]
