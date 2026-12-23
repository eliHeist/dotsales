"""An optional, separate walk-in cash register. Never cache the authenticated workspace."""

import json
from decimal import Decimal

from django import forms
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from ..models import Document, Settings, Shift
from ..navigation import access
from ..services import require, trade
from . import router
from .common import boundary


@router.route("cash/", name="cash")
def shell(request):
    if not settings.OFFLINE_CHECKOUT:
        raise Http404
    # No request context, cookies, user details or CSRF tokens in this cached response.
    return render(None, "cash.html")


@router.route("cash/sw.js", name="worker")
def worker(request):
    if not settings.OFFLINE_CHECKOUT:
        raise Http404
    return render(None, "worker.js", content_type="text/javascript")


def snapshot(branch):
    products = []
    for batch in (
        branch.batches.filter(
            active=True, product__is_active=True, product__product__active=True
        )
        .select_related("product__product")
        .prefetch_related("sales", "device_set")
    ):
        p = batch.product.product
        if (
            not batch.selling_price
            or batch.selling_price < p.retail_floor
            or (batch.expiry and batch.expiry < timezone.localdate())
        ):
            continue
        count = batch.get_balance()
        if count <= 0:
            continue
        products.append(
            {
                "batch": batch.pk,
                "label": str(p),
                "price": int(batch.selling_price),
                "qty": str(count),
                "barcode": p.barcode,
                "tracked": p.track_imei,
                "expiry": batch.expiry,
                "codes": [d.imei for d in batch.device_set.all() if d.available],
            }
        )
    return products


@transaction.atomic
def replay(user, branch, config, data):
    nonce = forms.UUIDField().clean(data["id"])
    prior = Document.objects.filter(
        branch=branch, user=user, kind="sale", submission=nonce
    ).first()
    if prior:
        return prior
    shift = (
        Shift.objects.select_for_update()
        .filter(branch=branch, user=user, closed=None)
        .first()
    )
    require(
        data["shift"] == (shift.pk if shift else None),
        "Shift changed. Review this sale with a manager.",
    )
    items = data["items"]
    require(isinstance(items, list) and 1 <= len(items) <= 100, "Check item count.")
    rows = []
    total = 0
    for item in items:
        batch = branch.batches.select_for_update().get(
            pk=forms.IntegerField(min_value=1).clean(item["batch"]),
            active=True,
            product__is_active=True,
            product__product__active=True,
        )
        price = forms.IntegerField(min_value=1, max_value=9999999999).clean(
            item["price"]
        )
        require(
            batch.selling_price == price
            and price >= batch.product.product.retail_floor,
            "Price changed. Review before posting.",
        )
        qty = forms.DecimalField(
            min_value=Decimal("0.01"), max_digits=10, decimal_places=2
        ).clean(item["qty"])
        codes = forms.CharField(required=False, max_length=6000).clean(
            item.get("serials")
        )
        rows.append(dict(batch=batch, price=price, quantity=qty, serials=codes))
        total += int(qty * price)
    paid = forms.IntegerField(min_value=1, max_value=9999999999).clean(data["paid"])
    require(paid >= total, "Cash amount is below total.")
    when = forms.DateTimeField().clean(data["time"])
    return trade(
        branch,
        user,
        config,
        "sale",
        dict(
            method="Cash",
            paid=paid,
            submission=nonce,
            reference=f"Offline {nonce}",
            note=f"Device time {when.isoformat()}",
        ),
        rows,
    )


@router.route("cash/sync/", name="cash_sync")
@never_cache
@require_http_methods(["GET", "POST"])
def sync(request):
    if not settings.OFFLINE_CHECKOUT:
        raise Http404
    if not request.user.is_authenticated or "sale" not in access(request.user):
        return JsonResponse({"error": "Sign in with checkout access."}, status=403)
    _, branch = boundary(request)
    if not branch:
        return JsonResponse({"error": "Select a branch."}, status=403)
    identity = f"{request.user.pk}/{branch.company_id}/{branch.pk}"
    config, _ = Settings.objects.get_or_create(company=branch.company)
    if request.method == "GET":
        shift = Shift.objects.filter(
            user=request.user, branch=branch, closed=None
        ).first()
        return JsonResponse(
            dict(
                owner=identity,
                branch=str(branch),
                products=snapshot(branch),
                csrf=get_token(request),
                shift=shift.pk if shift else None,
                blocked=config.require_shift and not shift,
            )
        )
    try:
        data = json.loads(request.body)
        require(
            data["owner"] == identity,
            "Sign in as the original cashier and select the original branch.",
        )
        doc = replay(request.user, branch, config, data)
        return JsonResponse({"number": doc.pk})
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages)}, status=409)
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        IntegrityError,
        ObjectDoesNotExist,
        OverflowError,
    ):
        return JsonResponse(
            {"error": "Check branch, batch and transaction details."}, status=409
        )
