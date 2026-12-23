from datetime import timedelta
from decimal import Decimal
from importlib import import_module

from django.apps import apps
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.companies.models import Company
from accounts.users.models import User

from . import services as s
from .management_actions import close_shift
from .models import Device, Document, Party, Posting, Settings, Shift
from .navigation import TITLES


class OnlineSalesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="Test store")
        cls.a = cls.company.branches.create(name="A")
        cls.b = cls.company.branches.create(name="B")
        cls.owner = User.objects.create(
            email="owner@example.test", company=cls.company, is_company_admin=True
        )
        cls.settings = Settings.objects.create(company=cls.company)
        cls.phone = cls.company.products.create(
            name="Phone", variant="128 GB", unit_price=500000, track_imei=True
        )
        cls.product = cls.a.branch_products.create(product=cls.phone)
        cls.b.branch_products.create(product=cls.phone)
        cls.supplier = Party.objects.create(
            name="Distributor", supplier=True, branch=cls.a
        )
        cls.customer = Party.objects.create(name="Customer", branch=cls.b)
        cls.codes = [str(100000000000000 + i) for i in range(10)]
        cls.purchase = s.trade(
            cls.a,
            cls.owner,
            cls.settings,
            "purchase",
            dict(party=cls.supplier, method="Bank", paid=3000000),
            [
                dict(
                    product=cls.product,
                    price=400000,
                    quantity=Decimal(10),
                    serials=" ".join(cls.codes),
                )
            ],
        )
        cls.batch = cls.purchase.lines.get().batch

    def setUp(self):
        self.client.force_login(self.owner)

    def row(self, i=0):
        return dict(batch=self.batch, quantity=Decimal(1), serials=self.codes[i])

    def test_purchase_transfer_sale_and_collection(self):
        self.assertEqual(s.balance(self.supplier), 1000000)
        transfer = s.trade(
            self.a,
            self.owner,
            self.settings,
            "transfer",
            dict(destination=self.b),
            [
                dict(
                    batch=self.batch,
                    quantity=Decimal(3),
                    serials=" ".join(self.codes[:3]),
                )
            ],
        )
        receipt = s.accept(self.b, self.owner, transfer.pk)
        with self.assertRaises(Document.DoesNotExist):
            s.accept(self.b, self.owner, transfer.pk)
        batch = receipt.lines.get().batch
        sale = s.trade(
            self.b,
            self.owner,
            self.settings,
            "sale",
            dict(party=self.customer, method="Cash", paid=300000),
            [dict(batch=batch, quantity=Decimal(1), serials=self.codes[0])],
        )
        self.assertEqual(sale.sale.projected_profit, 100000)
        self.assertEqual(s.balance(self.customer), 200000)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.get_balance(), 7)
        self.assertEqual(batch.get_balance(), 2)
        s.cashbook(
            self.b,
            self.owner,
            self.settings,
            "collection",
            dict(
                party=self.customer, original=sale, method="Mobile money", amount=200000
            ),
        )
        self.assertEqual(s.balance(self.customer), 0)
        self.assertEqual(sale.balance, 0)
        self.assertEqual(Posting.objects.aggregate(n=Sum("amount"))["n"], 0)
        self.assertEqual(
            self.client.get(reverse("receipt", args=[sale.pk]) + "?pdf=1").content[:4],
            b"%PDF",
        )

    def test_duplicate_device_rolls_back_all_lines(self):
        with self.assertRaises(ValidationError):
            s.trade(
                self.a,
                self.owner,
                self.settings,
                "sale",
                dict(paid=1000000, method="Cash"),
                [self.row(), self.row()],
            )
        self.assertEqual(Device.objects.filter(available=True).count(), 10)
        self.assertFalse(self.a.sales.exists())

    def test_credit_limit_and_expiry(self):
        self.customer.credit_limit = 10
        self.customer.save()
        with self.assertRaisesMessage(ValidationError, "Credit limit"):
            s.trade(
                self.a,
                self.owner,
                self.settings,
                "sale",
                dict(party=self.customer, paid=0, method="Cash"),
                [self.row()],
            )
        self.batch.expiry = timezone.localdate() - timedelta(days=1)
        self.batch.save()
        with self.assertRaisesMessage(ValidationError, "Expired"):
            s.trade(
                self.a,
                self.owner,
                self.settings,
                "sale",
                dict(paid=500000, method="Cash"),
                [self.row()],
            )

    def test_return_and_duplicate_return(self):
        sale = s.trade(
            self.a,
            self.owner,
            self.settings,
            "sale",
            dict(paid=600000, method="Cash"),
            [self.row()],
        )
        self.assertEqual(sale.paid, 500000)
        s.return_order(self.a, self.owner, self.settings, sale.pk, "Cash")
        with self.assertRaises(ValidationError):
            s.return_order(self.a, self.owner, self.settings, sale.pk, "Cash")
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.get_balance(), 10)

    def test_sales_form_and_price_history(self):
        result = self.client.post(
            "/work/sale/",
            {
                "branch_id": self.a.pk,
                "method": "Cash",
                "paid": 600000,
                "form-TOTAL_FORMS": 1,
                "form-INITIAL_FORMS": 0,
                "form-0-batch": self.batch.pk,
                "form-0-quantity": 1,
                "form-0-serials": self.codes[1],
                "form-0-price": 540000,
            },
        )
        self.assertEqual(result.status_code, 302)
        self.batch.selling_price = 600000
        self.batch.save()
        self.assertEqual(self.a.sales.get().total_amount, 540000)

    def test_staff_isolation(self):
        staff = User.objects.create(email="cashier@example.test", company=self.company)
        staff.accessible_branches.add(self.b)
        staff.user_permissions.add(
            Permission.objects.get(codename="add_sale", content_type__app_label="sales")
        )
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/work/sale/").status_code, 200)
        self.assertEqual(self.client.get(f"/?branch={self.a.pk}").status_code, 403)
        self.assertEqual(
            self.client.get(reverse("receipt", args=[self.purchase.pk])).status_code,
            404,
        )
        self.assertEqual(self.client.get("/work/ledger/").status_code, 403)
        self.assertEqual(self.client.get("/work/staff/").status_code, 403)

    def test_shift_variance(self):
        shift = Shift.objects.create(
            branch=self.a, user=self.owner, opening=100000, kind="Day", day="Monday"
        )
        s.trade(
            self.a,
            self.owner,
            self.settings,
            "sale",
            dict(paid=600000, method="Cash"),
            [self.row()],
        )
        s.cashbook(
            self.a,
            self.owner,
            self.settings,
            "expense",
            dict(category="Rent", amount=10000, method="Cash"),
        )
        close_shift(shift, 580000, self.settings)
        self.assertEqual(shift.expected, 590000)

    def test_migrate_old_sale(self):
        sale = self.a.sales.create()
        sale.items.create(product=self.product, stock_batch=self.batch, quantity=1)
        sale.payments.create(amount=100000, method="CASH", payment_date=timezone.now())
        migrate = import_module(
            "operations.migrations.0003_legacy_history"
        ).import_history
        migrate(apps, None)
        migrate(apps, None)
        self.assertEqual(Document.objects.get(sale=sale).balance, 400000)
        self.assertEqual(sale.items.count(), 1)

    def test_workspace_pages_and_excel(self):
        for key in TITLES:
            with self.subTest(page=key):
                response = self.client.get(reverse("workspace", args=[key]) + "?add=1")
                self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/work/ledger/?export=1").content[:2], b"PK")

    def test_authentication(self):
        self.client.logout()
        self.assertRedirects(self.client.get("/"), "/accounts/login/?next=/")
        self.assertContains(self.client.get("/accounts/login/"), "passkey_login")
        self.assertNotContains(self.client.get("/accounts/signup/"), 'name="password1"')

    def test_partial_credit_return(self):
        sale = s.trade(
            self.a,
            self.owner,
            self.settings,
            "sale",
            dict(party=self.customer, paid=100000, method="Cash"),
            [self.row()],
        )
        self.assertEqual(s.balance(self.customer), 400000)
        refund = s.return_order(self.a, self.owner, self.settings, sale.pk, "Cash")
        self.assertEqual(refund.paid, 100000)
        self.assertEqual(s.balance(self.customer), 0)
        self.assertEqual(
            Posting.objects.filter(account="Receivables").aggregate(n=Sum("amount"))[
                "n"
            ],
            0,
        )

    def test_idempotent_checkout(self):
        import uuid

        data = {
            "branch_id": self.a.pk,
            "method": "Cash",
            "paid": 500000,
            "submission": str(uuid.uuid4()),
            "form-TOTAL_FORMS": 1,
            "form-INITIAL_FORMS": 0,
            "form-0-batch": self.batch.pk,
            "form-0-quantity": 1,
            "form-0-serials": self.codes[1],
            "form-0-price": 500000,
        }
        first = self.client.post("/work/sale/", data)
        second = self.client.post("/work/sale/", data)
        self.assertEqual(first.url, second.url)
        self.assertEqual(self.a.sales.count(), 1)

    def test_custom_role_scoped_to_company(self):
        from .models import Role

        role = Role.objects.create(
            company=self.company, name="Inventory clerk", pages=["devices", "staff"]
        )
        staff = User.objects.create(
            email="inventory@example.test", company=self.company
        )
        staff.accessible_branches.add(self.a)
        role.members.add(staff)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/work/devices/").status_code, 200)
        self.assertEqual(self.client.get("/work/staff/").status_code, 403)
        self.assertEqual(self.client.get("/work/sale/").status_code, 403)

    def test_overdue_reminder_uses_registered_recipient(self):
        from django.core import mail

        self.customer.email = "customer@example.test"
        self.customer.save()
        doc = s.trade(
            self.a,
            self.owner,
            self.settings,
            "sale",
            dict(party=self.customer, method="Cash", paid=0),
            [self.row()],
        )
        response = self.client.post(
            reverse("receipt", args=[doc.pk]), {"send": "reminder"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(mail.outbox[0].to, [self.customer.email])
        self.assertEqual(len(mail.outbox[0].attachments), 1)

    def test_api_auth_and_refresh(self):
        import json

        self.owner.set_password("temporary-test-pass")
        self.owner.save()
        response = self.client.post(
            "/api/auth/token/pair",
            data=json.dumps(
                {"email": self.owner.email, "password": "temporary-test-pass"}
            ),
            content_type="application/json",
        )
        self.assertIn("access", response.json())
        refresh = self.client.post("/api/auth/token/refresh")
        self.assertIn("access", refresh.json())
        self.assertEqual(self.client.post("/api/auth/token/blacklist").status_code, 200)

    def test_split_payment(self):
        sale = s.trade(
            self.a,
            self.owner,
            self.settings,
            "sale",
            dict(method="Bank", paid=100000, second_method="Cash", split=400000),
            [self.row()],
        )
        self.assertEqual(sale.sale.payments.count(), 2)
        self.assertEqual(sale.sale.amount_paid, 500000)
        self.assertEqual(sale.entries.get(account="Cash").amount, 400000)
        self.assertEqual(sale.balance, 0)

    def test_offline_disabled(self):
        from django.test import override_settings

        with override_settings(OFFLINE_CHECKOUT=False):
            self.assertEqual(self.client.get("/cash/").status_code, 404)

    def test_pending_sales_are_rechecked(self):
        import uuid

        from django.test import override_settings

        with override_settings(OFFLINE_CHECKOUT=True):
            snapshot = self.client.get("/cash/sync/").json()
            txn = dict(
                id=str(uuid.uuid4()),
                owner=snapshot["owner"],
                time=timezone.now().isoformat(),
                paid=500000,
                shift=None,
                items=[
                    dict(
                        batch=self.batch.pk, price=500000, qty=1, serials=self.codes[0]
                    )
                ],
            )

            def sync():
                return self.client.post(
                    "/cash/sync/", data=txn, content_type="application/json"
                )

            one = sync()
            self.assertEqual(one.status_code, 200)
            self.assertEqual(one.json(), sync().json())
            self.assertEqual(self.a.sales.count(), 1)
            txn["id"] = str(uuid.uuid4())
            self.assertEqual(sync().status_code, 409)
            txn["items"][0].update(serials=self.codes[1], price=100)
            self.assertEqual(sync().status_code, 409)
            txn["items"][0]["price"] = 500000
            self.client.get(f"/?branch={self.b.pk}")
            self.assertEqual(sync().status_code, 409)
            self.assertEqual(self.a.sales.count(), 1)

    def test_offline_shell_contains_no_private_data(self):
        from django.test import override_settings

        with override_settings(OFFLINE_CHECKOUT=True):
            shell = self.client.get("/cash/")
            self.assertNotContains(shell, self.owner.email)
            self.assertNotContains(shell, self.company.name)
            self.assertNotContains(shell, self.codes[0])
            self.assertNotContains(self.client.get("/cash/sw.js"), "/cash/sync/")
            self.client.logout()
            self.assertEqual(self.client.get("/cash/sync/").status_code, 403)

    def test_create_variant_and_convert_purchase_packs(self):
        response = self.client.post(
            "/work/products/",
            {
                "name": "Phone",
                "unit_price": 700000,
                "variant": "256 GB",
                "pack_size": 2,
                "unit": "Piece",
                "barcode": "256000",
                "minimum_stock": 2,
                "wholesale": 650000,
                "retail_floor": 620000,
                "wholesale_floor": 610000,
                "active": "on",
                "branch_id": self.a.pk,
                "branches": [self.a.pk],
            },
        )
        self.assertEqual(response.status_code, 302)
        variant = self.company.products.get(variant="256 GB")
        bp = variant.branch_products.get()
        self.assertEqual(bp.branch, self.a)
        response = self.client.post(
            "/work/purchase/",
            {
                "branch_id": self.a.pk,
                "party": self.supplier.pk,
                "form-TOTAL_FORMS": 1,
                "form-INITIAL_FORMS": 0,
                "form-0-product": bp.pk,
                "form-0-quantity": 3,
                "form-0-packs": "on",
                "form-0-price": 400000,
                "paid": 0,
                "method": "Cash",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(bp.batches.get().quantity, 6)
        self.assertEqual(self.batch.get_balance(), 10)
