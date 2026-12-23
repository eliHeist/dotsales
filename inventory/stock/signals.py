from decimal import Decimal

from django.db.models import F
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from inventory.products.models import BranchProduct

from .models import StockBatch


@receiver(pre_save, sender=StockBatch)
def original_quantity(sender, instance, raw, **kwargs):
    if not raw and instance.pk:
        instance.old_quantity = sender.objects.values_list("quantity", flat=True).get(
            pk=instance.pk
        )


@receiver(post_save, sender=StockBatch)
def update_stock(sender, instance, created, raw, update_fields, **kwargs):
    if raw or (update_fields and "quantity" not in update_fields):
        return
    previous = 0 if created else instance.old_quantity
    delta = Decimal(str(instance.quantity)) - previous
    if delta:
        BranchProduct.objects.filter(pk=instance.product_id).update(
            stock=F("stock") + delta
        )
