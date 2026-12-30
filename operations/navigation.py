from .forms import LABELS

SECTIONS = {
    "Workspace": {
        "overview": "Overview",
        "sale": "New sale",
        "sales": "Sale history",
        "purchase": "New purchase",
        "purchases": "Purchase history",
        "returns": "Returns",
    },
    "Inventory": {
        "stock": "Stock levels",
        "batches": "Stock batches",
        "low": "Minimum stock",
        "idle": "Unsold stock",
        "expiring": "Expiring stock",
        "expired": "Expired stock",
        "devices": "IMEI register",
        "transfer": "Transfer stock",
        "incoming": "Incoming transfers",
        "increase": "Stock increase",
        "decrease": "Stock decrease",
        "causes": LABELS["causes"],
        "opening": "Opening stock",
    },
    "Catalog": {
        "products": "Products & variants",
        "prices": "Customer pricing",
        **{k: LABELS[k] for k in ("units", "categories", "groups")},
        "merge-products": "Merge products",
    },
    "Trade parties": {
        "customers": "Customers",
        "receivables": "Customer balances",
        "collection": "Collect payment",
        "suppliers": "Suppliers",
        "payables": "Supplier balances",
        "settlement": "Pay supplier",
        "merge-customers": "Merge customers",
    },
    "Accounts": {
        "ledger": "General ledger",
        "funds": "Move funds",
        "expense": "Record expense",
        "expenses": LABELS["expenses"],
        "journal": "Journal entry",
        "reports": "Trial balance",
        "income": "Profit & loss",
        "position": "Balance sheet",
        "cashflow": "Cash flow",
        "performance": "Sales by product",
        "sellers": "Sales by staff",
        "debts": "Outstanding invoices",
        "comparison": "Branch comparison",
    },
    "Administration": {
        "shifts": "My shift",
        "days": "Shift days",
        "types": "Shift types",
        "staff": "User accounts",
        "roles": "User groups",
        "branches": "Branches",
        "log": "Activity log",
        "settings": "System settings",
    },
}
TITLES = {k: v for group in SECTIONS.values() for k, v in group.items()}
SECTION_ICONS = {
    "Workspace": "layout-dashboard",
    "Inventory": "package",
    "Catalog": "tags",
    "Trade parties": "users",
    "Accounts": "wallet",
    "Administration": "settings",
}


def access(user):
    if user.is_company_admin:
        return set(TITLES)
    allowed = {"overview", "shifts"}
    if user.has_perm("sales.add_sale"):
        allowed.update(["sale", "sales", "customers", "collection", "receivables"])
    if user.has_perm("stock.view_stockbatch"):
        allowed.update(
            ["stock", "batches", "low", "idle", "expiring", "expired", "devices"]
        )
    if user.has_perm("stock.add_stockbatch"):
        allowed.update(
            [
                "transfer",
                "incoming",
                "increase",
                "decrease",
                "purchase",
                "purchases",
                "suppliers",
                "opening",
                "causes",
            ]
        )
    if user.has_perm("products.add_product"):
        allowed.update(["products", "units", "categories", "groups", "prices"])
    if user.has_perm("sales.analyze_profit"):
        allowed.update(SECTIONS["Accounts"])
        allowed.update(
            [
                "sales",
                "purchases",
                "customers",
                "suppliers",
                "receivables",
                "payables",
                "collection",
                "settlement",
                "returns",
            ]
        )
    for role in user.workspace_roles.filter(company=user.company):
        allowed.update(set(role.pages) & assignable())
    return allowed


def assignable():
    return set(TITLES) - {
        "staff",
        "roles",
        "branches",
        "settings",
        "merge-products",
        "merge-customers",
    }


def navigation(allowed):
    return [
        (name, SECTION_ICONS[name], {k: v for k, v in pages.items() if k in allowed})
        for name, pages in SECTIONS.items()
        if allowed.intersection(pages)
    ]
