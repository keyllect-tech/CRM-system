# StorePCShop CRM

Основа CRM/ERP для магазина компьютерной техники StorePCShop.uz. Репозиторий разделяет веб-клиент, REST API и Windows-приложение Tauri; состояние и бизнес-данные хранятся на общем backend, локальная база данных в desktop-клиенте не используется.

## Компоненты

- `frontend/` — React, TypeScript, Vite, Tailwind CSS, shadcn/ui-подход, React Router, TanStack Query, React Hook Form, Zod, Recharts, Lucide.
- `backend/` — Django REST Framework, PostgreSQL, JWT, модульная структура API.
- `desktop/` — Tauri 2 shell, загружающий собранный веб-клиент.
- `docs/` — архитектура, схема данных, разработка и развёртывание.

Подготовка к облачному production-развёртыванию на Koyeb и Managed PostgreSQL описана в [docs/KOYEB_DEPLOYMENT.md](docs/KOYEB_DEPLOYMENT.md). План переноса БД и backup/restore — в [docs/DATABASE_MIGRATION.md](docs/DATABASE_MIGRATION.md) и [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md).
Изолированный запуск Django против Koyeb staging PostgreSQL описан в [docs/STAGING.md](docs/STAGING.md).

## Быстрый локальный запуск (Windows PowerShell)

Требуются Node.js 20+, Python 3.12+ и Docker Desktop с Compose. Для клиентских Tauri сборок также нужны Rust stable, Microsoft C++ Build Tools и WebView2 Runtime.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Задайте уникальные POSTGRES_PASSWORD и DJANGO_SECRET_KEY в .env
# Для только локальной разработки оставьте LAN_BIND_IP=127.0.0.1
docker compose up -d postgres

cd frontend
npm install
npm run dev
```

Для локальной разработки Django запускается отдельно:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Веб-клиент: <http://localhost:5173>, API: <http://localhost:8000/api/v1/>. Для LAN-сервера и Tauri-клиентов следуйте [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): там включены HTTPS, ограничение публикации портов и обязательное доверие локальному CA.

Для production Koyeb задайте `DATABASE_URL` как Secret в панели. Production-сборка desktop задаёт публичный HTTPS API URL через `scripts/build-desktop.ps1 -ApiBaseUrl`; адрес не должен быть localhost.

## Проверки и текущее состояние

```powershell
cd frontend
npm run build
npm run lint
```

Backend-тесты и доступность PostgreSQL зависят от установленного Python-окружения и запущенного Docker Desktop. См. [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) перед использованием вне локальной разработки.

## Текущий статус MVP

Реализованы backend API и рабочие экраны для сотрудников/RBAC, клиентов и контрагентов, каталога и категорий, движений склада, продаж с оплатами, расходов, гарантий и ремонта, отчётов, уведомлений и аудита. Dashboard получает показатели через API; frontend показывает доступные разделы по роли, а backend повторно проверяет полномочия.

Ограничения до эксплуатации:

- Новые аддитивные миграции каталога, продаж и оплат ещё не применены к рабочей базе. Проверьте план и резервную копию перед отдельным согласованным развёртыванием.
- Изображения каталога пока задаются HTTPS URL; загрузки файлов нет. Приёмка товара не связана с отдельной сущностью закупки.
- Витрина магазина подключается к каталогу CRM через отдельный публичный API. В production витрина пока не переключена. Параметры предпросмотра приведены ниже.

### Каталог сайта StorePCShop

1. В тестовой среде примените миграции CRM и включите `STOREFRONT_CATALOG_ENABLED=true`. В `CORS_ALLOWED_ORIGINS` перечислите точные адреса, с которых будет открыт предпросмотр.
2. Для существующего каталога сначала запустите `python manage.py import_storefront_catalog --categories categories-cache.json --products products-cache.json` на отдельной базе. После проверки исходных файлов добавьте `--apply`. Повторный запуск пропускает уже импортированные товары. Остатки из файлов не переносятся в складской учёт.
3. В настройках сборки сайта задайте `NEXT_PUBLIC_CRM_CATALOG_URL` полным URL `/api/v1/storefront/catalog/` этой CRM. На странице сайта `/crm-catalog` видны активные товары с отмеченным в CRM полем «Показывать на сайте». После сохранения изменений обновите страницу предпросмотра.
4. Перед переключением основного каталога сопоставьте идентификаторы товаров и настройте приём заказов. Предпросмотр `/crm-catalog` работает отдельно от действующих страниц каталога, корзины и заказа.
- Полноценная offline-очередь, автоматическое обновление и сборка/подписание Windows installer не настроены.
- Перед production требуются отдельные настройки безопасности, резервное копирование, мониторинг, TLS и проверка рабочего процесса на тестовой копии данных.

Проверки, запускаемые в этой разработческой среде: backend — тесты проверяются на SQLite и изолированной PostgreSQL test-БД; frontend lint/build проходят; Playwright проверяет auth, сотрудников и фильтры каталога. Сборка Tauri требует Windows MSVC Build Tools и `link.exe`.
