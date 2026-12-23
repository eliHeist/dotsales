from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from ..navigation import TITLES, access, navigation


def table(ctx, headers, rows, links=None):
    ctx.update(headers=headers, rows=list(rows), links=links or {})


def documents(ctx, docs):
    docs = list(
        docs.select_related("party", "user", "branch")
        .prefetch_related("related")
        .order_by("-pk")
    )
    table(
        ctx,
        ["Number", "Date", "Branch", "Staff", "Party", "Total", "Outstanding", "Due"],
        [
            (
                str(d),
                timezone.localtime(d.created).strftime("%d %b %Y %H:%M"),
                d.branch.name,
                d.user.email if d.user else "Legacy",
                str(d.party or "—"),
                d.total,
                d.balance if d.kind in ("sale", "purchase") else "—",
                (
                    "Returned"
                    if d.returned
                    else ("Overdue · " + str(d.due) if d.overdue else str(d.due or "—"))
                ),
            )
            for d in docs
        ],
        {str(d): f"/work/receipt/{d.pk}/" for d in docs},
    )


def boundary(request):
    user = request.user
    if not user.company_id:
        return [], None
    branches = user.company.branches.order_by("name")
    if not user.is_company_admin:
        branches = branches.filter(pk__in=user.accessible_branches.all())
    pk = request.GET.get("branch") or request.session.get("branch")
    branch = branches.filter(pk=pk).first() if str(pk).isdigit() else None
    if request.GET.get("branch") and not branch:
        raise PermissionDenied
    branch = branch or branches.first()
    if branch:
        request.session["branch"] = branch.pk
    return branches, branch


def context(request, page):
    branches, b = boundary(request)
    allowed = access(request.user)
    return dict(
        offline=settings.OFFLINE_CHECKOUT,
        branches=branches,
        branch=b,
        allowed=allowed,
        nav=navigation(allowed),
        page=page,
        title=TITLES.get(page, "Transaction"),
        today=timezone.localdate(),
    )
