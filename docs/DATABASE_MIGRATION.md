# Перенос PostgreSQL и применение миграций

## Ограничения безопасности

- Этот план ничего не запускает автоматически и не меняет рабочую БД.
- Не импортируйте dump в существующую заполненную целевую БД и не используйте `--clean`, `flush` или команды удаления.
- Сначала сделайте backup источника, восстановите его в отдельную staging/target database и проверьте результат. Для production нужен отдельный maintenance window и явное подтверждение.
- Не вставляйте `DATABASE_URL` в shell history, CI output, ticket, Git, frontend или командные аргументы. Для соединения используйте защищённый prompt `-W` и non-secret параметры host/port/user/database из Koyeb; TLS включайте через `PGSSLMODE=require`.

## Проверка миграций перед переносом

Из backend-каталога:

```powershell
python manage.py check
python manage.py showmigrations
python manage.py migrate --plan
python manage.py makemigrations --check --dry-run
```

`showmigrations` и `migrate --plan` требуют соединения с той БД, чей статус проверяется. Они ничего не применяют. Применённые миграции в исходной базе нужно сверить с целевой схемой отдельно.

Проектные миграции проверены по исходникам: 36 migration-файлов. Две содержат `RunPython`: `businesses.0002` заполняет BusinessMembership и Business foreign keys обратимой операцией, а `commerce.0003` проверяет legacy order links перед удалением полей. Критически важное исключение — `commerce.0003`: при связях `Contact`/`Organization` она аварийно останавливается до удаления колонок. Исторический сценарий проверен тестами MigrationExecutor; эту проверку нельзя обходить и нельзя помечать миграцию применённой вручную.

Последние аддитивные миграции:

- `inventory.0005`: таблица `ProductImage`, поля barcode/currency/purchase_price/specifications, ограничения CHECK. Значения currency/specifications имеют default, purchase price допускает NULL.
- `commerce.0006`: скидка с default 0, idempotency key и conditional unique constraint по `(business, idempotency_key)`.
- `finance.0005`: idempotency key и conditional unique constraint для платежей с заказом.

Исходный код и зависимости этих миграций проверены; `MigrationExecutor`-тесты описывают guard и повторный запрос. Однако доступный `config.test_settings` использует SQLite in-memory, поэтому его результаты не подтверждают поведение PostgreSQL (в частности, транзакционный DDL/rollback). Отдельный PostgreSQL migration test в текущем окружении не выполнен. Это не доказывает текущий status production schema. `commerce.0003` может блокировать перенос реальной БД, если исторические связи присутствуют.

В проверке 4 ноября 2026 Docker CLI доступен, но Docker daemon недоступен; локальная служба PostgreSQL не найдена, порт `127.0.0.1:5432` закрыт, PostgreSQL client tools не установлены. Поэтому локальное подключение и статус миграций рабочей базы не проверены. Backend tests на SQLite — отдельная проверка логики, но не PostgreSQL evidence. Для Koyeb target повторите проверку на отдельной staging PostgreSQL DB до переноса или применения миграций.

### Read-only preflight данных

После подключения к копии source и до применения `commerce.0003` проверьте наличие колонок через `\d commerce_order`, затем выполните только чтение:

```sql
SELECT
    count(*) FILTER (WHERE organization_id IS NOT NULL) AS orders_with_organization,
    count(*) FILTER (WHERE contact_id IS NOT NULL) AS orders_with_contact,
    count(*) FILTER (
        WHERE organization_id IS NOT NULL AND contact_id IS NOT NULL
    ) AS orders_with_both
FROM commerce_order;

SELECT id, number, organization_id, contact_id
FROM commerce_order
WHERE organization_id IS NOT NULL OR contact_id IS NOT NULL
ORDER BY id;
```

Для каждой найденной связи нужно согласовать соответствие целевой записи `Customer` до миграции; текущая миграция не переносит эти значения, а останавливается. Также проверьте пользователей и ожидаемое сопоставление ролей: `businesses.0002` создаёт членство всем существующим пользователям, назначает `ADMIN` superuser-ам и `CASHIER` остальным, но не меняет уже существующие членства. Сверьте результат на staging до продвижения копии.

Перед применением `inventory.0002` проверьте, что существующие движения удовлетворяют добавляемому ограничению типов складов. Этот read-only запрос должен вернуть ноль строк:

```sql
SELECT id, kind, source_warehouse_id, destination_warehouse_id
FROM inventory_stockmovement
WHERE NOT (
    (kind = 'receipt' AND source_warehouse_id IS NULL AND destination_warehouse_id IS NOT NULL)
 OR (kind = 'issue' AND source_warehouse_id IS NOT NULL AND destination_warehouse_id IS NULL)
 OR (kind = 'transfer' AND source_warehouse_id IS NOT NULL AND destination_warehouse_id IS NOT NULL
     AND source_warehouse_id <> destination_warehouse_id)
 OR (kind = 'adjustment' AND (
        (source_warehouse_id IS NULL AND destination_warehouse_id IS NOT NULL)
     OR (source_warehouse_id IS NOT NULL AND destination_warehouse_id IS NULL)
 ))
);
```

На точке графа между добавлением nullable `business_id` и его закреплением как `NOT NULL` проверьте, что backfill завершил заполнение: нулевые значения недопустимы в категориях, поставщиках, товарах, складах, движениях, заказах и финансовых транзакциях. Сверьте членства, Business, основной склад, количество строк и FK после seed. Откат `businesses.0002` снимает Business-связи, но оставляет созданные BusinessMembership, запись Business и созданный склад; не рассматривайте обратную миграцию как полное удаление её побочных данных. После `commerce.0003` заполненные `Order.customer` также нельзя безопасно откатить: поле будет удалено.

### Обязательная PostgreSQL staging-проверка

Создайте отдельную **пустую и не production** базу (локальную временную PostgreSQL или staging instance); не используйте рабочую URI. Если тестовый пользователь не имеет права `CREATEDB`, настройте Django `TEST.NAME` в отдельном локальном settings-модуле на заранее созданную test DB и убедитесь, что имя БД содержит `test_`. Затем:

```powershell
cd backend
$env:DATABASE_URL = "<URI отдельной тестовой PostgreSQL, не production>"
$env:REQUIRE_POSTGRES_MIGRATION_TESTS = "1"
python -m pytest -q --ds=config.settings --create-db apps/commerce/test_migrations.py
```

`--create-db` создаёт/пересоздаёт только Django test database, адресуемую именем `test_<имя из DATABASE_URL>`. До запуска проверьте, что URI указывает на тестовый кластер, база не содержит нужных данных, а роль может создавать/удалять только тестовую БД. Не задавайте URI literal в командной строке/истории: используйте защищённую переменную/secret injection и никогда не выводите её. Тест проверяет заполненные legacy-связи, их сохранность при отказе, пустые связи, повторный запрос миграции и сохранение таблиц/строк. Команда в этом workspace не выполнена: Docker daemon/локальный PostgreSQL недоступны.

## Backup и перенос

1. Зафиксируйте окно обслуживания и остановите запись в CRM.
2. Снимите PostgreSQL custom-format backup через доверенную машину с установленным PostgreSQL client tools. Пароль вводите только в prompt:

   ```powershell
   pg_dump -h <source-host> -p <source-port> -U <source-user> -d <source-database> -W -Fc -f .\storepcshop-pre-migration.dump
   ```

3. Сохраните backup в ограниченном доступе, проверьте архив:

   ```powershell
   pg_restore --list .\storepcshop-pre-migration.dump
   ```

`pg_dump -Fc` создаёт полный логический backup **одной базы приложения**, включая таблицы, данные, sequence и схему. Это не backup глобальных ролей всего PostgreSQL-кластера; при восстановлении в Managed PostgreSQL используйте владельца/роли, предусмотренные платформой.

4. Создайте target DB через Koyeb Console только после проверки стоимости, региона, storage, backup retention и доступов. Восстанавливайте только в новую пустую БД. Получите её host/port/user/database из панели; пароль задайте через prompt.
5. Если миграция выполняется с локального компьютера, включите только необходимый временный доступ из разрешённого IP/туннеля. Не открывайте PostgreSQL всем источникам. Иначе используйте временный one-off runner в той же Koyeb private network.
6. Используйте TLS и атомарный restore в новую БД:

   ```powershell
   $env:PGSSLMODE = "require"
   pg_restore -h <target-host> -p <target-port> -U <target-user> -d <new-empty-target-database> -W --no-owner --no-privileges --single-transaction .\storepcshop-pre-migration.dump
   ```

   Команда не удаляет объекты, но завершится ошибкой, если БД не пустая. В этом случае остановитесь и проверьте target; не добавляйте `--clean`.
7. Настройте Koyeb Service `DATABASE_URL` как Secret на target DB, но ещё не переключайте пользователей. Запустите проверку статуса и плана:

   ```powershell
   python manage.py showmigrations
   python manage.py migrate --plan
   python manage.py migrate --check
   ```

8. Если `commerce.0003` не применена и есть legacy ссылки, остановитесь. Создайте отдельное решение по сохранению каждой связи в целевую модель `Customer`; текущая миграция намеренно не удаляет эти данные. Не меняйте миграционную историю в рамках deployment.
9. До переключения API сравните точное количество строк по всем public-таблицам отдельно на source и target. Следующий запрос читает данные каждой таблицы; запускайте один и тот же запрос дважды, сохраняйте результат вне Git и сравните пары `(schema, table) → row_count`. Он не пишет в БД:

   ```sql
   SELECT format(
       'SELECT %L AS table_name, count(*)::bigint AS row_count FROM %I.%I',
       schemaname || '.' || tablename,
       schemaname,
       tablename
   )
   FROM pg_tables
   WHERE schemaname = 'public'
   ORDER BY tablename
   \gexec
   ```

   `\gexec` — meta-command `psql`; выполняйте в `psql`, не в обычном SQL editor. Counts должны совпасть для восстановленной копии до применения новых миграций; отдельно зафиксируйте ожидаемые differences после миграций.

   Проверка целостности:

   ```sql
   SELECT conrelid::regclass AS table_name, conname
   FROM pg_constraint
   WHERE contype = 'f' AND NOT convalidated;
   ```

   Вторая выборка должна быть пустой. Сверьте row counts критичных таблиц между source и target, наличие Business/BusinessMembership/склада, orders/payments/inventory balances и `django_migrations`. Для CRM-инвариантов используйте read-only SQL проверки, согласованные с владельцем данных.
10. Только после backup, сравнения схемы, RBAC/API smoke tests и отдельного разрешения переключите `DATABASE_URL` на target и включите traffic. Исходная БД остаётся read-only для отката до завершения периода наблюдения.

## После переноса

- `python manage.py check`
- `python manage.py migrate --check`
- `GET /api/v1/health/` возвращает HTTP 200 и `database: ok`.
- Проверить login, refresh rotation, профиль, изоляцию Business и список товаров через API.
- Проверить Django Admin статические ресурсы и отсутствие секретов в логах.
- Сохранить исходный backup и исходную БД по утверждённой retention policy; удаление/деактивация — отдельная операция после подтверждения.
