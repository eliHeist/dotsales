from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from inventory.stock.models import StockBatch

from .models import Device, Document, Event, Posting, Price, Shift

INBOUND = {"purchase", "opening", "increase"}
OUTBOUND = {"sale", "transfer", "decrease"}
FUNDS = ["Cash", "Mobile money", "Bank"]
METHOD = dict(zip(FUNDS, ["CASH", "MOBILE_MONEY", "BANK"]))


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def balance(party):
    sales = party.documents.filter(kind__in=["sale", "purchase"])
    return (
        party.opening
        + sum(d.balance for d in sales)
        - sum(
            party.documents.filter(
                kind__in=["collection", "settlement"], original=None
            ).values_list("paid", flat=True)
        )
    )


def journal(doc, *pairs):
    require(sum(value for _, value in pairs) == 0, "Unbalanced entry.")
    Posting.objects.bulk_create(
        [
            Posting(document=doc, account=name, amount=value)
            for name, value in pairs
            if value
        ]
    )


def log(branch, user, detail):
    Event.objects.create(branch=branch, user=user, detail=detail)


def new_document(branch, user, kind, data, settings):
    shift = (
        Shift.objects.select_for_update()
        .filter(branch=branch, user=user, closed=None)
        .first()
    )
    require(shift or not settings.require_shift, "Open your shift first.")
    fields = {
        k: data[k]
        for k in (
            "party",
            "submission",
            "reference",
            "note",
            "method",
            "payment_reference",
            "destination",
            "wholesale",
            "created",
        )
        if data.get(k)
    }
    if fields.get("created"):
        require(
            not shift and fields["created"] <= timezone.now(),
            "Do not backdate a shift or post a future transaction.",
        )
    if fields.get("party"):
        party = (
            fields["party"]
            .__class__.objects.select_for_update()
            .get(pk=fields["party"].pk, active=True, branch__company=branch.company)
        )
        require(
            settings.shared_balances or party.branch_id == branch.pk,
            "Choose a party from this branch.",
        )
        require(
            party.supplier == (kind in ("purchase", "settlement")),
            "Choose the correct type of trading partner.",
        )
        fields["party"] = party
    doc = Document.objects.create(
        branch=branch, user=user, kind=kind, shift=shift, **fields
    )
    log(branch, user, str(doc))
    return doc


def sync_stock(bp):
    bp.stock = sum(
        b.get_balance()
        for b in bp.batches.filter(active=True).prefetch_related("sales")
    )
    bp.save(update_fields=["stock"])


def serials(text, product, qty):
    codes = text.replace(",", " ").split()
    if product.track_imei:
        require(
            len(set(codes)) == len(codes) == qty
            and all(c.isdigit() and len(c) == 15 for c in codes),
            "Supply a unique 15-digit IMEI for each device.",
        )
    else:
        require(not codes, "This product does not track IMEIs.")
    return codes


def receive(bp, qty, cost, price, expiry, codes, day):
    require(not bp.product.track_expiry or expiry, "Enter the batch expiry date.")
    require(
        qty < 100000000 and cost < 10000000000,
        "Batch size or total cost exceeds the limit.",
    )
    batch = StockBatch.objects.create(
        branch=bp.branch,
        product=bp,
        quantity=qty,
        cost=cost,
        selling_price=price,
        expiry=expiry,
        date=day,
    )
    for code in codes:
        Device.objects.create(company=bp.branch.company, imei=code, batch=batch)
    return batch


def consume(doc, batch, qty, codes, price, unit_cost):
    require(qty <= batch.get_balance(), "Insufficient stock in this batch.")
    for code in codes:
        changed = Device.objects.filter(batch=batch, imei=code, available=True).update(
            available=False
        )
        require(changed, "Device unavailable or assigned to a different batch.")
    if doc.kind == "sale":
        require(
            not batch.expiry or batch.expiry >= timezone.localdate(),
            "Expired stock cannot be sold.",
        )
        doc.sale.items.create(
            product=batch.product,
            stock_batch=batch,
            quantity=qty,
            unit_price=price,
            unit_cost=unit_cost,
        )
    else:
        batch.adjustment -= qty
        batch.save(update_fields=["adjustment"])


@transaction.atomic
def trade(branch, user, settings, kind, data, rows):
    require(kind in INBOUND | OUTBOUND and rows, "Add a product.")
    doc = new_document(branch, user, kind, data, settings)
    day = timezone.localdate(doc.created)
    if kind == "transfer":
        require(
            doc.destination
            and doc.destination != branch
            and doc.destination.company_id == branch.company_id,
            "Choose another branch.",
        )
    if kind == "sale":
        doc.sale = branch.sales.create(date=day)
    cost = 0
    for row in rows:
        qty = row["quantity"]
        price = row.get("price")
        if kind in INBOUND:
            bp = branch.branch_products.select_for_update().get(
                pk=row["product"].pk, is_active=True
            )
            if kind == "opening":
                require(
                    not bp.batches.exists(),
                    "Opening stock already exists. Use an adjustment or purchase.",
                )
            if row.get("packs"):
                qty *= bp.product.pack_size
            codes = serials(row["serials"], bp.product, qty)
            line_cost = int(qty * price)
            batch = receive(
                bp, qty, line_cost, bp.product.unit_price, row.get("expiry"), codes, day
            )
        else:
            batch = branch.batches.select_for_update().get(
                pk=row["batch"].pk, active=True
            )
            bp = branch.branch_products.select_for_update().get(
                pk=batch.product_id, is_active=True
            )
            codes = serials(row["serials"], bp.product, qty)
            require(
                batch.quantity and batch.cost is not None,
                "Missing batch cost or quantity.",
            )
            unit_cost = batch.cost / batch.quantity
            line_cost = int(qty * unit_cost)
            if kind == "sale":
                product = bp.product
                default = product.wholesale if doc.wholesale else batch.selling_price
                special = Price.objects.filter(party=doc.party, product=product).first()
                if price is None:
                    price = special.amount if special else default
                floor = (
                    product.wholesale_floor if doc.wholesale else product.retail_floor
                )
                require(
                    price and (price >= floor or user.is_company_admin),
                    "Check the sale price and minimum price.",
                )
            consume(doc, batch, qty, codes, price, unit_cost)
        amount = int(qty * price) if kind == "sale" else line_cost
        require(
            amount < 1000000000000 and (kind != "sale" or amount > 0),
            "Check the quantity and price.",
        )
        doc.lines.create(
            batch=batch,
            quantity=qty,
            amount=amount,
            cost=line_cost,
            description=str(bp.product),
            serials=" ".join(codes),
        )
        doc.total += amount
        cost += line_cost
        sync_stock(bp)

    if kind in ("sale", "purchase"):
        split = data.get("split") or 0
        second = data.get("second_method")
        require(
            not split
            or (
                second
                and second != doc.method
                and data["paid"] > 0
                and split + data["paid"] <= doc.total
            ),
            "Split payments need two different accounts and must not exceed the invoice.",
        )
        doc.tendered = data["paid"] + split
        doc.paid = min(doc.tendered, doc.total)
        debt = doc.total - doc.paid
        require(
            doc.method == "Cash" and kind == "sale" or doc.tendered <= doc.total,
            "Payment exceeds total.",
        )
        require(doc.party or not debt, "Select a customer for credit.")
        if debt:
            doc.due = data.get("due") or day + timedelta(days=doc.party.terms_days)
            require(doc.due >= day, "Due date cannot precede the invoice date.")
            limit = doc.party.credit_limit
            require(
                not limit or balance(doc.party) + debt <= limit,
                "Credit limit exceeded.",
            )
        if kind == "sale":
            doc.sale.due_date = doc.due
            doc.sale.save()
            record_payment(doc.sale, doc, split, second)
            journal(
                doc,
                (doc.method, doc.paid - split),
                (second, split),
                ("Receivables", debt),
                ("Sales", -doc.total),
                ("Cost of sales", cost),
                ("Inventory", -cost),
            )
        else:
            journal(
                doc,
                ("Inventory", cost),
                (doc.method, split - doc.paid),
                (second, -split),
                ("Payables", -debt),
            )
    else:
        counter = {
            "opening": "Opening equity",
            "increase": "Stock variance",
            "decrease": "Stock variance",
            "transfer": "In transit",
        }[kind]
        value = cost if kind in INBOUND else -cost
        journal(doc, ("Inventory", value), (counter, -value))
    doc.save()
    return doc


def record_payment(sale, doc, split=0, second=None):
    if doc.paid:
        sale.payments.create(
            amount=doc.paid - split, method=METHOD[doc.method], payment_date=doc.created
        )
        if split:
            sale.payments.create(
                amount=split, method=METHOD[second], payment_date=doc.created
            )
    else:
        sale.update_status()


@transaction.atomic
def accept(branch, user, pk):
    source = branch.incoming.select_for_update().get(
        pk=pk, received=None, kind="transfer"
    )
    doc = Document.objects.create(
        branch=branch, user=user, original=source, kind="receipt", total=source.total
    )
    for line in source.lines.all():
        old = line.batch
        bp = (
            branch.branch_products.select_for_update()
            .filter(product=old.product.product, is_active=True)
            .first()
        )
        require(bp, "Enable the product at this branch first.")
        batch = receive(
            bp,
            line.quantity,
            line.cost,
            old.selling_price,
            old.expiry,
            [],
            timezone.localdate(),
        )
        for code in line.serials.split():
            require(
                Device.objects.filter(batch=old, imei=code, available=False).update(
                    batch=batch, available=True
                ),
                "Device cannot be received.",
            )
        doc.lines.create(
            batch=batch,
            quantity=line.quantity,
            amount=line.amount,
            cost=line.cost,
            serials=line.serials,
            description=line.description,
        )
        sync_stock(bp)
    source.received = timezone.now()
    source.save(update_fields=["received"])
    journal(doc, ("Inventory", doc.total), ("Branch clearing", -doc.total))
    released = Document.objects.create(
        branch=source.branch,
        user=user,
        kind="released",
        original=source,
        total=doc.total,
    )
    journal(released, ("Branch clearing", doc.total), ("In transit", -doc.total))
    log(branch, user, f"Received transfer #{pk}")
    return doc


@transaction.atomic
def cashbook(branch, user, settings, kind, data):
    doc = new_document(branch, user, kind, data, settings)
    value = doc.total = doc.paid = data["amount"]
    if kind in ("collection", "settlement"):
        original = data.get("original")
        if original:
            original = branch.document_set.select_for_update().get(
                pk=original.pk, party=doc.party
            )
            require(original.balance >= value, "Payment exceeds outstanding amount.")
            doc.original = original
            if original.sale:
                record_payment(original.sale, doc)
        else:
            require(
                doc.party.branch_id == branch.pk,
                "Collect opening balances in their original branch.",
            )
            used = (
                doc.party.documents.filter(kind=kind, original=None).aggregate(
                    n=Sum("paid")
                )["n"]
                or 0
            )
            require(
                value <= doc.party.opening - used,
                "Select an invoice or check the opening balance.",
            )
        debit, credit = (
            (doc.method, "Receivables")
            if kind == "collection"
            else ("Payables", doc.method)
        )
    elif kind == "expense":
        doc.note = (data["category"] + " · " + doc.note)[:250]
        debit, credit = "Expense · " + data["category"], doc.method
    elif kind == "journal":
        doc.note = (data["debit"] + " / " + data["credit"] + " · " + doc.note)[:250]
        debit, credit = data["debit"], data["credit"]
    else:
        doc.note = ("To " + data["target"] + " · " + doc.note)[:250]
        debit, credit = data["target"], doc.method
    require(debit != credit, "Choose different accounts.")
    journal(doc, (debit, value), (credit, -value))
    doc.save()
    return doc


@transaction.atomic
def return_order(branch, user, settings, pk, method):
    original = branch.document_set.select_for_update().get(
        pk=pk, kind__in=["sale", "purchase"]
    )
    require(not original.related.filter(kind="return").exists(), "Already returned.")
    outstanding = original.balance
    require(
        0 <= outstanding <= original.total,
        "Reconcile the payment history before returning.",
    )
    require(
        sum(i.amount for i in original.lines.all()) == original.total,
        "Check original line totals.",
    )
    doc = new_document(branch, user, "return", {"method": method}, settings)
    doc.original = original
    doc.party = original.party
    doc.total = original.total
    doc.paid = original.total - outstanding
    sale = original.kind == "sale"
    cost = 0
    for line in original.lines.all():
        batch = branch.batches.select_for_update().get(pk=line.batch_id)
        if sale:
            batch.adjustment += line.quantity
            batch.save(update_fields=["adjustment"])
            Device.objects.filter(batch=batch, imei__in=line.serials.split()).update(
                available=True
            )
        else:
            consume(doc, batch, line.quantity, line.serials.split(), None, None)
        sync_stock(batch.product)
        line.pk = None
        line.document = doc
        line.save()
        cost += line.cost
    doc.save()
    if sale:
        journal(
            doc,
            ("Sales", doc.total),
            (method, -doc.paid),
            ("Receivables", -outstanding),
            ("Inventory", cost),
            ("Cost of sales", -cost),
        )
    else:
        journal(
            doc,
            (method, doc.paid),
            ("Payables", outstanding),
            ("Inventory", -doc.total),
        )
    log(branch, user, f"Returned {original}")
    return doc
