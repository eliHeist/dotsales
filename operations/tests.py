import json
import re
from datetime import timedelta
from decimal import Decimal
from importlib import import_module
from unittest.mock import patch
from uuid import uuid4

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.apps import apps
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.companies.models import Company
from accounts.users.models import User

from . import forms as f
from . import services as s
from .management_actions import close_shift
from .models import Device, Document, Party, Posting, Price, Settings, Shift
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

    @override_settings(OFFLINE_CHECKOUT=True)
    def test_brand_and_lucide_icons_across_layouts(self):
        for route in ("home", "cash", "guide", "account_login"):
            with self.subTest(route=route):
                if route == "account_login":
                    self.client.logout()
                response = self.client.get(reverse(route))
                self.assertContains(response, "TerekaOnline")
                self.assertContains(response, 'rel="icon"')
                self.assertContains(response, "src/terekaonline.svg")
                html = response.content.decode()
                icons = set(re.findall(r'<use href="#(lucide-[\w-]+)"', html))
                self.assertTrue(icons)
                symbols = set(re.findall(r'<symbol id="(lucide-[\w-]+)"', html))
                self.assertFalse(icons - symbols, icons - symbols)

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
        data = {
            "branch_id": self.a.pk,
            "method": "Cash",
            "paid": 500000,
            "submission": str(uuid4()),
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
        with override_settings(OFFLINE_CHECKOUT=False):
            self.assertEqual(self.client.get("/cash/").status_code, 404)

    def test_pending_sales_are_rechecked(self):
        with override_settings(OFFLINE_CHECKOUT=True):
            snapshot = self.client.get("/cash/sync/").json()
            txn = dict(
                id=str(uuid4()),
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
            txn["id"] = str(uuid4())
            self.assertEqual(sync().status_code, 409)
            txn["items"][0].update(serials=self.codes[1], price=100)
            self.assertEqual(sync().status_code, 409)
            txn["items"][0]["price"] = 500000
            self.client.get(f"/?branch={self.b.pk}")
            self.assertEqual(sync().status_code, 409)
            self.assertEqual(self.a.sales.count(), 1)

    def test_offline_shell_contains_no_private_data(self):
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

    def test_inactive_branch_receipt_requires_switch_before_actions(self):
        self.supplier.email = "supplier@example.test"
        self.supplier.save()
        url = reverse("receipt", args=[self.purchase.pk])
        response = self.client.get(url, {"branch": self.b.pk})
        self.assertContains(response, f"?branch={self.a.pk}")
        self.assertNotContains(response, "Email invoice")
        self.assertNotContains(response, "Return entire order")
        self.assertEqual(self.client.post(url, {"send": "invoice"}).status_code, 403)
        self.assertContains(
            self.client.get(url, {"branch": self.a.pk}), "Email invoice"
        )

    @override_settings(
        EMAIL_BACKEND="dotsales.dakdot.DakDotEmailBackend",
        DAKDOT_API_KEY="test-key",
        DAKDOT_FROM_EMAIL="TerekaOnline <billing@example.test>",
    )
    @patch("dotsales.dakdot.requests.request")
    def test_dakdot_itemized_invoice_and_pdf_download(self, request):
        self.supplier.email = "supplier@example.test"
        self.supplier.save()
        url = reverse("receipt", args=[self.purchase.pk])
        message_id = str(uuid4())
        request.return_value.status_code = 202
        request.return_value.json.return_value = {"id": message_id, "status": "queued"}
        response = self.client.post(
            url, {"send": "invoice", "to": "other@example.test"}, follow=True
        )
        self.assertContains(response, "submitted for delivery")
        data = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(data["to"], [self.supplier.email])
        self.assertIn(self.phone.name, data["text"])
        self.assertIn("Outstanding UGX 1,000,000", data["text"])
        self.assertNotIn("attachments", data)
        self.assertTrue(self.a.event_set.filter(detail__contains=message_id).exists())
        pdf = self.client.get(url, {"pdf": "1"})
        self.assertEqual(pdf.content[:4], b"%PDF")
        self.assertIn(f"terekaonline-{self.purchase.pk}.pdf", pdf["Content-Disposition"])
        request.return_value.status_code = 403
        with self.assertLogs("dotsales.dakdot"):
            response = self.client.post(url, {"send": "invoice"}, follow=True)
        self.assertContains(response, "Email submission unconfirmed")

    def test_sale_catalog_scopes_customer_prices_to_branch(self):
        Price.objects.create(product=self.phone, party=self.customer, amount=440000)
        _, catalog = f.item_form(self.a, "sale", self.settings)
        self.assertEqual(catalog[self.batch.pk]["special"], {self.customer.pk: 440000})
        self.settings.shared_balances = False
        _, catalog = f.item_form(self.a, "sale", self.settings)
        self.assertEqual(catalog[self.batch.pk]["special"], {})
        _, catalog = f.item_form(self.b, "sale", self.settings)
        self.assertNotIn(self.batch.pk, catalog)
        self.assertEqual(self.batch.get_balance(), 10)

    def test_search_and_sort_controls_preserve_scope_and_page_size(self):
        response = self.client.get(
            "/work/purchases/",
            {
                "q": "Distributor",
                "scope": "all",
                "sort": "-5",
                "size": "10",
            },
        )
        self.assertContains(response, 'name="size" value="10"', count=2)
        self.assertContains(response, 'name="sort" value="-5"', count=2)
        self.assertContains(response, 'aria-sort="descending"')
        self.assertContains(response, 'name="q" value="Distributor"')
        self.assertContains(response, 'name="scope" value="all"')


class AccountTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            f"{uuid4().hex}@example.test", "temporary-test-pass"
        )

    def sign_in(self):
        response = self.client.post(
            reverse("account_login"),
            {
                "login": self.user.email,
                "password": "temporary-test-pass",
            },
        )
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_public_help_and_sign_in_options(self):
        guide = self.client.get(reverse("guide"))
        self.assertContains(guide, "Set up a passkey")
        self.assertContains(guide, "Make a sale")
        login = self.client.get(reverse("account_login"), {"next": "/work/shifts/"})
        self.assertContains(login, 'name="next" value="/work/shifts/"', count=2)
        self.assertContains(login, reverse("account_reset_password"))
        self.assertContains(login, reverse("mfa_login_webauthn"))
        options = self.client.get(
            reverse("mfa_login_webauthn"), HTTP_ACCEPT="application/json"
        )
        self.assertTrue(options.json()["request_options"]["publicKey"]["challenge"])

    def test_protected_account_does_not_offer_blocked_email_action(self):
        self.sign_in()
        Authenticator.objects.create(
            user=self.user, type=Authenticator.Type.TOTP, data={}
        )
        page = self.client.get(reverse("account_email"))
        self.assertNotContains(page, 'name="action_add"')
        self.assertContains(page, "two-step verification is on")

    def test_email_verification_and_passkey_enrollment_options(self):
        from django.core import mail

        self.sign_in()
        address = EmailAddress.objects.get(user=self.user)
        self.assertFalse(address.verified)
        keys = self.client.get(reverse("mfa_list_webauthn"))
        self.assertContains(keys, "Verify your email")
        self.assertNotContains(keys, "Add passkey")
        self.assertRedirects(
            self.client.get(reverse("mfa_add_webauthn")), reverse("mfa_index")
        )
        self.client.post(
            reverse("account_email"), {"email": address.email, "action_send": ""}
        )
        self.assertEqual(mail.outbox[0].to, [address.email])
        self.assertTrue(mail.outbox[0].subject.startswith("[TerekaOnline] "))
        self.assertIn("TerekaOnline", mail.outbox[0].body)
        link = next(
            line
            for line in mail.outbox[0].body.splitlines()
            if "confirm-email/" in line
        )
        self.client.post(link.strip())
        address.refresh_from_db()
        self.assertTrue(address.verified)
        page = self.client.get(reverse("mfa_add_webauthn"))
        self.assertContains(page, 'id="mfa_webauthn_add"')
        self.assertTrue(page.context["form"]["passwordless"].value())
        options = page.context["js_data"]["creation_options"]["publicKey"]
        self.assertEqual(options["rp"]["name"], "TerekaOnline")
        self.assertEqual(options["user"]["name"], self.user.email)

    @override_settings(
        EMAIL_BACKEND="dotsales.dakdot.DakDotEmailBackend",
        DAKDOT_API_KEY="test-key",
        DAKDOT_FROM_EMAIL="TerekaOnline <account@example.test>",
    )
    @patch("dotsales.dakdot.requests.request")
    def test_dakdot_password_reset_and_verification_errors(self, request):
        request.return_value.status_code = 202
        request.return_value.json.return_value = {
            "id": str(uuid4()),
            "status": "queued",
        }
        reset = reverse("account_reset_password")
        data = {"email": self.user.email}
        response = self.client.post(reset, data, follow=True)
        self.assertContains(response, "Check your email")
        payload = json.loads(request.call_args.kwargs["data"])
        self.assertEqual(payload["to"], [self.user.email])
        self.assertIn("/accounts/password/reset/key/", payload["text"])
        request.return_value.status_code = 401
        with self.assertLogs("dotsales.dakdot"):
            response = self.client.post(reset, data, follow=True)
        self.assertContains(response, "Check your email")
        self.sign_in()
        with self.assertLogs("dotsales.dakdot"):
            response = self.client.post(
                reverse("account_email"),
                {**data, "action_send": ""},
                follow=True,
            )
        self.assertContains(response, "Could not send verification")
