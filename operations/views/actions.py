from django import forms
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import redirect

from .. import forms as f
from .. import services as s
from ..management_actions import close_shift, save_record
from ..models import Shift
from . import TRADE


def post(request, ctx, form, items):
    data = request.POST
    u = request.user
    b = ctx["branch"]
    page = ctx["page"]
    settings = ctx["settings"]
    if data:
        try:
            with transaction.atomic():
                if page == "incoming":
                    result = s.accept(
                        b, u, forms.IntegerField(min_value=1).clean(data.get("receive"))
                    )
                    return redirect("receipt", pk=result.pk)
                if page == "shifts" and ctx["shift"]:
                    shift = Shift.objects.select_for_update().get(
                        pk=ctx["shift"].pk, closed=None
                    )
                    close_shift(shift, data.get("counted"), settings)
                elif (
                    form is not None
                    and form.is_valid()
                    and (items is None or items.is_valid())
                ):
                    nonce = form.cleaned_data.get("submission")
                    if nonce:
                        prior = b.document_set.filter(
                            user=u, kind=page, submission=nonce
                        ).first()
                        if prior:
                            return redirect("receipt", pk=prior.pk)
                    if page in TRADE:
                        result = s.trade(
                            b,
                            u,
                            settings,
                            page,
                            form.cleaned_data,
                            [r for r in items.cleaned_data if r],
                        )
                        return redirect("receipt", pk=result.pk)
                    elif page in f.MONEY:
                        result = s.cashbook(b, u, settings, page, form.cleaned_data)
                        return redirect("receipt", pk=result.pk)
                    else:
                        save_record(page, form, b, u, settings)
                else:
                    raise ValidationError("Check the highlighted fields.")
            messages.success(request, "Saved successfully.")
            return redirect("workspace", page=page)
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
        except (IntegrityError, ObjectDoesNotExist):
            messages.error(
                request, "Duplicate or unavailable record. Review your entries."
            )
