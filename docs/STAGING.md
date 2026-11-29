# Отдельный Django staging для Koyeb PostgreSQL

Staging запускается с отдельным settings-модулем и отдельным файлом `backend/.env.staging`. Обычный `config.settings` продолжает читать корневой `.env` и использовать локальную базу. Staging settings намеренно не загружает корневой `.env`, получает адрес из `STAGING_DB_HOST` и требует заданные имя/роль staging-базы и SSL `require`.

## Первичная настройка

1. Установите зависимости в существующее backend-окружение, если они ещё не установлены:

   ```powershell
   Set-Location "C:\Users\user\OneDrive\Desktop\Crm-система\backend"
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

2. Откройте `backend/.env.staging` в редакторе и заполните:
   - `STAGING_DB_PASSWORD` — пароль роли `storepcshop_staging_user` из Koyeb Secrets/панели;
   - `STAGING_DJANGO_SECRET_KEY` — отдельный случайный Django secret key длиной минимум 50 символов.
   - `STAGING_DB_HOST` — hostname выделенной staging PostgreSQL из Koyeb.

   Не используйте пароль production или локальной БД. Не вставляйте секреты в команды, Git, frontend или сообщения. Settings проверяют, что hostname относится к Koyeb PostgreSQL, а имя БД, роль, порт и SSL mode соответствуют staging-конфигурации.

3. Проверьте конфигурацию и подключение. Команда выполняет только `SELECT` запросы и подтверждает имя БД, роль, порт, PostgreSQL 18 и активный TLS:

   ```powershell
   python manage.py check --settings=config.staging_settings
   python manage.py check_staging_db --settings=config.staging_settings
   ```

   Команда проверки соединения не применяет миграции и не меняет данные. Если проверка не проходит, она не печатает connection URI или пароль; проверьте доступность staging из вашей сети и значения `.env.staging`.

   TLS проверяется через `connection.connection.pgconn.ssl_in_use` (libpq/psycopg), то есть на соединении Django-клиента с заданным Koyeb endpoint. `pg_stat_ssl` также выводится для диагностики, но его `false` сам по себе не означает, что клиентский TLS выключен: managed endpoint/proxy может завершать TLS до внутреннего PostgreSQL backend. Адрес из `inet_server_addr()` может быть внутренним адресом endpoint, поэтому он не сравнивается с публичным DNS hostname. `sslmode=require` остаётся обязательным; проверка TLS не отключается и не ослабляется.

## Запуск staging API

Запускайте staging отдельно от локального сервера, на loopback и другом порту:

```powershell
python manage.py runserver 127.0.0.1:8001 --settings=config.staging_settings
```

Проверка API:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/api/v1/health/
```

Ожидаемый ответ health endpoint содержит `status: ok` и `database: ok`. Не запускайте `migrate` в рамках проверки соединения. Любое применение миграций к staging — отдельный согласованный шаг после просмотра `showmigrations` и `migrate --plan`.

## Изоляция и защита файла

- `.env.staging` покрывается корневым `.gitignore` правилом `.env.*` и backend `.dockerignore` правилами `.env*`/`**/.env*`.
- Не добавляйте исключение `.env.staging` в Git/Docker ignore.
- `config.staging_settings` читает `STAGING_DB_HOST` из staging environment и требует Koyeb PostgreSQL hostname, а также заданные database, role, port и SSL mode.
- `scripts/restore_koyeb_staging.ps1` также требует `STAGING_DB_HOST` в process environment; перед отдельным согласованным запуском задайте `$env:STAGING_DB_HOST` в текущей PowerShell-сессии значением из `.env.staging`. Скрипт не читает `.env.staging`.
- Для обычного локального запуска продолжайте использовать `python manage.py runserver` без `--settings=config.staging_settings`.
- Сетевой доступ к managed PostgreSQL должен быть ограничен допустимыми источниками в Koyeb. Не открывайте базу всем адресам.
