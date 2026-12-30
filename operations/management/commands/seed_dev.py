from datetime import timedelta
from decimal import Decimal
from getpass import getpass

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from accounts.c_auth.models import CGroup
from accounts.companies.models import Company
from accounts.users.models import User, UserProfile
from operations.management_actions import close_shift
from operations.models import Label, Party, Price, Settings, Shift
from operations.services import cashbook, trade


class Command(BaseCommand):
    help = "Populate an empty local dotsales_dev database with example stores."

    @transaction.atomic
    def handle(self, **options):
        db = connection.settings_dict
        if not (
            settings.DEBUG
            and connection.vendor == "postgresql"
            and db["NAME"] == "dotsales_dev"
            and not db["HOST"]
        ):
            raise CommandError(
                "Use the local dotsales_dev PostgreSQL socket with DEBUG enabled."
            )
        if Company.objects.exists() or User.objects.exists():
            raise CommandError("Existing companies or users found. No records changed.")
        password = getpass("Development user password: ")
        if not password:
            raise CommandError("Provide a development password.")

        company = Company.objects.create(name="Lakeview Electronics")
        stores = [
            company.branches.create(name=name, location=location)
            for name, location in [
                ("Kampala", "Kampala Road"),
                ("Jinja", "Main Street"),
            ]
        ]
        config = Settings.objects.create(company=company)
        now = timezone.now()
        today = timezone.localdate()

        def staff(login, first, groups, branches):
            user = User.objects.create_user(
                f"{login}@terekaonline.test",
                password,
                company=company,
                is_company_admin=login == "owner",
            )
            UserProfile.objects.create(user=user, first_name=first, last_name="Demo")
            user.accessible_branches.set(branches)
            user.c_groups.set([CGroup.objects.get(name=name) for name in groups])
            EmailAddress.objects.create(
                user=user, email=user.email, primary=True, verified=True
            )
            return user

        owner = staff("owner", "Alex", [], stores)
        clerk = staff(
            "stock", "Daniel", ["stock_management", "product_management"], stores
        )
        finance = staff("finance", "Grace", ["finance_management"], stores)
        cashiers = [
            staff("sales", "Sarah", ["sales"], stores[:1]),
            staff("jinja", "Paul", ["sales"], stores[1:]),
        ]
        for kind, names in {
            "categories": ["Phones", "Accessories", "Supplies"],
            "units": ["Piece", "Bottle"],
            "groups": ["Galaxy", "Charging", "Audio"],
            "causes": ["Damaged packaging"],
            "expenses": ["Delivery"],
            "types": ["Morning", "Evening"],
        }.items():
            for name in names:
                Label.objects.create(company=company, kind=kind, name=name)

        specs = [
            ("Galaxy A16", "128 GB", 420000, 550000, 8),
            ("Galaxy A16", "256 GB", 550000, 710000, 6),
            ("USB-C cable", "1 metre", 7000, 15000, 64),
            ("USB-C charger", "25 W", 25000, 45000, 40),
            ("Wireless earbuds", "Black", 38000, 65000, 32),
            ("Phone stand", "Silver", 12000, 20000, 2),
            ("Screen cleaner", "100 ml", 3500, 8000, 12),
            ("Screen cleaner", "50 ml", 2000, 5000, 4),
        ]
        products = []
        for i, (name, variant, cost, price, qty) in enumerate(specs):
            products.append(
                company.products.create(
                    name=name,
                    variant=variant,
                    product_code=f"LV-{i + 1:03}",
                    barcode=str(200000000001 + i),
                    unit_price=price,
                    category="Phones"
                    if i < 2
                    else "Accessories"
                    if i < 6
                    else "Supplies",
                    group="Galaxy"
                    if i < 2
                    else "Charging"
                    if i < 4
                    else "Audio"
                    if i == 4
                    else "",
                    unit="Bottle" if i >= 6 else "Piece",
                    pack_size=8 if i == 2 else 1,
                    wholesale=price * 9 // 10,
                    retail_floor=price * 8 // 10,
                    wholesale_floor=cost,
                    minimum_stock=3,
                    track_imei=i < 2,
                    track_expiry=i >= 6,
                )
            )

        for index, branch in enumerate(stores):
            seller = cashiers[index]
            supplier = Party.objects.create(
                branch=branch,
                supplier=True,
                name=["Summit Imports", "River Wholesale"][index],
                terms_days=30,
            )
            customer = Party.objects.create(
                branch=branch,
                name=["Acacia Office", "Nile Services"][index],
                email=f"customer{index}@example.test",
                credit_limit=2000000,
                terms_days=7,
            )
            Price.objects.create(product=products[4], party=customer, amount=60000)
            for account, value in [("Cash", 500000), ("Bank", 15000000)]:
                cashbook(
                    branch,
                    finance,
                    config,
                    "journal",
                    dict(
                        amount=value,
                        debit=account,
                        credit="Opening equity",
                        note="Opening funds",
                        created=now - timedelta(days=91),
                    ),
                )
            rows = []
            for i, product in enumerate(products):
                bp = branch.branch_products.create(product=product)
                cost, qty = specs[i][-2:]
                codes = (
                    " ".join(f"35000000{index}{i}{n:05}" for n in range(qty))
                    if i < 2
                    else ""
                )
                rows.append(
                    dict(
                        product=bp,
                        price=cost,
                        quantity=Decimal(qty),
                        serials=codes,
                        expiry=today + timedelta(days=12 if i == 6 else -3)
                        if i >= 6
                        else None,
                    )
                )
            trade(
                branch,
                clerk,
                config,
                "opening",
                {"created": now - timedelta(days=85)},
                rows[5:],
            )
            purchase = trade(
                branch,
                clerk,
                config,
                "purchase",
                dict(
                    party=supplier,
                    paid=6000000,
                    method="Bank",
                    reference=f"INV-100{index}",
                    created=now - timedelta(days=25),
                ),
                rows[:5],
            )
            cashbook(
                branch,
                finance,
                config,
                "settlement",
                dict(
                    party=supplier,
                    original=purchase,
                    method="Bank",
                    amount=500000,
                    created=now - timedelta(days=18),
                ),
            )
            batches = [line.batch for line in purchase.lines.order_by("pk")]

            def item(i, qty=1):
                return dict(
                    batch=batches[i],
                    quantity=Decimal(qty),
                    serials=rows[i]["serials"].split()[0] if i < 2 else "",
                )

            for day in range(14, 0, -1):
                count = 1 + (day + index) % 3
                trade(
                    branch,
                    seller,
                    config,
                    "sale",
                    dict(
                        paid=count * 15000 + 45000,
                        method=["Bank", "Cash", "Mobile money"][day % 3],
                        created=now - timedelta(days=day),
                    ),
                    [item(2, count), item(3)],
                )
            credit = trade(
                branch,
                seller,
                config,
                "sale",
                dict(
                    party=customer,
                    method="Cash",
                    paid=150000,
                    created=now - timedelta(days=12),
                ),
                [item(0)],
            )
            cashbook(
                branch,
                seller,
                config,
                "collection",
                dict(
                    party=customer,
                    original=credit,
                    method="Mobile money",
                    amount=100000,
                    created=now - timedelta(days=5),
                ),
            )
            cashbook(
                branch,
                finance,
                config,
                "expense",
                dict(category="Delivery", amount=25000, method="Cash"),
            )
            shift = Shift.objects.create(
                branch=branch,
                user=seller,
                day=today.strftime("%A"),
                kind="Morning",
                opening=100000,
            )
            trade(
                branch,
                seller,
                config,
                "sale",
                dict(
                    method="Cash",
                    paid=50000,
                    split=10000,
                    second_method="Mobile money",
                    party=customer,
                ),
                [item(4)],
            )
            close_shift(shift, 150000, config)
            trade(
                branch,
                owner,
                config,
                "sale",
                dict(method="Bank", paid=0, wholesale=True, party=customer),
                [item(3, 2)],
            )
            if index == 1:
                trade(
                    branch,
                    clerk,
                    config,
                    "transfer",
                    dict(destination=stores[0]),
                    [item(2, 5)],
                )
        self.stdout.write(self.style.SUCCESS("Seeded Lakeview Electronics."))
