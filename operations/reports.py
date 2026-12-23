from datetime import timedelta

from django.db.models import Sum
from django.utils import timezone

from .models import Document, Line, Posting
from .services import FUNDS


def totals(entries):
    return dict(
        entries.values("account")
        .annotate(net=Sum("amount"))
        .values_list("account", "net")
    )


def metrics(entries):
    t = totals(entries)
    revenue = -t.get("Sales", 0)
    gross = revenue - t.get("Cost of sales", 0)
    net = gross - sum(
        n
        for k, n in t.items()
        if k.startswith("Expense · ")
        or k
        in ("Other income", "Other expenses", "Depreciation", "Stock variance", "Taxes")
    )
    return revenue, gross, net


def report(page, branches, start, end):
    docs = Document.objects.filter(
        branch__in=branches, created__date__range=(start, end)
    )
    entries = Posting.objects.filter(document__in=docs)
    if page == "comparison":
        return ["Branch", "Sales", "Gross profit", "Net income"], [
            (str(b), *metrics(entries.filter(document__branch=b))) for b in branches
        ]
    if page == "sellers":
        sales = docs.filter(kind="sale")
        return ["Staff", "Sales", "Amount at issue", "Received at issue"], [
            (
                email or "Legacy",
                sales.filter(user__email=email).count(),
                sum(sales.filter(user__email=email).values_list("total", flat=True)),
                sum(sales.filter(user__email=email).values_list("paid", flat=True)),
            )
            for email in sales.values_list("user__email", flat=True).distinct()
        ]
    if page == "performance":
        items = Line.objects.filter(
            document__in=docs, document__kind__in=["sale", "return"]
        ).select_related("document__original")
        rows = {}
        for line in items:
            d = line.document
            if d.kind == "return" and d.original.kind != "sale":
                continue
            sign = 1 if d.kind == "sale" else -1
            row = rows.setdefault(line.description, [0, 0, 0])
            row[0] += sign * line.quantity
            row[1] += sign * line.amount
            row[2] += sign * (line.amount - line.cost)
        return ["Variant", "Units", "Net sales", "Gross profit"], [
            (k, *v) for k, v in rows.items()
        ]
    if page == "ledger":
        return ["Date", "Branch", "Document", "Account", "Debit", "Credit"], [
            (
                p.document.created.date(),
                p.document.branch.name,
                str(p.document),
                p.account,
                max(0, p.amount),
                max(0, -p.amount),
            )
            for p in entries.select_related("document__branch").order_by("-pk")
        ]
    if page == "cashflow":
        return ["Account", "Received", "Paid", "Net"], [
            (k, sum(max(0, n) for n in vals), -sum(min(0, n) for n in vals), sum(vals))
            for k in FUNDS
            for vals in [
                list(entries.filter(account=k).values_list("amount", flat=True))
            ]
        ]
    if page == "income":
        rev, gross, net = metrics(entries)
        return ["Item", "UGX"], [
            ("Sales", rev),
            ("Cost of sales", rev - gross),
            ("Gross profit", gross),
            ("Expenses less other income", gross - net),
            ("Net income", net),
        ]
    cumulative = Posting.objects.filter(
        document__branch__in=branches, document__created__date__lte=end
    )
    t = totals(cumulative)
    if page == "position":
        assets = FUNDS + [
            "Inventory",
            "Receivables",
            "Equipment",
            "In transit",
            "Branch clearing",
        ]
        claims = [
            "Payables",
            "Capital",
            "Opening equity",
            "Retained earnings",
            "Loans",
            "Drawings",
        ]
        return ["Assets", "Amount", "Liabilities & equity", "Amount"], [
            (a, t.get(a, 0), b, -t.get(b, 0)) for a, b in zip(assets, claims)
        ] + [
            (assets[-2], t.get(assets[-2], 0), "Earnings", metrics(cumulative)[2]),
            (assets[-1], t.get(assets[-1], 0), "", ""),
        ]
    return ["Account", "Debit", "Credit"], [
        (k, max(n, 0), max(-n, 0)) for k, n in sorted(t.items())
    ] + [
        (
            "Total",
            sum(max(0, n) for n in t.values()),
            -sum(min(0, n) for n in t.values()),
        )
    ]


def stock_rows(branch, page, settings, finance):
    today = timezone.localdate()
    until = today + timedelta(days=settings.expiry_days)
    cutoff = today - timedelta(days=settings.unsold_days)
    if page in ("stock", "low", "idle"):
        rows = []
        for bp in (
            branch.branch_products.filter(is_active=True)
            .select_related("product")
            .prefetch_related("batches__sales__sale")
        ):
            batches = [b for b in bp.batches.all() if b.active]
            last = max(
                (i.sale.date for b in batches for i in b.sales.all()), default=None
            )
            qty = sum(b.get_balance() for b in batches)
            if page == "low" and qty > bp.product.minimum_stock:
                continue
            if page == "idle" and (
                qty <= 0 or (last or min(b.date for b in batches)) > cutoff
            ):
                continue
            rows.append(
                (
                    str(bp.product),
                    bp.product.unit,
                    qty,
                    bp.product.minimum_stock,
                    last or "—",
                    *(
                        [
                            sum(
                                int(b.get_balance() * (b.cost or 0) / b.quantity)
                                for b in batches
                                if b.quantity
                            )
                        ]
                        if finance
                        else []
                    ),
                )
            )
        return ["Product", "Unit", "In stock", "Minimum", "Last sale"] + (
            ["Cost value"] if finance else []
        ), rows
    rows = []
    for b in (
        branch.batches.filter(active=True)
        .select_related("product__product")
        .prefetch_related("sales")
    ):
        qty = b.get_balance()
        if page == "expired" and not (qty > 0 and b.expiry and b.expiry < today):
            continue
        if page == "expiring" and not (
            qty > 0 and b.expiry and today <= b.expiry <= until
        ):
            continue
        rows.append(
            (
                b.pk,
                str(b.product.product),
                b.date,
                b.expiry or "—",
                b.quantity,
                qty,
                b.selling_price,
            )
        )
    return [
        "Batch",
        "Product",
        "Received",
        "Expiry",
        "Original",
        "On hand",
        "Price",
    ], rows
