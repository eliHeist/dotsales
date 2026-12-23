from django.db import models
from django.utils import timezone

from accounts.companies.models import Branch, Company
from accounts.users.models import User
from inventory.products.models import Product
from inventory.sales.models import Sale
from inventory.stock.models import StockBatch


class Settings(models.Model):
    company = models.OneToOneField(Company, on_delete=models.CASCADE)
    shared_balances = models.BooleanField(default=True)
    expiry_days = models.PositiveIntegerField(default=30)
    unsold_days = models.PositiveIntegerField(default=60)
    shift_email = models.EmailField(blank=True)
    require_shift = models.BooleanField(default=False)


class Label(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    kind = models.CharField(max_length=40)
    name = models.CharField(max_length=80)

    class Meta:
        unique_together = ("company", "kind", "name")

    def __str__(self):
        return self.name


class Party(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    supplier = models.BooleanField(default=False)
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    opening = models.BigIntegerField(default=0)
    credit_limit = models.PositiveBigIntegerField(
        default=0, help_text="Zero means no limit"
    )
    terms_days = models.PositiveIntegerField(default=30)
    active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} · {self.phone or self.pk}"


class Price(models.Model):
    party = models.ForeignKey(Party, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    amount = models.PositiveBigIntegerField()

    class Meta:
        unique_together = ("party", "product")


class Shift(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    day = models.CharField(max_length=80)
    kind = models.CharField(max_length=80)
    opened = models.DateTimeField(auto_now_add=True)
    closed = models.DateTimeField(null=True)
    opening = models.PositiveBigIntegerField()
    expected = models.BigIntegerField(null=True)
    counted = models.PositiveBigIntegerField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["branch", "user"],
                condition=models.Q(closed=None),
                name="one_open_shift",
            )
        ]


class Document(models.Model):
    submission = models.UUIDField(unique=True, null=True, editable=False)
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    created = models.DateTimeField(default=timezone.now)
    user = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
    shift = models.ForeignKey(Shift, null=True, on_delete=models.PROTECT)
    kind = models.CharField(max_length=40)
    reference = models.CharField(max_length=100, blank=True)
    note = models.CharField(max_length=250, blank=True)
    party = models.ForeignKey(
        Party, null=True, related_name="documents", on_delete=models.PROTECT
    )
    sale = models.OneToOneField(Sale, null=True, on_delete=models.PROTECT)
    original = models.ForeignKey(
        "self", null=True, related_name="related", on_delete=models.PROTECT
    )
    destination = models.ForeignKey(
        Branch, null=True, related_name="incoming", on_delete=models.PROTECT
    )
    received = models.DateTimeField(null=True)
    due = models.DateField(null=True)
    wholesale = models.BooleanField(default=False)
    total = models.BigIntegerField(default=0)
    paid = models.BigIntegerField(default=0)
    tendered = models.PositiveBigIntegerField(default=0)
    method = models.CharField(max_length=80, blank=True)
    payment_reference = models.CharField(max_length=100, blank=True)

    @property
    def balance(self):
        related = list(self.related.all())
        if any(d.kind == "return" for d in related):
            return 0
        return (
            self.total
            - self.paid
            - sum(d.paid for d in related if d.kind in {"collection", "settlement"})
        )

    @property
    def returned(self):
        return any(d.kind == "return" for d in self.related.all())

    @property
    def overdue(self):
        return self.due and self.due < timezone.localdate() and self.balance > 0

    def __str__(self):
        return f"{self.kind.title()} #{self.pk}" + (
            f" · {self.reference}" if self.reference else ""
        )


class Line(models.Model):
    document = models.ForeignKey(
        Document, related_name="lines", on_delete=models.PROTECT
    )
    batch = models.ForeignKey(
        StockBatch, related_name="lines", on_delete=models.PROTECT
    )
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    amount = models.PositiveBigIntegerField()
    cost = models.PositiveBigIntegerField()
    description = models.CharField(max_length=300)
    serials = models.TextField(blank=True)


class Device(models.Model):
    company = models.ForeignKey(Company, on_delete=models.PROTECT)
    imei = models.CharField(max_length=30)
    batch = models.ForeignKey(StockBatch, on_delete=models.PROTECT)
    available = models.BooleanField(default=True)

    class Meta:
        unique_together = ("company", "imei")


class Posting(models.Model):
    document = models.ForeignKey(
        Document, related_name="entries", on_delete=models.PROTECT
    )
    account = models.CharField(max_length=100)
    amount = models.BigIntegerField(help_text="Positive debit, negative credit")


class Event(models.Model):
    branch = models.ForeignKey(Branch, on_delete=models.PROTECT)
    user = models.ForeignKey(User, on_delete=models.PROTECT)
    created = models.DateTimeField(auto_now_add=True)
    detail = models.TextField()


class Role(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    pages = models.JSONField(default=list)
    members = models.ManyToManyField(User, blank=True, related_name="workspace_roles")

    class Meta:
        unique_together = ("company", "name")

    def __str__(self):
        return self.name
