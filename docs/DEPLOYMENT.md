# Развёртывание

## Локальный сервер магазина (Windows)

Целевая конфигурация: один главный компьютер запускает PostgreSQL, Django/Gunicorn и Caddy через Compose; сотрудники подключаются к одному HTTPS API, локальной бизнес-базы в Tauri нет. Текущий Compose ограничивает публикацию PostgreSQL адресом loopback и не публикует порт backend на Windows-хосте. Это ограничение начнёт действовать для уже запущенного сервиса только после его безопасного пересоздания; фактическое состояние контейнера проверяйте отдельно по инструкции ниже.

1. Закрепите за компьютером магазина постоянный IPv4-адрес в DHCP роутера. Текущие адреса интерфейсов можно посмотреть:

   ```powershell
   Get-NetIPAddress -AddressFamily IPv4 |
     Where-Object { $_.AddressState -eq "Preferred" -and $_.IPAddress -notlike "169.254.*" } |
     Select-Object InterfaceAlias, IPAddress, PrefixLength
   Get-NetAdapter | Where-Object Status -eq "Up" |
     Select-Object Name, MacAddress, InterfaceDescription
   ```

   В DHCP-настройках роутера создайте reservation для MAC-адреса именно сетевого адаптера магазина, выберите свободный адрес в LAN-подсети и убедитесь, что он не конфликтует с другим устройством. Не считайте текущий DHCP-адрес статическим до подтверждения reservation.
2. В корневом `.env` задайте `LAN_BIND_IP` равным зарезервированному приватному IPv4. Не перезаписывайте уже существующие секреты `.env`; `.env.example` — только шаблон. Если переменная не задана, Compose связывает HTTPS только с `127.0.0.1`, и другие компьютеры не подключатся. Оставьте `POSTGRES_PORT=5432`, если нужен loopback-доступ с самого сервера. До первого LAN-запуска замените шаблонный пароль PostgreSQL и выполните согласованную ротацию существующей роли (инструкция ниже); production backend откажется стартовать с placeholder.

   Важно: `docker compose config` показывает желаемую конфигурацию, но не меняет уже работающий контейнер. Проверка текущего окружения обнаружила, что запущенный PostgreSQL опубликован на всех интерфейсах, хотя текущий Compose ограничивает его loopback. Не подключайте машину к LAN как CRM-сервер, пока пароль не сменён и PostgreSQL не пересоздан с актуальной loopback-привязкой. После backup, ротации пароля и задания DHCP reservation проверьте активную привязку:

   ```powershell
   docker compose ps -q postgres | ForEach-Object {
     docker inspect $_ --format '{{json .HostConfig.PortBindings}}'
   }
   ```

   После проверки текущего migration plan и согласованного окна обслуживания примените только конфигурацию сервиса PostgreSQL, сохраняя named volume:

   ```powershell
   docker compose up -d --force-recreate postgres
   docker compose ps postgres
   docker compose ps -q postgres | ForEach-Object {
     docker inspect $_ --format '{{json .HostConfig.PortBindings}}'
   }
   ```

   В выводе для `5432/tcp` ожидается `HostIp` `127.0.0.1`. Убедитесь, что mount `/var/lib/postgresql/data` использует существующий Compose volume `postgres_data`; не используйте команды удаления volumes.
3. Установите правило Windows Firewall для HTTPS только в профиле Private и только с локальной подсети (PowerShell от администратора):

   ```powershell
   New-NetFirewallRule -DisplayName "StorePCShop CRM HTTPS (LAN)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 443 -Profile Private -RemoteAddress LocalSubnet
   ```

   Создавайте это правило только после проверки, что LAN является доверенной частной сетью и Windows назначил подключению профиль Private. Не переводите в Private неизвестную или публичную Wi-Fi сеть. На момент проверки профиль активного Wi-Fi был Public, а правило CRM отсутствовало; меняйте профиль и добавляйте правило вручную только в магазине и после проверки доверия сети. Не создавайте port forwarding для 443/5432/8000 в роутере. Не открывайте PostgreSQL и Django напрямую. Для нестандартного `HTTPS_PORT` обновите правило соответственно.
4. Запустите сервисы из корня проекта:

   ```powershell
   docker compose config --quiet
   docker compose up -d --build
   docker compose ps
   ```

   Docker Compose сохраняет существующий `postgres_data` volume; новые `caddy_data`/`caddy_config` хранят только конфигурацию/CA TLS. Не удаляйте volumes. Контейнеры используют `restart: unless-stopped`.
5. Проверьте миграционный план и статус; Compose намеренно не мигрирует БД автоматически:

   ```powershell
   docker compose exec backend python manage.py showmigrations
   docker compose exec backend python manage.py migrate --plan
   ```

   Только после проверки backup, миграционного плана и одобрения обслуживающего администратора применяйте `docker compose exec backend python manage.py migrate`. На текущей БД migrations `inventory.0005`, `commerce.0006` и `finance.0005` ожидают применения; до миграции новые соответствующие поля/API могут не работать.

   Проверенные операции этих миграций: `inventory.0005` создаёт таблицу изображений товара и добавляет nullable/пустые поля каталога с default для валюты и JSON-характеристик, а также ограничения на валюту и неотрицательную закупочную цену; `commerce.0006` добавляет скидку со значением по умолчанию, ключ идемпотентности и условную уникальность ключа внутри Business; `finance.0005` добавляет ключ идемпотентности оплаты и условную уникальность для платежей с заказом. Миграции добавляют поля/ограничения и не удаляют существующие поля или строки. Все три миграции успешно применились в отдельной PostgreSQL test-БД в составе 56 тестов. Обратное применение удаляет добавленные поля/ограничения и таблицу изображений, поэтому после начала записи изображений откат может удалить их метаданные; production rollback без backup и отдельного плана запрещён.
6. Если в Business ещё нет активного ADMIN, создайте первую учётную запись интерактивно:

   ```powershell
   docker compose exec backend python manage.py bootstrap_store_admin
   ```

   Команда создаёт новую учётную запись только при отсутствии активного администратора; пароль вводится скрыто и валидируется Django. Она не меняет и не повышает существующих пользователей. В базе, где миграция StorePCShop уже прикрепила существующего администратора, команду не запускайте.
7. Включите в Docker Desktop **Start Docker Desktop when you sign in** и запретите компьютеру уходить в сон. При перезапуске Docker Compose применит restart policy. Docker Desktop обычно запускает engine после входа пользователя; для доступности до интерактивного входа используйте поддерживаемую Windows Server/VM конфигурацию, а не случайную задачу планировщика.

**Учетные данные:** проверка конфигурации в текущем workspace обнаружила, что `POSTGRES_PASSWORD` совпадает с примером из `.env.example`. Backend намеренно завершит запуск с `DJANGO_DEBUG=false`, пока значение остаётся placeholder. Не запускайте LAN-сервер с таким паролем. Изменение только `.env` не меняет пароль роли в уже созданном PostgreSQL volume. Сохраните backup и выполните согласованную ротацию без удаления volume: подключитесь к psql внутри контейнера, в интерактивной сессии выполните `\password` (новый пароль не попадёт в историю команд), затем сохраните то же новое значение в корневом `.env` и пересоздайте только backend: `docker compose up -d --force-recreate backend`.

```powershell
docker compose exec postgres sh -lc 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

В psql:

```text
\password
\q
```

### Доверие HTTPS-сертификату

Caddy выдаёт сертификат для приватного IP локальным CA, постоянные данные которого находятся в `caddy_data`. Экспортируйте публичный root certificate:

```powershell
.\scripts\export-local-ca.ps1
Get-FileHash .\storepcshop-local-root.crt -Algorithm SHA256
```

Сверьте fingerprint через доверенный канал. Затем перенесите root certificate сотрудникам и установите от имени администратора на **каждом** Windows-компьютере:

```powershell
Import-Certificate -FilePath .\storepcshop-local-root.crt -CertStoreLocation Cert:\LocalMachine\Root
```

Не устанавливайте CA до сверки fingerprint. Не заменяйте и не удаляйте `caddy_data` без плана перевыпуска/повторного доверия сертификатам.

## Установка Tauri на рабочие компьютеры

Для Windows-сборки установите Rust MSVC toolchain, Node.js/npm, Visual Studio 2022 Build Tools с workload **Desktop development with C++**, компонентом MSVC v143 x64/x86 и Windows 10/11 SDK. Затем установите Tauri CLI 2 командой `cargo install tauri-cli --version "^2.0"`. В текущем окружении Rust, Cargo, Node.js, npm и WebView2 runtime обнаружены; MSVC `link.exe`, Visual Studio Build Tools, Windows SDK и `cargo-tauri` отсутствуют. Успешная сборка не подтверждена, пока не создан и не запущен installer.

Соберите installer с URL фактического сервера (подставьте IP из `LAN_BIND_IP`, не адрес-пример):

```powershell
.\scripts\build-desktop.ps1 -ApiBaseUrl "https://YOUR_LAN_BIND_IP"
```

Скрипт принимает только HTTPS URL с RFC1918 private IPv4 и передаёт URL в build-time `VITE_API_BASE_URL`. Установите NSIS installer из `desktop\target\release\bundle\nsis` после подтверждения CA на клиентском ПК. Изменение адреса/порта сервера требует новой сборки Tauri-клиента. Подпись installer и автообновления пока не настроены.

Проверка API с хоста и клиента после установки доверенного CA:

```powershell
curl.exe --fail --silent --show-error "https://YOUR_LAN_BIND_IP/api/v1/health/"
```

## Разработка

Локальный backend/PostgreSQL для разработчика на том же компьютере описан в [DEVELOPMENT.md](./DEVELOPMENT.md). Не коммитьте `.env`.

## Production checklist

1. Выделить управляемый PostgreSQL с TLS, автоматическими backup и проверяемым восстановлением.
2. Передавать `DJANGO_SECRET_KEY`, учётные данные БД и JWT-конфигурацию через secret manager; использовать отдельные секреты для каждого окружения. Для production требуется случайный ключ длиной не менее 50 символов; при слабом ключе приложение завершит запуск.
3. Установить `DJANGO_DEBUG=false`, ограничить `ALLOWED_HOSTS` и CORS конкретными origin, включить HTTPS, secure cookies и безопасные proxy headers.
4. Выполнить миграции контролируемым deployment job; запускать Django через production WSGI/ASGI server, не `runserver`.
5. Публиковать frontend/API за reverse proxy с TLS, настроить health checks, сбор логов, метрики, мониторинг ошибок и аудит доступа.
6. Собирать Windows installer подписанным pipeline. Настроить endpoint манифеста обновлений и подпись; не встраивать секреты в Tauri-клиент.
7. Перед production провести проверку прав, резервного копирования, восстановления, производительности, тестов и политики хранения персональных данных.

Сгенерировать ключ локально можно командой `py -c "import secrets; print(secrets.token_urlsafe(64))"` и сохранить результат в secret manager, не в исходный код.

Production deployment, code signing и Tauri auto-update намеренно не включены без инфраструктуры и ключей заказчика.
