from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .. import forms as f
from ..models import Settings
from ..navigation import TITLES
from . import TRADE, router
from .actions import post
from .common import context
from .editors import editors
from .register import register


@router.route("", name="home")
@router.route("work/<slug:page>/", name="workspace")
@login_required
@require_http_methods(["GET", "POST"])
def workspace(request, page="overview"):
    ctx = context(request, page)
    if page not in TITLES:
        raise Http404
    if page not in ctx["allowed"]:
        raise PermissionDenied
    b = ctx["branch"]
    u = request.user
    c = u.company
    if not b:
        if c and u.is_company_admin:
            form = f.BranchForm(request.POST or None)
            if request.method == "POST" and form.is_valid():
                form.instance.company = c
                form.save()
                return redirect("home")
            ctx.update(form=form, title="Create your first branch")
        return render(request, "setup.html", ctx)
    if request.method == "POST" and request.POST.get("branch_id") != str(b.pk):
        messages.error(
            request, "Branch changed. Review the active branch before saving."
        )
        return redirect("workspace", page=page)
    settings, _ = Settings.objects.get_or_create(company=c)
    data = request.POST if request.method == "POST" else None
    edit = request.GET.get("edit")
    if edit and not edit.isdigit():
        raise PermissionDenied
    ctx["settings"] = settings
    form, items = editors(request, ctx, data, edit)
    if data:
        response = post(request, ctx, form, items)
        if response is not None:
            return response
    ctx.update(
        form=form,
        items=items,
        editing=edit,
        show_form=bool(
            edit
            or data
            or request.GET.get("add")
            or page in TRADE
            or page in f.MONEY
            or page in ("settings", "shifts")
            or page.startswith("merge-")
        ),
    )
    return register(request, ctx)
