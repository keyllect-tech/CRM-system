# Развёртывание backend на Koyeb

Документ подготавливает существующий Django API к Koyeb; ресурсы, БД и production deployment здесь не создаются. Koyeb Managed PostgreSQL и приложение — отдельные ресурсы. До переноса данных используйте только новую пустую БД либо отдельную staging-БД.

## Что проверено в проекте

- Django/DRF работает как WSGI-приложение через Gunicorn; версия PostgreSQL-схемы управляется миграциями Django.
- `GET /health/` и `GET /api/v1/health/` — публичные проверки API и соединения с БД; при ошибке БД возвращают HTTP 503 без сообщения драйвера.
- JWT access/refresh rotation и blacklist включены; защищённые API требуют аутентификацию и существующий BusinessMembership/RBAC.
- Входящий TLS должен завершаться на Koyeb proxy. Django доверяет `X-Forwarded-Proto`; production-параметры включают HTTPS redirect, secure cookies и HSTS.
- CORS по умолчанию разрешает Tauri WebView origin `http://tauri.localhost`. Не добавляйте `*`; задавайте только реальные frontend origins.
- `inventory.0005`, `commerce.0006`, `finance.0005` — аддитивные, но `commerce.0003` намеренно останавливается, если найдёт заказы со старыми `Contact`/`Organization` связями. Не обходите эту проверку.

Koyeb deployment можно сделать из Dockerfile с build context `backend/` и Dockerfile `Dockerfile`. Репозиторий также содержит frontend и desktop, но они не должны включаться в backend image.
Для Buildpacks backend закреплён на Python `3.12.16` в `backend/.python-version`, в соответствии с `python:3.12-slim` в Dockerfile. Установка зависимостей под Python 3.14 может проходить, но ошибка отсутствующего Django secret не связана с версией Python.

## Переменные Koyeb

Задайте переменные в панели Koyeb для backend Service. Значения, помеченные как Secret, не сохраняйте в Git и не выводите командами/логами.

| Variable | Значение |
|---|---|
| `DATABASE_URL` | Secret: PostgreSQL connection URI, скопированный из панели Managed PostgreSQL. Не публикуйте его и не добавляйте в frontend. Backend требует PostgreSQL и для production добавляет `sslmode=require`, если URI не задаёт более строгий `verify-ca`/`verify-full`; `sslmode=disable/prefer/allow` отклоняется. |
| `DJANGO_SECRET_KEY` | Secret: случайный ключ production длиной не менее 50 символов; не используйте placeholder из `.env.example`. |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | `{{ KOYEB_PUBLIC_DOMAIN }}` (без схемы и пути) |
| `CSRF_TRUSTED_ORIGINS` | `https://{{ KOYEB_PUBLIC_DOMAIN }}` |
| `CORS_ALLOWED_ORIGINS` | `http://tauri.localhost`; добавьте отдельный web origin только если UI действительно размещён там |
| `PORT` | Koyeb автоматически задаёт значение по exposed port. Выставьте `8000` явно только если нужно переопределение; Gunicorn слушает `0.0.0.0:$PORT` (fallback `8000`). |
| `SECURE_SSL_REDIRECT` | `true` |
| `SECURE_HSTS_SECONDS` | `31536000` |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | `true` только если все поддомены защищены HTTPS; иначе `false` |
| `POSTGRES_CONN_MAX_AGE` | `60`; уменьшите, если ограничения Managed PostgreSQL по числу соединений этого требуют |
| `WEB_CONCURRENCY` | `2` как исходное значение для 2–5 сотрудников; измерьте память и число соединений на выбранном instance |
| `LOG_LEVEL` | `INFO` |

`DATABASE_URL` имеет приоритет над локальными `POSTGRES_*`. Не задавайте пароль БД отдельно в клиенте Tauri или `VITE_*`.

Переменные Koyeb доступны во время сборки и запуска. Python Buildpacks могут выполнять `python manage.py collectstatic --noinput` во время Build; для этого шага тоже нужны production settings. Создайте `DJANGO_SECRET_KEY` и `DATABASE_URL` как Koyeb Secrets и назначьте их backend Web Service до запуска сборки. Не подменяйте production `DJANGO_DEBUG` на `true` и не ослабляйте проверку ключа. При выборе Dockerfile Builder текущий Dockerfile выполняет `collectstatic` при запуске контейнера через `CMD`; отключать сбор статики не требуется.

Buildpacks поддерживают `DISABLE_COLLECTSTATIC=1`, чтобы пропустить именно автоматический build-time вызов. Это не собирает статику на старте: для этого потребуется отдельный Procfile или Run command с `collectstatic` перед Gunicorn. Не задавайте этот флаг без такого запуска. Предпочтительный вариант для проекта — Dockerfile Builder; если остаётесь на Buildpacks, проще предоставить обязательные Secrets во время сборки и оставить стандартный `collectstatic`.

## Deployment в панели

1. Создайте Managed PostgreSQL в подходящем регионе и выберите план с необходимыми backup/retention. Это платный ресурс; стоимость и лимиты проверьте до подтверждения в панели.
2. Создайте или настройте отдельный Django Web Service:
   - Builder: **Dockerfile**. Koyeb по умолчанию выбирает Buildpack; наличие `Dockerfile` не переключает builder. Сообщение `buildpacks failed` означает, что текущий Service всё ещё настроен на Buildpacks. Builder задаётся в настройках Service Koyeb, а не в файлах этого проекта.
   - Repository: `keyllect-tech/CRM-system`; branch: `main`.
   - Work directory: `backend`; Dockerfile: `Dockerfile` внутри этой директории.
   - Build command и Run command оставьте пустыми: используйте сборку и `CMD` из Dockerfile.
   - Exposed port: `8000`, HTTP.

   Для существующего Service эквивалентные параметры Koyeb CLI:

   ```sh
   koyeb service update <SERVICE_NAME> --git-builder docker --git-workdir backend --git-docker-dockerfile Dockerfile
   ```

   Не включайте Scale-to-Zero: минимум instance должен быть `1`; не выбирайте Free instance, если он принудительно scale-to-zero. Koyeb по умолчанию использует TCP probe; для HTTP probe задайте `GET /health/` и header `X-Forwarded-Proto: https`, чтобы Django корректно распознал TLS, завершённый на платформенном proxy, при включённом `SECURE_SSL_REDIRECT`. Сверяйте актуальные параметры в [Koyeb Health Checks](https://www.koyeb.com/docs/run-and-scale/health-checks).
3. Предпочтите приватную/internal connection URI из панели, если она доступна для выбранного региона/сети. Если Managed PostgreSQL требует публичный endpoint, включите TLS и ограничьте разрешённые source IP/security groups до нужных Koyeb services либо временного адреса миграционного runner; не оставляйте unrestricted inbound. Никогда не копируйте URI в issue, build arg, Dockerfile, frontend, CI output или команду, которая печатает environment.
4. Добавьте переменные из таблицы. Проверьте public domain substitution через фактический домен сервиса и явно задайте host/CSRF. Не используйте wildcard host/origin.
5. Для первой установки мигрируйте только новую пустую БД: сначала просмотрите `python manage.py showmigrations` и `python manage.py migrate --plan` в one-off job/Console, затем выполните `python manage.py migrate` отдельным управляемым шагом. Не запускайте миграции автоматически при каждом старте web worker.
6. После deploy проверьте `https://<фактический домен>/health/`, затем `python manage.py check`, `python manage.py migrate --check`, auth и нужные API-тесты. Не включайте production traffic до восстановления backup в staging и проверки пользовательских сценариев.
7. Отдельно ограничьте доступ к Django Admin и заведите мониторинг ошибок, лимитов БД, диска/памяти, backup и срока хранения журналов. Логи не должны содержать токены, пароли или полные connection URI.

Для локальной сборки клиентского приложения укажите API origin, например:

```powershell
.\scripts\build-desktop.ps1 -ApiBaseUrl "https://<фактический-домен-Koyeb>"
```

Скрипт принимает HTTPS origin без пути/credentials/query/fragment и отказывается от loopback. `VITE_API_BASE_URL` попадает в собранный frontend как публичный адрес, но не как секрет. Проверьте EXE на компьютере без локального backend: health, sign-in, refresh после истечения access и отображение сетевой ошибки.

Для Windows installer требуются Node.js 20+, Rust stable MSVC toolchain, Microsoft Visual Studio 2022 Build Tools workload **Desktop development with C++** (MSVC v143 x64/x86 + Windows 10/11 SDK), WebView2 Runtime и Tauri CLI:

```powershell
rustup default stable-x86_64-pc-windows-msvc
cargo install tauri-cli --version "^2"
```

Проверка 4 ноября 2026: Node.js 24/npm 11, Rust/Cargo 1.91 и target `x86_64-pc-windows-msvc` доступны; WebView2 Runtime обнаружен. `cargo tauri`, `link.exe`, `cl.exe`, Visual Studio Build Tools и Windows SDK не обнаружены. Поэтому успешная сборка или запуск Windows EXE не подтверждены. Установите Visual Studio 2022 Build Tools с workload **Desktop development with C++**, компонентами MSVC v143 и Windows 10/11 SDK. Откройте Developer PowerShell, проверьте `where.exe link.exe`, затем установите Tauri CLI командой выше и выполните build script.

Команды сборки из корня репозитория в Developer PowerShell:

```powershell
npm ci --prefix .\frontend
rustup toolchain install stable-x86_64-pc-windows-msvc
rustup default stable-x86_64-pc-windows-msvc
cargo install tauri-cli --version "^2"
.\scripts\build-desktop.ps1 -ApiBaseUrl "https://<фактический-домен-Koyeb>"
```

В `desktop/tauri.conf.json` включён только NSIS bundle; installer должен появиться в `desktop/target/release/bundle/nsis/`. Проверьте фактическое имя артефакта и запуск на Windows компьютере без локального backend; один только успешный `cargo tauri build` не проверяет сетевые сценарии.

`python manage.py check --deploy` при рекомендуемых безопасных настройках может сообщить `security.W005` и `security.W021`: HSTS include-subdomains и preload оставлены выключенными. Включайте include-subdomains только если каждый поддомен гарантированно работает только по HTTPS; preload — только для собственного домена после отдельной проверки browser preload policy. Эти предупреждения являются осознанным отказом от более широкой HSTS-политики, а не поводом автоматически включать её.

## Откат приложения

Код можно откатить на предыдущую версию image, если схема обратно совместима. Не откатывайте schema downgrade автоматически: миграции с удаляемыми полями могут потерять новые значения. Сначала остановите запись, проверьте backup и выполните утверждённый план восстановления.

Документация Koyeb: [Deploy a Django App](https://www.koyeb.com/docs/deploy/django), [Scale-to-Zero](https://www.koyeb.com/docs/run-and-scale/scale-to-zero). Условия тарифов, managed database подключения, TLS и health-check UI сверяйте в текущей панели перед созданием ресурсов.
