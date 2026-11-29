# Локальная разработка

## Требования

- Windows 10/11, PowerShell.
- Node.js 20+ и npm.
- Python 3.12+ (проект backend проверяется на поддерживаемой Django версии).
- Docker Desktop с Compose для PostgreSQL 16.
- Для Tauri: Rust stable, Microsoft C++ Build Tools, WebView2 Runtime.

## База данных

Из корня репозитория:

```powershell
Copy-Item .env.example .env
# Отредактировать .env: задать секреты и пароль базы
docker compose up -d postgres
docker compose ps
```

## Backend

Из корня репозитория:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py runserver
```

Проверки backend: `pytest` (или `python manage.py test`). Создать администратора: `python manage.py createsuperuser`.

## Frontend

В отдельном терминале:

```powershell
cd frontend
npm install
npm run dev
```

`npm run build` проверяет production-сборку, `npm run lint` запускает ESLint.
Для Playwright: `npx playwright install chromium`, затем `npm run test:e2e`.

Из корня репозитория `.\scripts\check.ps1` запускает frontend build/lint, Playwright smoke-тесты и проверки Django. Для этого нужны зависимости каждого приложения и Chromium для Playwright.

## Desktop

После установки Rust и сборки frontend:

```powershell
cd frontend
npm install
npm run build
cd ..\desktop
cargo tauri dev
```

Для установщика: `cargo tauri build`. Команда предполагает установленный Tauri CLI и настроенную Windows-среду; подписание установщика и публикация обновлений настраиваются отдельно.

Для клиентского installer с адресом серверного компьютера используйте `.\scripts\build-desktop.ps1 -ApiBaseUrl "https://YOUR_LAN_BIND_IP"`. Скрипт требует HTTPS и RFC1918 IPv4; IP попадает только в build-time frontend config.

## LAN backend

Локальный серверный Compose и настройка доверенного HTTPS CA описаны в [DEPLOYMENT.md](./DEPLOYMENT.md). PostgreSQL и backend не публикуются напрямую в LAN; HTTPS edge связан с LAN IP, указанным в корневом `.env`.

## API

- `GET /api/v1/health/` — readiness/health probe.
- `POST /api/v1/auth/token/` и `POST /api/v1/auth/token/refresh/` — JWT; выдача/обновление токена требует активного членства StorePCShop.
- `GET /api/v1/me/` — профиль текущего сотрудника и роль.
- `GET /api/v1/business/current/` — Business текущего сотрудника.
- `/api/v1/employees/` — управление членствами сотрудников только для ADMIN; `DELETE` деактивирует членство.
- `/api/v1/customers/`, `/organizations/`, `/contacts/`, `/opportunities/`, `/activities/` — CRM-записи, ограниченные текущим Business.
- `/api/v1/categories/`, `/products/`, `/suppliers/` — каталог; продукт удаляется архивированием, изображения задаются HTTPS URL.
- `/api/v1/warehouses/` — просмотр склада; `/stock-movements/` — чтение и создание складских движений, остаток рассчитывается по движениям.
- `/api/v1/orders/` — создание/просмотр продаж; `POST /api/v1/orders/{id}/payments/` регистрирует частичную оплату. Для создания продажи и оплаты обязателен заголовок `Idempotency-Key`.
- `/api/v1/financial-transactions/`, `/api/v1/warranties/`, `/api/v1/repairs/`, `/api/v1/audit-logs/`, `/api/v1/notifications/` — финансы, сервис, журнал аудита и уведомления с backend-проверкой ролей.
- `GET /api/v1/dashboard/` и `GET /api/v1/reports/sales/` — фактические показатели и отчёт по оплатам.
- Django Admin остаётся доступен отдельно через `/admin/`.

Быстрые тесты `python -m pytest -q` используют `config.test_settings` с SQLite in-memory. Для PostgreSQL-проверки используйте `python -m pytest --ds=config.settings -q`; Django создаёт отдельную БД с префиксом `test_`, поэтому роль PostgreSQL должна иметь право создавать тестовые базы. Не запускайте тесты на явно заданной рабочей БД.

В свежей базе после миграций создайте первую учётную запись через `python manage.py bootstrap_store_admin`; команда интерактивная, проверяет пароль, назначает роль ADMIN в StorePCShop и откажется работать, если активный ADMIN уже есть. Для текущей базы с существующим административным членством она не нужна.

После изменения схемы проверяйте миграции командой `python manage.py makemigrations --check --dry-run`; `python manage.py migrate --check` проверяет наличие неприменённых миграций. Не применяйте миграции к общей базе без просмотра плана и проверки резервного копирования.

Для локального frontend Vite проксирует `/api` на `http://localhost:8000`.
