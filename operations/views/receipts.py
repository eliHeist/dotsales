from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import EmailMessage
from django.shortcuts import get_object_or_404, redirect, render

from .. import forms as f
from .. import services as s
from ..exports import invoice
from ..models import Document, Settings
from . import router
from .common import context


@router.route("work/receipt/<int:pk>/", name="receipt")
@login_required
def receipt(request, pk):
    ctx = context(request, "receipt")
    doc = get_object_or_404(Document, pk=pk, branch__in=ctx["branches"])
    key = {
        "sale": "sales",
        "purchase": "purchases",
        "receipt": "incoming",
        "return": "returns",
        "opening balance": "payables"
        if doc.party and doc.party.supplier
        else "receivables",
    }.get(doc.kind, doc.kind)
    if key not in ctx["allowed"] and doc.kind not in ctx["allowed"]:
        raise PermissionDenied
    if request.GET.get("pdf"):
        return invoice(doc)
    if request.method == "POST" and (
        not ctx["branch"] or doc.branch_id != ctx["branch"].pk
    ):
        raise PermissionDenied
    if request.method == "POST" and request.POST.get("send") in ("invoice", "reminder"):
        if (
            not doc.party
            or not doc.party.email
            or doc.kind not in ("sale", "purchase")
            or doc.returned
        ):
            raise PermissionDenied
        reminder = request.POST["send"] == "reminder"
        if reminder and (doc.balance <= 0 or doc.kind != "sale"):
            raise PermissionDenied
        subject = "Payment reminder" if reminder else "Invoice"
        mail = EmailMessage(
            f"{doc.branch.company} · {subject} #{doc.pk}",
            f"{doc} · Total UGX {doc.total:,}. Outstanding UGX {doc.balance:,}. Due {doc.due or 'on receipt'}.",
            to=[doc.party.email],
        )
        mail.attach(f"invoice-{doc.pk}.pdf", invoice(doc).content, "application/pdf")
        try:
            if mail.send():
                s.log(doc.branch, request.user, f"{subject} sent for #{doc.pk}")
                messages.success(
                    request, "Message submitted to the configured email backend."
                )
            else:
                messages.error(request, "Message was not sent.")
        except (SMTPException, OSError):
            messages.error(request, "Check email settings.")
        return redirect("receipt", pk=pk)
    if request.method == "POST":
        if "returns" not in ctx["allowed"] or doc.branch != ctx["branch"]:
            raise PermissionDenied
        try:
            method = f.choice(s.FUNDS).clean(request.POST.get("method"))
            result = s.return_order(
                doc.branch,
                request.user,
                Settings.objects.get(company=request.user.company),
                doc.pk,
                method,
            )
            return redirect("receipt", pk=result.pk)
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    ctx.update(
        doc=doc,
        title=str(doc),
        methods=s.FUNDS,
        change=doc.tendered - doc.paid,
        refundable=doc.kind in ("sale", "purchase")
        and "returns" in ctx["allowed"]
        and not doc.related.filter(kind="return").exists(),
    )
    return render(request, "receipt.html", ctx)
