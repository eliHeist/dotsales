from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from accounts.users.models import User
from inventory.products.models import Product

from .models import Document, Label, Party, Posting, Price, Shift
from .services import journal, log, require, sync_stock


def close_shift(shift, counted, settings):
    shift.expected = shift.opening + (
        Posting.objects.filter(document__shift=shift, account="Cash").aggregate(
            n=Sum("amount")
        )["n"]
        or 0
    )
    shift.counted = forms.IntegerField(min_value=0).clean(counted)
    shift.closed = timezone.now()
    shift.save()
    detail = f"Shift #{shift.pk} closed · expected {shift.expected:,} · counted {shift.counted:,} · variance {shift.counted - shift.expected:,}"
    log(shift.branch, shift.user, detail)
    if settings.shift_email:
        transaction.on_commit(
            lambda: send_mail(
                f"{shift.branch} · {shift.user}",
                detail,
                None,
                [settings.shift_email],
                fail_silently=True,
            )
        )


def merge_form(kind, branch, data):
    f = forms.Form(data)
    qs = (
        branch.company.products.filter(active=True)
        if kind == "merge-products"
        else Party.objects.filter(branch=branch, supplier=False, active=True)
    )
    for k in ("keep", "duplicate"):
        f.fields[k] = forms.ModelChoiceField(queryset=qs)
    f.fields["confirm"] = forms.BooleanField(
        label="Move history and deactivate duplicate"
    )
    return f


def merge(data):
    keep, old = data["keep"], data["duplicate"]
    require(keep != old, "Select two different records.")
    if isinstance(keep, Product):
        require(
            (keep.unit, keep.track_expiry, keep.track_imei)
            == (old.unit, old.track_expiry, old.track_imei),
            "Tracking rules and units must match.",
        )
        for bp in old.branch_products.all():
            target, _ = keep.branch_products.get_or_create(branch=bp.branch)
            bp.batches.update(product=target)
            bp.sales.update(product=target)
            bp.is_active = False
            bp.stock = 0
            bp.save()
            sync_stock(target)
        Price.objects.filter(product=old).update(product=keep)
    else:
        old.documents.update(party=keep)
        Price.objects.filter(party=old).update(party=keep)
        keep.opening += old.opening
        keep.save()
        old.opening = 0
    old.active = False
    old.save()


def save_record(page, form, branch, user, settings):
    data = form.cleaned_data
    company = branch.company
    if page.startswith("merge-"):
        merge(data)
        obj = f"{data['duplicate']} into {data['keep']}"
    elif page == "staff":
        obj = getattr(form, "staff", None) or User(company=company)
        if not obj.pk or data["password"]:
            require(data["password"], "Enter an initial password.")
            validate_password(data["password"], obj)
            obj.set_password(data["password"])
        require(
            not obj.pk or obj.email == data["email"],
            "Use account verification to change an email address.",
        )
        require(
            not User.objects.filter(email__iexact=data["email"])
            .exclude(pk=obj.pk)
            .exists(),
            "Email unavailable.",
        )
        obj.email = data["email"]
        obj.is_active = data["active"]
        obj.save()
        obj.accessible_branches.set(data["branches"])
        obj.c_groups.set(data["roles"])
        obj.workspace_roles.set(data["custom"])
    elif page == "products":
        obj = form.save(commit=False)
        obj.company = company
        obj.save()
        if "unit_price" in form.changed_data:
            from inventory.stock.models import StockBatch

            StockBatch.objects.filter(product__product=obj, active=True).update(
                selling_price=obj.unit_price
            )
        branches = data["branches"] or company.branches.all()
        obj.branch_products.exclude(branch__in=branches).update(is_active=False)
        for b in branches:
            obj.branch_products.update_or_create(branch=b, defaults={"is_active": True})
    elif page in ("customers", "suppliers"):
        obj = form.save(commit=False)
        fresh = not obj.pk
        if fresh:
            obj.branch = branch
            obj.supplier = page == "suppliers"
        obj.save()
        if fresh and obj.opening:
            doc = Document.objects.create(
                branch=branch,
                user=user,
                party=obj,
                kind="opening balance",
                total=obj.opening,
            )
            v = -obj.opening if obj.supplier else obj.opening
            journal(
                doc,
                ("Payables" if obj.supplier else "Receivables", v),
                ("Opening equity", -v),
            )
    elif page in ("branches", "roles"):
        obj = form.save(commit=False)
        obj.company = company
        obj.save()
    elif page in ("settings", "prices"):
        if (
            page == "settings"
            and "shared_balances" in form.changed_data
            and not data["shared_balances"]
        ):
            from django.db.models import F

            require(
                not Document.objects.filter(
                    branch__company=company, party__isnull=False
                )
                .exclude(party__branch=F("branch"))
                .exists(),
                "Reconcile shared accounts before switching to independent balances.",
            )
        obj = form.save()
    elif page == "shifts":
        obj = Shift.objects.create(branch=branch, user=user, **data)
    else:
        obj = Label.objects.create(company=company, kind=page, **data)
    log(branch, user, f"{page} · {obj} · {', '.join(form.changed_data)}")
