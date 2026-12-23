from django.db import models


class Product(models.Model):
    company = models.ForeignKey(
        "companies.Company", on_delete=models.CASCADE, related_name="products"
    )
    name = models.CharField(max_length=100)
    product_code = models.CharField(max_length=50, null=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=0)

    variant = models.CharField(
        max_length=100, blank=True, help_text="For example, 128 GB · Blue"
    )
    category = models.CharField(max_length=80, blank=True)
    group = models.CharField(max_length=80, blank=True)
    unit = models.CharField(max_length=40, default="Piece")
    pack_size = models.PositiveIntegerField(
        default=1, help_text="Base units per purchase pack"
    )
    barcode = models.CharField(max_length=100, blank=True)
    minimum_stock = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    wholesale = models.PositiveBigIntegerField(default=0)
    retail_floor = models.PositiveBigIntegerField(default=0)
    wholesale_floor = models.PositiveBigIntegerField(default=0)
    track_imei = models.BooleanField(default=False)
    track_expiry = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["company", "barcode"],
                condition=~models.Q(barcode=""),
                name="unique_business_barcode",
            ),
        ]
        verbose_name_plural = "Products"
        # unique_together = ("company", "product_code")

    def __str__(self):
        return " · ".join(filter(None, [self.name, self.variant, self.product_code]))
