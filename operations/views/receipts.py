from smtplib import SMTPException

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import EmailMessage
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string

from dotsales.dakdot import DakDotError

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
    doc = get_object_or_404(
        Document.objects.select_related("branch__company", "party").prefetch_related(
            "related"
        ),
        pk=pk,
        branch__in=ctx["branches"],
    )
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
    active_branch = doc.branch == ctx["branch"]
    if request.method == "POST" and not active_branch:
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
            render_to_string(
                "components/invoice.txt",
                {"doc": doc, "paid": doc.total - doc.balance, "reminder": reminder},
            ),
            to=[doc.party.email],
        )
        try:
            if getattr(mail.get_connection(), "supports_attachments", True):
                mail.attach(
                    f"invoice-{doc.pk}.pdf", invoice(doc).content, "application/pdf"
                )
            if mail.send():
                detail = f"{subject} submitted for #{doc.pk}"
                if hasattr(mail, "dakdot_id"):
                    detail += f" · DakDot {mail.dakdot_id}"
                s.log(doc.branch, request.user, detail)
                messages.success(request, f"{subject} submitted for delivery.")
            else:
                messages.error(request, "Message was not sent.")
        except DakDotError:
            messages.error(
                request,
                "Email submission unconfirmed. Ask your administrator to check DakDot before resending.",
            )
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
        active_branch=active_branch,
        title=str(doc),
        methods=s.FUNDS,
        change=doc.tendered - doc.paid,
        refundable=active_branch
        and doc.kind in ("sale", "purchase")
        and "returns" in ctx["allowed"]
        and not doc.related.filter(kind="return").exists(),
    )
    return render(request, "receipt.html", ctx)
