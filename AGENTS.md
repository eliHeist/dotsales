# Repository Guidelines

## Project Structure

- `dotsales/` contains Django settings and root URLs. Register new apps and URL namespaces in `dotsales/appsConfig.py`.
- `accounts/` manages authentication, users, companies, and branches. `app/company/` and `app/branches/` contain dashboard views and page templates.
- `inventory/` owns products, stock batches, and sales. `finances/payments/` records payments. Register Django Ninja controllers in `api/api.py`.
- Keep shared templates in `dotsales/templates/` and reusable Cotton components in its `cotton/` directory. Django looks for local static assets in `dotsales/assets/static/`.

## Local Development

Use Python 3.10 and run commands from the repository root. Create a local `.env` using the variables read by `dotsales/settings.py`. Set `DATABASE_URL` to a development database. Keep credentials out of Git.

- `uv sync --locked` installs dependencies from `uv.lock`.
- `uv run python manage.py check` checks Django configuration.
- `uv run python manage.py migrate` applies database migrations.
- `uv run python manage.py BaseCAuthSetup` synchronizes default authentication groups after migration.
- `uv run python manage.py runserver` starts the development server.
- `docker build -t dotsales .` builds the deployment image using `requirements.txt`. Keep it aligned with dependency changes.

## Coding Style

Use four spaces for Python indentation, PascalCase for classes, and snake_case for functions and variables. Follow existing model filenames such as `models/StockBatch.py`. No formatter or linter is configured.

Scope queries to the current company and branch. Use `Decimal` for monetary calculations and keep related sale, item, and payment writes inside `transaction.atomic()`.

## Testing

Add Django `TestCase` classes in each app’s `tests.py`. Name methods `test_<behavior>`, such as `test_partial_payment_reduces_balance`. Cover branch isolation and stock balances when changing sales logic. No minimum coverage is configured.

Run `uv run python manage.py test` for the full suite or append `inventory.sales` to target sales tests.

## Commits and Pull Requests

Follow the short, descriptive subjects in Git history, such as `fix branch create link`. Keep each commit focused. In pull requests, describe the behavior change, link relevant issues, list checks run, and include screenshots for visible changes. Flag migrations and new environment variables.
