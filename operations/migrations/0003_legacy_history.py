"""Bring legacy receipts into reports without replaying any inventory movements."""
from datetime import datetime, time

from django.db import migrations
from django.utils import timezone


def imported_at(day):
    return timezone.make_aware(datetime.combine(day, time(12)))


def import_history(apps,schema_editor):
    Document=apps.get_model("operations","Document")
    Posting=apps.get_model("operations","Posting")
    Party=apps.get_model("operations","Party")
    Sale=apps.get_model("sales","Sale")
    Batch=apps.get_model("stock","StockBatch")
    methods={"CASH":"Cash","MOBILE_MONEY":"Mobile money","BANK":"Bank"}

    def record(doc,entries):
        for name,value in entries:
            if value:
                Posting.objects.create(document=doc,account=name,amount=value)

    for b in Batch.objects.filter(lines__isnull=True,active=True).select_related("product__product").iterator():
        cost=int(b.cost or 0)
        doc=Document.objects.create(kind="opening",branch_id=b.branch_id,created=imported_at(b.date),
            reference=f"Legacy batch {b.pk}",total=cost)
        doc.lines.create(batch=b,description=b.product.product.name,quantity=b.quantity,amount=cost,cost=cost)
        record(doc,[("Inventory",cost),("Opening equity",-cost)])

    for sale in Sale.objects.filter(document__isnull=True).iterator():
        doc=Document.objects.create(sale=sale,kind="sale",branch_id=sale.branch_id,
            reference=f"Legacy sale {sale.pk}",created=imported_at(sale.date),due=sale.due_date)
        cost=0
        for item in sale.items.select_related("stock_batch","product__product"):
            batch=item.stock_batch
            if not batch or batch.branch_id!=sale.branch_id:
                doc.note+=" Review unlinked item #"+str(item.pk)
                continue
            price=item.unit_price if item.unit_price is not None else (batch.selling_price or 0)
            unit_cost=int((batch.cost or 0)/batch.quantity) if batch.quantity else 0
            amount=int(item.quantity*price)
            value=int(item.quantity*unit_cost)
            if min(amount,value)<0:
                doc.note+=" Review negative item #"+str(item.pk)
                continue
            item.unit_price=price
            item.unit_cost=unit_cost
            item.save(update_fields=["unit_price","unit_cost"])
            doc.lines.create(batch=batch,description=item.product.product.name,quantity=item.quantity,
                             amount=amount,cost=value)
            doc.total+=amount
            cost+=value
        record(doc,[("Sales",-doc.total),("Receivables",doc.total),("Cost of sales",cost),("Inventory",-cost)])
        paid=0
        for p in sale.payments.all():
            method=methods.get(p.method,"Cash")
            payment=Document.objects.create(branch_id=sale.branch_id,kind="collection",original=doc,
                method=method,total=p.amount,paid=p.amount,created=p.payment_date,reference=f"Legacy payment {p.pk}")
            record(payment,[(method,p.amount),("Receivables",-p.amount)])
            paid+=p.amount
        if doc.total!=paid:
            doc.party=Party.objects.create(branch_id=sale.branch_id,name=f"Unassigned legacy sale {sale.pk}")
            doc.related.update(party=doc.party)
        doc.save()


class Migration(migrations.Migration):
    dependencies=[
        ("operations","0002_alter_document_user"),
        ("products","0005_product_active_product_barcode_product_category_and_more"),
        ("payments","0002_alter_payment_amount"),
    ]
    operations=[migrations.RunPython(import_history,migrations.RunPython.noop)]
