from datetime import date, timedelta

from django.db.models import Sum
from django.db.models.functions import TruncDate

from ..models import Document, Posting
from ..navigation import TITLES
from ..reports import metrics, report, stock_rows, totals
from .common import documents, table


def parse_date(value, default):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return default


def analytics(request, ctx):
    page = ctx["page"]
    b = ctx["branch"]
    settings = ctx["settings"]
    start = parse_date(request.GET.get("start"), ctx["today"] - timedelta(days=29))
    end = parse_date(request.GET.get("end"), ctx["today"])
    all_branches = request.GET.get("scope") == "all" and "reports" in ctx["allowed"]
    scope = ctx["branches"] if all_branches else [b]
    docs = Document.objects.filter(branch__in=scope, created__date__range=(start, end))
    ctx.update(start=start, end=end, all_branches=all_branches, settings=settings)
    ctx["dated"] = True
    if page == "overview":
        entries = Posting.objects.filter(document__in=docs)
        rev, gross, _ = metrics(entries)
        t = totals(
            Posting.objects.filter(
                document__branch__in=scope, document__created__date__lte=end
            )
        )
        if "reports" in ctx["allowed"]:
            ctx["cards"] = [
                (label, value, key)
                for label, value, key in [
                    ("Net sales", rev, "sales"),
                    ("Gross profit", gross, "income"),
                    ("Receivables", t.get("Receivables", 0), "receivables"),
                    ("Payables", -t.get("Payables", 0), "payables"),
                ]
                if key in ctx["allowed"]
            ]
            series = []
            by_day = (
                entries.filter(account="Sales")
                .annotate(day=TruncDate("document__created"))
                .values("day")
                .annotate(amount=Sum("amount"))
            )
            amounts = {row["day"]: -row["amount"] for row in by_day}
            for day in range(6, -1, -1):
                dt = end - timedelta(days=day)
                series.append((dt.strftime("%a"), amounts.get(dt, 0)))
            peak = max(1, max(v for _, v in series))
            ctx["series"] = [(d, v, round(100 * max(0, v) / peak)) for d, v in series]
        ctx["alerts"] = [
            (TITLES[k], len(stock_rows(b, k, settings, False)[1]), k)
            for k in ("low", "expiring", "expired", "idle")
            if k in ctx["allowed"]
        ]
        if "sales" in ctx["allowed"]:
            documents(ctx, docs.filter(kind="sale"))
    elif page == "debts":
        open_invoices = Document.objects.filter(
            branch__in=scope, kind__in=["sale", "purchase"], created__date__lte=end
        )
        documents(
            ctx,
            open_invoices.filter(pk__in=[d.pk for d in open_invoices if d.balance > 0]),
        )
    elif page in ("sales", "purchases", "returns"):
        documents(ctx, docs.filter(kind=page[:-1]))
    else:
        table(
            ctx,
            *report(
                page, ctx["branches"] if page == "comparison" else scope, start, end
            ),
        )
