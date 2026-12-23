# DotSales

A multi-branch Django workspace for inventory, retail and wholesale sales, purchasing, and financial records. The application runs online by default. The separate offline cash register is opt-in.

## Local setup

Use Python 3.10 and uv. Run these commands at the project root. The setup creates a private development configuration only if there is no existing environment file.

```bash
uv sync --locked
if [ ! -e .env ] && [ ! -e dotsales/.env ]; then
  (umask 077; uv run python -c 'from pathlib import Path; import secrets; print(Path(".env.example").read_text().replace("replace-with-a-private-random-value", secrets.token_urlsafe(64)))' > .env)
fi
uv run python manage.py migrate
uv run python manage.py BaseCAuthSetup
uv run python manage.py create_owner "Example Company" owner@example.com
uv run python manage.py runserver localhost:8000
```

Use your own company name and email for a new business. Existing businesses can skip `create_owner`. At [localhost:8000](http://localhost:8000/), sign in with the owner password and create the first branch. There is no default administrator password. A Django superuser is separate from a company owner.

### Passkeys

Use the same host for enrollment and sign-in. Select **Manage passkeys → Add**, leave **Passwordless** enabled and follow the browser prompts. Store the recovery codes privately. If asked to verify an email address first, use **Verify email**. In development email appears in the server console. Configure an actual email backend before inviting users or sending invoices. Public signup is closed. Owners add staff under **Administration → User accounts**.

Use HTTPS outside local development. Set `LOCAL_PASSKEY=False` and `DEBUG=False` in production. The compatibility JWT login and refresh endpoints reject users who have enrolled MFA.

## First transaction

1. Create branches, assign users, and choose shared or independent balances under **System settings**. Configure shift requirements and optional shift summary email here.
2. In **Products & variants**, create one record per sellable variant. For example, use the same phone name for 128 GB and 256 GB with different barcodes and prices. Select the available branches. A pack size of 12 means two purchase packs bring in 24 base units. Purchase cost is per base unit.
3. Enter existing quantities under **Opening stock**. For new deliveries, create a supplier and use **New purchase**. Enter one 15-digit IMEI per tracked unit. Transfers require confirmation under **Incoming transfers** at the destination.
4. Use **New sale** for manual entry or a keyboard-style scanner. Select a customer for credit and enter one or two payment amounts. Owners can override price floors. Collect later payments at the originating branch. From the receipt, print, download the PDF or send it to the recorded address. Returns reverse the whole order, refund payments and cancel remaining debt.
5. Review **Outstanding invoices** for overdue balances. Payment reminders are sent manually from an invoice. Use **My shift** to reconcile counted cash with posted cash movements.

## Accounting and upgrades

The ledger uses double-entry postings in whole UGX. Journal entries support opening funds, capital, liabilities and adjustments. Stock and party controls are posted from their business workflows. Use **Trial balance**, **Profit & loss**, **Balance sheet** and **Cash flow** to review balances. Reports are operational records and do not implement tax filing or bank feeds.

Back up an existing database and rehearse on a copy. Migration `operations.0003` imports legacy batches, sales and payments without receiving stock twice. Existing batch costs are treated as opening inventory against equity. Old sales without a known cashier display **Legacy**. Reconcile outstanding **Unassigned legacy sale** customers, missing batch references, historical costs and opening funds before relying on reports. Prices changed before the upgrade cannot be reconstructed from missing history. Do not re-enter imported opening stock.

## Optional offline cash register

Set `OFFLINE_CHECKOUT=True` and restart. Sign in, select a branch and open **Offline cash register** in a browser with service workers, IndexedDB, Web Locks and Web Crypto. Set a separate local passphrase while online. Wait for synchronization before disconnecting. Only the public register shell and its assets enter the service-worker cache. The stock snapshot and queued sales use encrypted browser storage.

The register covers walk-in cash sales, barcode and IMEI entry, change and provisional printing. Credit, noncash payments, purchasing, reports and administration require the online workspace. Sync in the original account, branch and shift before closing. Posting uses server time and records the device time in the note. Conflicts remain pending for review. Reconcile them before marking them resolved. Lost passphrases or cleared site data can permanently lose unsynced receipts. Lock the register when leaving the device.

## Structure and verification

- `dotsales/settingsc/` holds modular settings. `dotsales/registrar.py` and `operations/views/` register the workspace routes.
- `operations/services.py` handles postings and stock movements alongside the existing inventory, payment and user models.
- `templates/cotton/` and `templates/components/` contain reusable layouts and controls. `static/src/` holds CSS and JavaScript with no frontend build step.

```bash
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py test
uv run python manage.py collectstatic --noinput
```

For deployment, supply a private `SECRET_KEY`, `DATABASE_URL` for PostgreSQL, `ALLOWED_HOSTS` and email configuration. Configure `TRUST_PROXY` only behind a trusted proxy that replaces the forwarded protocol header. Enable `HTTPS_REDIRECT` and configure HSTS after verifying HTTPS for the intended domains. Run `uv run python manage.py check --deploy` with production settings. The Docker entrypoint applies migrations, collects static files, synchronizes default groups and starts Gunicorn on port 8000.
