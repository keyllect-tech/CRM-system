# CRM backend

Django REST Framework API foundation. PostgreSQL is the only runtime database; the application settings intentionally have no SQLite fallback. Pytest uses an explicit in-memory SQLite test configuration to run API-level tests where PostgreSQL is unavailable; this does not change runtime or production settings.

## Requirements

- Python 3.10+
- PostgreSQL 14+
- Dependencies from `requirements.txt`

## Configuration and startup

Copy `backend\.env.example` to the repository root as `.env` and set a unique `DJANGO_SECRET_KEY` and PostgreSQL credentials. Settings load the repository-root `.env` at startup without overriding variables already set in the process environment. The parser supports `KEY=VALUE`, optional `export KEY=VALUE`, quoted values, and full-line or inline comments; it is not a full shell interpreter. Production deployments should inject secrets through their process manager instead of relying on a checked-in file.

```powershell
Copy-Item .\backend\.env.example .\.env
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

For production, keep debug disabled, provide a random `DJANGO_SECRET_KEY` of at least 50 characters through the deployment environment, configure allowed hosts/origins, and terminate TLS at a trusted proxy. Startup rejects weak production secrets. Secure cookies, HTTPS redirect, and HSTS are enabled by default when debug is disabled; set `SECURE_SSL_REDIRECT=false` only when TLS termination is handled upstream.

## API

- `GET /api/v1/health/` — public application and PostgreSQL health.
- `GET /api/v1/test/` — public API availability check.
- `POST /api/v1/auth/token/` and `POST /api/v1/auth/token/refresh/` — SimpleJWT tokens.
- Authenticated CRUD: `/api/v1/customers/`, `/organizations/`, `/contacts/`, `/opportunities/`, `/activities/`.
- Django admin: `/admin/`.

CRM records are scoped to their owner. Core CRM entities are customers, organizations, contacts, sales opportunities, and activities. Retail orders link to a customer; opportunities retain their separate organization/contact relationships.

## Retail domain foundation

The modular data model also includes:

- **Inventory:** categories, suppliers, products, warehouses, and stock movement records. Stock balances are derived from movements rather than stored redundantly.
- **Commerce:** orders and order items, with order totals derived from item price snapshots.
- **Finance:** payments and expenses are detail records linked one-to-one to a financial transaction ledger record, avoiding duplicate amounts.
- **Service:** warranties tied to sold order items and repair requests.
- **Operations:** user notifications, audit entries, and idempotency-aware integration events.

Roles and per-model permissions use Django's built-in `Group` and `Permission` relations; there is no parallel role/permission schema. Retail domain models are registered in Django admin. Migrations are provided for all apps.

The five exposed CRUD viewsets require Django model permissions (`view`, `add`, `change`, and `delete`); assign them to staff via Django groups. Each queryset is scoped to the record owner. This is per-user isolation, not shared organization-level access. Retail domain models do not yet have REST endpoints.

## Checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
pytest
```

`pytest` uses the isolated test-only configuration in `config/test_settings.py`; it does not prove a PostgreSQL connection. Use the `GET /api/v1/health/` probe or connect a local PostgreSQL instance before running migrations in a real development environment.
