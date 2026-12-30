from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

from api.api import global_api
from operations.views import router

admin.site.site_title = "TerekaOnline"
admin.site.site_header = "TerekaOnline administration"

urlpatterns = [
    path("help/", TemplateView.as_view(template_name="guide.html"), name="guide"),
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
