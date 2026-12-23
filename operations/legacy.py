"""Keep existing bookmarked URLs readable without allowing old inventory writes."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.views.decorators.http import require_safe

from .models import Document


@login_required
@require_safe
def workspace(request, page, bpk=None, pk=None):
    url = reverse("workspace", args=[page])
    if bpk:
        if pk and page == "sales":
            return redirect(
                "receipt", pk=get_object_or_404(Document, branch_id=bpk, sale_id=pk).pk
            )
        url += f"?branch={bpk}"
    return redirect(url)


urlpatterns = [
    path("branches/", workspace, {"page": "branches"}),
    path("products/", workspace, {"page": "products"}),
    path("users/", workspace, {"page": "staff"}),
    path("branches/<int:bpk>", workspace, {"page": "overview"}),
    path("branches/<int:bpk>/products", workspace, {"page": "stock"}),
    path("branches/<int:bpk>/products/<int:pk>", workspace, {"page": "batches"}),
    path("branches/<int:bpk>/sales", workspace, {"page": "sales"}),
    path("branches/<int:bpk>/sales/form", workspace, {"page": "sale"}),
    path("branches/<int:bpk>/sales/form/<int:pk>", workspace, {"page": "sales"}),
    path("branches/<int:bpk>/sales/analytics", workspace, {"page": "income"}),
]
