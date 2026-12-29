import uuid
from decimal import Decimal

from django import forms
from django.forms import modelform_factory
from django.utils import timezone

from accounts.c_auth.models import CGroup
from accounts.companies.models import Branch
from inventory.products.models import Product

from .models import Label, Party, Price, Role, Settings
from .services import FUNDS, INBOUND

LABELS = {
    "units": "Measurement units",
    "categories": "Product categories",
    "groups": "Product groups",
    "causes": "Adjustment causes",
    "expenses": "Expense categories",
    "days": "Shift days",
    "types": "Shift types",
}
MONEY = ["collection", "settlement", "expense", "funds", "journal"]
ACCOUNTS = FUNDS + [
    "Opening equity",
    "Capital",
    "Retained earnings",
    "Loans",
    "Equipment",
    "Depreciation",
    "Other income",
    "Other expenses",
    "Taxes",
    "Drawings",
]
BranchForm = modelform_factory(Branch, exclude=["company"])


PriceForm = modelform_factory(Price, fields=["party", "product", "amount"])


def choice(items, **kwargs):
    return forms.ChoiceField(choices=[(v, v) for v in items], **kwargs)


def labels(company, kind, defaults=()):
    return sorted(
        set(defaults)
        | set(
            Label.objects.filter(company=company, kind=kind).values_list(
                "name", flat=True
            )
        )
    )


def select(queryset, **kwargs):
    return forms.ModelChoiceField(queryset=queryset, **kwargs)


class PartyForm(forms.ModelForm):
    class Meta:
        model = Party
        exclude = ["branch", "supplier", "active"]

    terms_days = forms.IntegerField(min_value=0, max_value=3650, initial=30)
    opening = forms.IntegerField(
        min_value=0, max_value=999999999999, initial=0, label="Opening balance"
    )


class SettingsForm(forms.ModelForm):
    class Meta:
        model = Settings
        exclude = ["company"]

    expiry_days = forms.IntegerField(min_value=0, max_value=3650)
    unsold_days = forms.IntegerField(min_value=0, max_value=3650)


class RoleForm(forms.ModelForm):
    pages = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = Role
        fields = ["name", "pages"]


class StaffForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(
        widget=forms.PasswordInput, required=False, help_text="Required for a new user"
    )
    active = forms.BooleanField(required=False, initial=True)

    def __init__(self, company, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["branches"] = forms.ModelMultipleChoiceField(
            queryset=company.branches.all(), widget=forms.CheckboxSelectMultiple
        )
        self.fields["roles"] = forms.ModelMultipleChoiceField(
            queryset=CGroup.objects.exclude(name="user_management"),
            widget=forms.CheckboxSelectMultiple,
            required=False,
        )
        self.fields["custom"] = forms.ModelMultipleChoiceField(
            queryset=Role.objects.filter(company=company),
            label="Business roles",
            widget=forms.CheckboxSelectMultiple,
            required=False,
        )


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        exclude = ["company"]

    def __init__(self, company, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field, kind, defaults in [
            ("unit", "units", ["Piece", "Kg", "Litre"]),
            ("category", "categories", []),
            ("group", "groups", []),
        ]:
            values = labels(company, kind, defaults)
            self.fields[field].widget = forms.TextInput(attrs={"list": kind})
            self.fields[field].suggestions = values
        self.fields["branches"] = forms.ModelMultipleChoiceField(
            queryset=company.branches.all(),
            required=False,
            widget=forms.CheckboxSelectMultiple,
            help_text="Leave empty for all current branches.",
        )
        self.fields["product_code"].required = False
        self.fields["unit_price"].label = "Retail price"
        for field in ("unit_price", "minimum_stock", "pack_size"):
            self.fields[field].min_value = 0

    def clean(self):
        d = super().clean()
        if self.errors:
            return d
        if (
            d["wholesale"] > 9999999999
            or d["retail_floor"] > 9999999999
            or d["wholesale_floor"] > 9999999999
        ):
            raise forms.ValidationError("Maximum price is UGX 9,999,999,999.")
        if d["unit_price"] < d["retail_floor"] or d["wholesale"] < d["wholesale_floor"]:
            raise forms.ValidationError("Set a price at or above its minimum.")
        if not d["pack_size"] or d["minimum_stock"] < 0 or d["unit_price"] <= 0:
            raise forms.ValidationError(
                "Check pack size, minimum quantity and retail price."
            )
        if (
            self.instance.pk
            and self.instance.branch_products.filter(batches__isnull=False).exists()
            and set(self.changed_data) & {"track_expiry", "track_imei", "unit"}
        ):
            raise forms.ValidationError(
                "Create a new variant to change tracking or units after receiving stock."
            )
        return d


def parties(branch, settings, supplier):
    qs = Party.objects.filter(
        branch__company=branch.company, supplier=supplier, active=True
    )
    return qs if settings.shared_balances else qs.filter(branch=branch)


def form_for(kind, branch, settings, branches, data=None):
    company = branch.company
    f = forms.Form(data)
    fields = f.fields
    amount = lambda **kw: forms.IntegerField(min_value=1, max_value=9999999999, **kw)
    if kind in LABELS:
        fields["name"] = forms.CharField(max_length=80)
        return f
    if kind == "shifts":
        fields["day"] = choice(
            labels(company, "days", [timezone.localdate().strftime("%A")])
        )
        fields["kind"] = choice(labels(company, "types", ["Day", "Evening"]))
        fields["opening"] = forms.IntegerField(min_value=0, label="Opening cash")
        return f
    fields["submission"] = forms.UUIDField(
        initial=uuid.uuid4, widget=forms.HiddenInput, required=False
    )
    if kind in ("sale", "purchase", "collection", "settlement"):
        supplier = kind in ("purchase", "settlement")
        fields["party"] = select(
            parties(branch, settings, supplier),
            required=kind != "sale",
            label="Supplier" if supplier else "Customer",
            empty_label="Walk-in" if kind == "sale" else "Select",
        )
    if kind in ("collection", "settlement"):
        docs = (
            branch.document_set.filter(
                kind="sale" if kind == "collection" else "purchase", party__isnull=False
            )
            .select_related("party")
            .prefetch_related("related")
        )
        fields["original"] = select(
            docs.filter(pk__in=[d.pk for d in docs if d.balance > 0]),
            required=False,
            empty_label="Opening balance",
            label="Invoice",
        )
        fields["original"].label_from_instance = lambda d: (
            f"{d} · {d.party} · {d.balance:,} due"
        )
    if kind == "transfer":
        fields["destination"] = select(branches.exclude(pk=branch.pk))
    if kind in ("increase", "decrease"):
        fields["note"] = choice(
            labels(
                company, "causes", ["Count correction", "Damage", "Loss", "Expired"]
            ),
            label="Reason",
        )
    if kind == "sale":
        fields["wholesale"] = forms.BooleanField(required=False)
    if kind in ("sale", "purchase"):
        fields["paid"] = forms.IntegerField(
            min_value=0, max_value=9999999999, initial=0, label="Amount tendered"
        )
        fields["split"] = forms.IntegerField(
            min_value=0,
            max_value=9999999999,
            required=False,
            label="Second payment amount",
            help_text="Optional, in addition to the first amount.",
        )
        fields["second_method"] = choice(FUNDS, required=False, label="Second account")
        fields["due"] = forms.DateField(
            required=False,
            widget=forms.DateInput(attrs={"type": "date"}),
            label="Due date override",
        )
    if kind == "expense":
        fields["category"] = choice(
            labels(company, "expenses", ["Rent", "Transport", "Utilities", "Payroll"])
        )
    if kind in MONEY:
        fields["amount"] = amount()
    if kind == "journal":
        fields["debit"] = choice(ACCOUNTS)
        fields["credit"] = choice(ACCOUNTS)
    elif kind in MONEY + ["sale", "purchase"]:
        fields["method"] = choice(FUNDS, label="Payment account")
        fields["payment_reference"] = forms.CharField(max_length=100, required=False)
    if kind == "funds":
        fields["target"] = choice(FUNDS, label="To account")
    if kind in ("sale", "purchase"):
        fields["created"] = forms.DateTimeField(
            required=False,
            widget=forms.DateTimeInput(attrs={"type": "datetime-local"}),
            label="Transaction time",
            help_text="Defaults to now. Leave blank during a shift.",
        )
    fields["reference"] = forms.CharField(
        max_length=100, required=False, label="Reference / invoice no."
    )
    if "note" not in fields:
        fields["note"] = forms.CharField(max_length=250, required=kind == "journal")
    if kind in ("sale", "purchase"):
        f.order_fields(
            [
                "submission",
                "party",
                "wholesale",
                "paid",
                "method",
                "split",
                "second_method",
            ]
        )
    return f


def item_form(branch, kind, settings):
    class Item(forms.Form):
        quantity = forms.DecimalField(
            min_value=Decimal("0.01"), max_digits=10, decimal_places=2, initial=1
        )
        serials = forms.CharField(
            required=False,
            label="IMEIs",
            widget=forms.TextInput(attrs={"placeholder": "Space separated"}),
        )

    fields = Item.base_fields
    catalog = {}
    ids = branch.branch_products.filter(
        is_active=True, product__active=True
    ).select_related("product")
    if kind in INBOUND:
        fields["product"] = select(ids)
        fields["product"].label_from_instance = lambda bp: str(bp.product)
        fields["packs"] = forms.BooleanField(required=False, label="In packs")
        fields["expiry"] = forms.DateField(
            required=False, widget=forms.DateInput(attrs={"type": "date"})
        )
        fields["price"] = forms.IntegerField(
            min_value=0, max_value=9999999999, label="Cost per base unit"
        )
        for bp in ids:
            catalog[bp.pk] = {
                "pack": bp.product.pack_size,
                "unit": bp.product.unit,
                "barcode": bp.product.barcode,
            }
        first = "product"
    else:
        batches = (
            branch.batches.filter(active=True, product__in=ids)
            .select_related("product__product")
            .prefetch_related("sales", "device_set")
        )
        prices = {}
        if kind == "sale":
            for product_id, party_id, amount in Price.objects.filter(
                product__company=branch.company,
                party__in=parties(branch, settings, False),
            ).values_list("product_id", "party_id", "amount"):
                prices.setdefault(product_id, {})[party_id] = amount
            fields["price"] = forms.IntegerField(
                min_value=1, max_value=9999999999, required=False, label="Sale price"
            )
        fields["batch"] = select(batches)
        for b in batches:
            p = b.product.product
            available = b.get_balance()
            if available <= 0:
                continue
            catalog[b.pk] = {
                "barcode": p.barcode,
                "price": int(b.selling_price or 0),
                "unit": p.unit,
                "available": str(available),
                "wholesale": p.wholesale,
                "devices": [d.imei for d in b.device_set.all() if d.available],
                "special": prices.get(p.pk, {}),
            }
        fields["batch"].queryset = batches.filter(pk__in=catalog)
        fields["batch"].label_from_instance = lambda b: (
            f"{b.product.product} · #{b.pk} · {catalog[b.pk]['available']} {b.product.product.unit}"
        )
        first = "batch"
    Item.field_order = [first, "quantity", "price", "packs", "expiry", "serials"]
    return forms.formset_factory(
        Item, extra=1, min_num=0, max_num=100, validate_max=True
    ), catalog
