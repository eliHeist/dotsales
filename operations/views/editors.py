from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.c_auth.models import CGroup

from .. import forms as f
from .. import services as s
from ..management_actions import merge_form
from ..models import Device, Event, Label, Price, Shift
from ..navigation import SECTIONS, TITLES, assignable
from ..reports import stock_rows
from . import TRADE
from .analytics import analytics
from .common import documents, table


def editors(request, ctx, data, edit):
    page = ctx["page"]
    b = ctx["branch"]
    u = request.user
    c = u.company
    settings = ctx["settings"]
    form = items = None
    if page in TRADE or page in f.MONEY or page in f.LABELS or page == "shifts":
        form = f.form_for(page, b, settings, ctx["branches"], data)
        if not u.is_company_admin:
            form.fields.pop("created", None)
        if page in TRADE:
            factory, ctx["catalog"] = f.item_form(b, page, settings)
            items = factory(data)
        if page in f.LABELS:
            table(
                ctx,
                ["Name"],
                [(x.name,) for x in Label.objects.filter(company=c, kind=page)],
            )
        elif page == "shifts":
            shifts = Shift.objects.filter(branch=b).order_by("-pk")
            if not u.is_company_admin:
                shifts = shifts.filter(user=u)
            ctx["shift"] = shifts.filter(user=u, closed=None).first()
            if ctx["shift"]:
                form = None
            table(
                ctx,
                [
                    "Staff",
                    "Shift",
                    "Opened",
                    "Closed",
                    "Expected",
                    "Counted",
                    "Variance",
                ],
                [
                    (
                        x.user.email,
                        x.kind,
                        str(timezone.localtime(x.opened))[:16],
                        str(timezone.localtime(x.closed))[:16] if x.closed else "Open",
                        x.expected,
                        x.counted,
                        x.counted - x.expected if x.closed else None,
                    )
                    for x in shifts
                ],
            )
        elif page not in ("sale", "purchase"):
            documents(ctx, b.document_set.filter(kind=page))
    elif page == "products":
        qs = c.products.order_by("name", "variant", "pk")
        obj = get_object_or_404(qs, pk=edit) if edit else None
        form = f.ProductForm(
            c,
            data,
            instance=obj,
            initial={
                "branches": list(
                    obj.branch_products.filter(is_active=True).values_list(
                        "branch_id", flat=True
                    )
                )
                if obj
                else []
            },
        )
        table(
            ctx,
            [
                "Product",
                "Variant",
                "SKU",
                "Category",
                "Barcode",
                "Retail",
                "Wholesale",
                "Status",
            ],
            [
                (
                    p.name,
                    p.variant,
                    p.product_code,
                    p.category,
                    p.barcode,
                    p.unit_price,
                    p.wholesale,
                    "Active" if p.active else "Inactive",
                )
                for p in qs
            ],
        )
        ctx["edit_ids"] = [p.pk for p in qs]
    elif page in ("customers", "suppliers", "receivables", "payables"):
        supplier = page in ("suppliers", "payables")
        qs = f.parties(b, settings, supplier).order_by("name", "pk")
        if page in ("customers", "suppliers"):
            obj = get_object_or_404(qs, pk=edit) if edit else None
            form = f.PartyForm(data, instance=obj)
            if obj or not u.is_company_admin:
                form.fields["opening"].disabled = True
            if not u.is_company_admin:
                form.fields["credit_limit"].disabled = True
                form.fields["terms_days"].disabled = True
            ctx["edit_ids"] = [p.pk for p in qs]
        table(
            ctx,
            [
                "Name",
                "Phone",
                "Email",
                "Opening",
                "Balance",
                "Credit limit",
                "Terms (days)",
            ],
            [
                (
                    p.name,
                    p.phone,
                    p.email,
                    p.opening,
                    s.balance(p),
                    p.credit_limit or "—",
                    p.terms_days,
                )
                for p in qs
            ],
        )
        ctx["statement_ids"] = [p.pk for p in qs]
        if request.GET.get("party"):
            party = get_object_or_404(
                qs, pk=request.GET["party"] if request.GET["party"].isdigit() else 0
            )
            ctx.update(title=str(party), edit_ids=[], statement_ids=[])
            form = None
            documents(ctx, party.documents.filter(branch__in=ctx["branches"]))
    elif page == "prices":
        qs = Price.objects.filter(
            product__company=c, party__in=f.parties(b, settings, False)
        ).order_by("pk")
        form = f.PriceForm(
            data, instance=get_object_or_404(qs, pk=edit) if edit else None
        )
        ctx["edit_ids"] = [p.pk for p in qs]
        form.fields["party"].queryset = f.parties(b, settings, False)
        form.fields["product"].queryset = c.products.filter(active=True)
        table(
            ctx,
            ["Customer", "Product", "Price"],
            [(str(p.party), str(p.product), p.amount) for p in qs],
        )
    elif page.startswith("merge-"):
        form = merge_form(page, b, data)
    elif page == "settings":
        form = f.SettingsForm(data, instance=settings)
    elif page == "branches":
        qs = c.branches.order_by("name")
        form = f.BranchForm(
            data, instance=get_object_or_404(qs, pk=edit) if edit else None
        )
        ctx["edit_ids"] = [x.pk for x in qs]
        table(
            ctx,
            ["Branch", "Location", "Email", "Phone"],
            [(x.name, x.location, x.email, x.phone_1) for x in qs],
        )
    elif page == "staff":
        qs = (
            c.users.filter(is_company_admin=False, is_admin=False, is_superuser=False)
            .prefetch_related("accessible_branches", "c_groups")
            .order_by("email")
        )
        staff = get_object_or_404(qs, pk=edit) if edit else None
        form = f.StaffForm(
            c,
            data,
            initial={
                "email": staff.email,
                "active": staff.is_active,
                "branches": staff.accessible_branches.all(),
                "roles": staff.c_groups.all(),
                "custom": staff.workspace_roles.all(),
            }
            if staff
            else {},
        )
        form.staff = staff
        ctx["edit_ids"] = [x.pk for x in qs]
        table(
            ctx,
            ["Staff", "Active", "Branches", "Groups"],
            [
                (
                    x.email,
                    x.is_active,
                    ", ".join(b.name for b in x.accessible_branches.all()),
                    ", ".join(g.name for g in x.c_groups.all()),
                )
                for x in qs
            ],
        )
    elif page == "roles":
        qs = c.role_set.order_by("name")
        form = f.RoleForm(
            data, instance=get_object_or_404(qs, pk=edit) if edit else None
        )
        form.fields["pages"].choices = [
            (k, TITLES[k]) for k in TITLES if k in assignable()
        ]
        ctx["edit_ids"] = [x.pk for x in qs]
        table(
            ctx,
            ["Custom group", "Allowed pages"],
            [
                (g.name, ", ".join(TITLES[k] for k in g.pages if k in TITLES))
                for g in qs
            ],
        )
        ctx["groups"] = CGroup.objects.exclude(name="user_management")
    elif page == "log":
        table(
            ctx,
            ["Time", "Staff", "Activity"],
            [
                (str(timezone.localtime(x.created))[:19], x.user.email, x.detail)
                for x in Event.objects.filter(branch=b)
                .select_related("user")
                .order_by("-pk")
            ],
        )
    elif page == "incoming":
        ctx["incoming"] = b.incoming.filter(received=None, kind="transfer")
        documents(ctx, b.document_set.filter(kind="receipt"))
    elif page == "devices":
        table(
            ctx,
            ["IMEI", "Product", "Batch", "State"],
            [
                (
                    x.imei,
                    str(x.batch.product.product),
                    x.batch_id,
                    "Available" if x.available else "Released",
                )
                for x in Device.objects.filter(batch__branch=b)
            ],
        )
    elif page in SECTIONS["Inventory"]:
        table(ctx, *stock_rows(b, page, settings, "reports" in ctx["allowed"]))
    else:
        analytics(request, ctx)
    return form, items
