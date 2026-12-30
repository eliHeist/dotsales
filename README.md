# TerekaOnline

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

## Authentication and help

Open **Help and documentation** from the menu or [read the in-app guide](http://localhost:8000/help/). Sign-in help is public so a locked-out user can read it. Workspace data and account settings still require sign-in.

### Accounts and passwords

- Only owners can create staff under **Administration → User accounts**. Choose an initial password and assign branches and groups. Share the initial credentials privately. Creating an account does not send an invitation.
- Sign in with email and password. Open your initial in the header to change your password, manage email addresses, open account security or sign out. Use **Forgot password?** to request a reset email. A reset does not remove a second factor.
- Owners and staff created outside django-allauth get an unverified address at sign-in if they have no address record. Under **Email**, send a link to each unverified address and confirm it from the inbox. On the default development console backend, open the link printed by the local server. Use a real mail backend for deployment.

### Passkeys and two-step verification

1. Use one site address for registration and sign-in. For local testing use `http://localhost:8000`, `DEBUG=True`, `LOCAL_PASSKEY=True` and only `localhost,127.0.0.1` in `ALLOWED_HOSTS`. For deployment serve the public domain over HTTPS and set `LOCAL_PASSKEY=False` and `DEBUG=False`. Configure the trusted proxy settings below if TLS terminates at a proxy.
2. Open **Account security → Manage passkeys → Add passkey**. Verify your email and re-enter your password if prompted. Name the device, leave **Allow sign-in without a password** checked and choose **Create passkey**. Approve with a device PIN or biometrics. Unchecking the option registers a key for the second step after a password.
3. Save recovery codes privately, separate from the device. Register a second key or an authenticator app as a backup. Each recovery code replaces the second step once. Generating new codes invalidates the old set.
4. Sign out and choose **Sign in with a passkey**. The password path now asks for a second step. After a cancelled prompt you can retry or use another configured method. If every method is lost, contact the administrator.

The [django-allauth MFA configuration](https://docs.allauth.org/en/latest/mfa/configuration.html) drives registration, challenges and recovery. The compatibility JWT login and refresh endpoints reject users who have enrolled MFA.

## Transactional email with DakDot

The default development backend prints mail to the console. Keep that console private because reset and verification links grant access. For [DakDot Mail](https://mail.dakdot.com/llms.txt), ask the service administrator for an application key and an address on a verified domain assigned to that application. Set the following variables in server secrets or the private `.env`, replace the placeholders and restart Django. Replace the existing `EMAIL_BACKEND` entry and leave `USE_RESEND` disabled.

```dotenv
EMAIL_BACKEND=dotsales.dakdot.DakDotEmailBackend
DAKDOT_URL=https://mail.dakdot.com
DAKDOT_API_KEY=replace-with-application-key
DAKDOT_FROM_EMAIL=TerekaOnline <receipts@example.org>
```

This routes account verification, password recovery, invoices, payment reminders and configured shift summaries through the same backend. Keep the key out of browser code, logs and Git. Other Django backends and the existing Resend switch remain available.

- **Verify setup.** Check the public site URL and HTTPS proxy settings. Use a controlled staff inbox to request a verification link or password reset. Confirm that the email arrives and that the link returns to the intended site. In development, the default console backend sends nothing externally.
- **Invoices.** Store a customer or supplier email and use **Email invoice** on the original branch’s receipt. **Send reminder** appears for unpaid sales. DakDot does not accept attachments, so the email contains the line items, total, payments and balance. **Download PDF** remains available in the workspace. Attachment-capable backends also receive the PDF.
- **Delivery.** The server records accepted message IDs and status through the `dotsales.dakdot` logger. For invoices and reminders, the branch activity log includes the ID. Use the following command with that UUID to query the provider without displaying recipients or the body.

```bash
uv run python manage.py dakdot_status MESSAGE_UUID
```

`pending`, `queued` and `processing` are in progress. `sent` means the sending provider accepted the message. Inbox delivery can still fail. For `failed` or `unknown`, or if submission timed out, have the service administrator check the outcome before resending. Each submission makes at most three attempts with the same payload and idempotency key on transient failures. Clicking send again starts a separate submission. Check the application key on HTTP 401, the assigned sender domain on 403 and the message format or size on 400, 422 or 413. The [API schema](https://mail.dakdot.com/openapi.json) lists all constraints.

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
