# Business / RBAC security audit

**Дата:** 2026-11-02<br>
**Область:** Business, BusinessMembership, RBAC, JWT, Business-scoped API, Django Admin, миграции и frontend auth.<br>
**Метод:** независимый read-only review исходного состояния, затем targeted tests и минимальные исправления. Миграция `commerce.0003` отдельно проверена через `MigrationExecutor` сначала на SQLite, затем на отдельной тестовой PostgreSQL-базе; рабочая PostgreSQL-база не изменялась.

## Краткий вывод

Первичный аудит выявил недостаток API для товарных и операционных модулей. В финализационном MVP добавлены Business-scoped endpoints каталога, склада, заказов/оплат, финансов, сервиса, отчётов, аудита и уведомлений. Для новых операций проверены capability guards, межбизнесовые связи каталога, транзакционность продаж/движений и идемпотентность заказов/платежей тестами. Это не заменяет полноценный penetration test и не означает production-сертификацию.

Выявлены и исправлены два обхода/нарушения наименьших привилегий. Для опасной исторической миграции добавлена fail-closed проверка. Отдельные тесты подтвердили, что при наличии старых ссылок миграция останавливается до DDL и сохраняет исходные значения, но это не переносит связи и блокирует продолжение миграций до разрешения legacy-данных.

## Проверенные компоненты

- URL и публичные/защищённые маршруты: [config/urls.py](../backend/config/urls.py), [core/views.py](../backend/apps/core/views.py).
- Business, membership, разрешения, JWT и Admin gate: [businesses/models.py](../backend/apps/businesses/models.py), [businesses/permissions.py](../backend/apps/businesses/permissions.py), [businesses/serializers.py](../backend/apps/businesses/serializers.py), [businesses/views.py](../backend/apps/businesses/views.py), [businesses/middleware.py](../backend/apps/businesses/middleware.py), [config/settings.py](../backend/config/settings.py).
- CRM API и сериализаторы: [customers/views.py](../backend/apps/customers/views.py), [organizations/views.py](../backend/apps/organizations/views.py), [organizations/serializers.py](../backend/apps/organizations/serializers.py), [sales/views.py](../backend/apps/sales/views.py), [sales/serializers.py](../backend/apps/sales/serializers.py), [activities/views.py](../backend/apps/activities/views.py), [activities/serializers.py](../backend/apps/activities/serializers.py).
- MVP API: [inventory/views.py](../backend/apps/inventory/views.py), [inventory/serializers.py](../backend/apps/inventory/serializers.py), [commerce/views.py](../backend/apps/commerce/views.py), [commerce/permissions.py](../backend/apps/commerce/permissions.py), [finance/views.py](../backend/apps/finance/views.py), [service/views.py](../backend/apps/service/views.py), [operations/views.py](../backend/apps/operations/views.py).
- Order schema и миграции: [commerce/models.py](../backend/apps/commerce/models.py), [commerce/migrations/0003_remove_order_contact_remove_order_organization_and_more.py](../backend/apps/commerce/migrations/0003_remove_order_contact_remove_order_organization_and_more.py), остальные миграции Business в `backend/apps/*/migrations/`.
- Frontend auth, роли и интерфейс: [frontend/src/lib/api.ts](../frontend/src/lib/api.ts), [frontend/src/App.tsx](../frontend/src/App.tsx), [frontend/src/layout/navigation.ts](../frontend/src/layout/navigation.ts), [frontend/src/layout/AppLayout.tsx](../frontend/src/layout/AppLayout.tsx), [frontend/src/components/ProtectedRoute.tsx](../frontend/src/components/ProtectedRoute.tsx), [frontend/e2e/login.spec.ts](../frontend/e2e/login.spec.ts).
- Автоматические backend-проверки: [businesses/tests.py](../backend/apps/businesses/tests.py), [core/tests.py](../backend/apps/core/tests.py).

На момент первичного аудита в `config/urls.py` были зарегистрированы только CRM ViewSet и Employees; права в capability map сами по себе не создавали API. После этого в router зарегистрированы также endpoints каталога, склада, заказов, финансов, сервиса, аудита и уведомлений. Текущий доступ описан в разделе «Дополнение: фактические API после MVP» ниже.

## Матрица исходного API (до MVP endpoint-ов)

`CRUD` ниже относится только к реально зарегистрированным CRM endpoints, а не к будущим модулям.

| Роль | Клиенты | Контрагенты и контакты | Возможности / продажи CRM | Активности | Сотрудники и роли | Финансы, товары и склад |
|---|---|---|---|---|---|---|
| **ADMIN** | CRUD | CRUD | CRUD | CRUD | Список, просмотр, создание, PUT/PATCH и деактивация; нельзя менять собственную роль/активность или отключить последнего активного ADMIN | `*` в capability map; часть endpoint отсутствует. Django Admin дополнительно требует `is_staff`/`is_superuser` и активное членство ADMIN. |
| **MANAGER** | CRUD | Запрещены | CRUD | Запрещены | Все операции запрещены | В map объявлены products CRUD, inventory view/manage, suppliers view/manage, orders view/manage, finance report и reports view; соответствующие REST endpoints отсутствуют. |
| **CASHIER** | GET, POST, PATCH; DELETE запрещён | Запрещены | Запрещены текущим endpoint | Только собственные GET и POST; изменение/удаление запрещено | Все операции запрещены | В map объявлены просмотр товаров, собственные заказы/операции и создание оплат; соответствующие REST endpoints отсутствуют. |
| **STOREKEEPER** | Запрещены | Запрещены | Запрещены | Запрещены | Все операции запрещены | В map объявлены просмотр товаров и управление складом; соответствующие REST endpoints отсутствуют. |

У `CASHIER` в карте есть `sales.create`, но Opportunity ViewSet сопоставляет POST с `sales.add`; поэтому cashier не может создавать Opportunity через этот endpoint. Это не считается доступным правом. На момент исходной матрицы отдельный Order API отсутствовал; он описан в актуальном дополнении ниже.

До реализации MVP `finance.reports.view` присутствовало только в capability map, а frontend route был ограничен ADMIN. Эта исходная оценка заменена актуальной таблицей в дополнении ниже.

Профиль и текущий Business доступны всем пользователям с активным членством. `/api/v1/employees/` доступен только активному ADMIN. Запросы к данным другого Business возвращают `404` на detail; недостающая роль/членство — `403`, запрос без JWT — `401`. Создание сотрудника назначает Business из членства текущего администратора и принудительно создаёт Django User без staff/superuser-флагов.

## Находки и исправления

| # | Уровень | Находка | Статус |
|---|---|---|---|
| 1 | 🔴 HIGH | Django Admin принимал пользователя по Django `is_staff`/`is_superuser`, не проверяя активное членство Business и роль. Это позволяло сохранить административный доступ после деактивации/понижения членства и обходило RBAC API. | Исправлено: [BusinessAdminAccessMiddleware](../backend/apps/businesses/middleware.py) требует активное членство StorePCShop с ролью ADMIN для аутентифицированных запросов `/admin/`. Проверено тестами активного ADMIN, не-ADMIN и пользователя без членства. |
| 2 | 🟡 MEDIUM | MANAGER имел `counterparties.*` CRUD, хотя зафиксированная роль не включает управление компаниями-контрагентами. | Исправлено: capability удалены; тест подтверждает `403` для Manager на Organization endpoints. |
| 3 | 🟡 MEDIUM | Историческая [commerce migration 0003](../backend/apps/commerce/migrations/0003_remove_order_contact_remove_order_organization_and_more.py) удаляла Order.contact и Order.organization без переноса связей. На базе с существующими заказами это потеряло бы контекст покупателя/контрагента. | Защищено от тихой потери: миграция завершается ошибкой до удаления полей при найденных ссылках. **Перенос не реализован; миграция и последующие миграции заблокированы до ручного/явного разрешения связей.** |

### Остаточное ограничение миграции

Историческая миграция `0003` уже отмечена применённой в проверенной PostgreSQL. Изменение кода preflight-проверки не запускает её повторно и не восстанавливает связи в базе, где она уже была выполнена. На проверенной базе `Order` пуст; поэтому фактических Order-связей, которые нужно было бы восстановить, нет. Для другой базы, где `0003` уже выполнена при непустых заказах, исходные ссылки нельзя восстановить из текущей схемы — потребуется backup или внешняя копия данных. На таких базах аудит не утверждает, что история заказов сохранена.

### Отдельная проверка `commerce.0003`

Добавлены изолированные тесты в [commerce/test_migrations.py](../backend/apps/commerce/test_migrations.py). Они откатывают только тестовую схему к `commerce.0002`, создают исторические записи и прогоняют целевую миграцию.

- **PostgreSQL:** финальный прогон выполнен на PostgreSQL **16.15** через `config.settings` и установленный в backend `.venv` драйвер psycopg. Для прогона создана отдельная база `crm_migration_audit_20261102`; Django выполнял тесты в `test_crm_migration_audit_20261102`. Test guard проверял PostgreSQL backend, имя test database и отличие от `storepcshop`. После теста обе временные базы удалены; рабочая база и Docker volume не затрагивались.
- **Заполненные Contact и Organization:** два последовательных запуска миграции завершаются ожидаемым `RuntimeError`. В обоих случаях Order сохраняет те же FK, исходные строки сохраняются, обе старые колонки остаются в таблице, и `commerce.0003` не записана применённой в тестовой базе. Это также подтверждает отсутствие частичного DDL после ошибки на PostgreSQL.
- **Пустые ссылки Order:** миграция проходит. Order и его номер сохраняются, новая `customer_id` остаётся `NULL`, старые колонки Order удалены, но таблицы Organization/Contact и тестовые строки остаются.
- **Повтор после успешного прохода:** повторный запрос `MigrationExecutor` для той же целевой миграции не меняет Order и не повреждает связанные таблицы.
- **Результат PostgreSQL тестов:** `python -m pytest --ds=config.settings -q apps\\commerce\\test_migrations.py` с `REQUIRE_POSTGRES_MIGRATION_TESTS=1` — **2 passed**. Без флага окружения стандартный backend suite использует `config.test_settings` с SQLite; этот отдельный прогон явно принудительно проверял PostgreSQL и изолированное имя БД.
- **Рабочая база:** `showmigrations commerce` и read-only запрос к `django_migrations` подтверждают, что `commerce.0003` уже применена в `storepcshop`. Текущая таблица `commerce_order` содержит **0 заказов**. Проверка не меняла эту базу.
- **Вывод:** тест доказывает отсутствие тихой потери при остановке и штатное поведение при пустых ссылках; он **не доказывает перенос исторических связей**. При заполненных ссылках безопасно оставить миграцию остановленной, но **небезопасно/невозможно продолжать цепочку миграций**, пока связи явно не сопоставлены с Customer или не подготовлен иной проверенный перенос.
- Новая data migration в этой проверке не создавалась: текущая схема не задаёт однозначного соответствия Organization/Contact сущности Customer. Автоматическое сопоставление по имени или телефону может ошибочно объединить разных лиц/компании. Перед реализацией переноса нужно утвердить правило: например, создавать отдельную Customer-копию на каждый Order с сохранением доступных полей; риск — дубликаты клиентов и утрата идентичности исходных Organization/Contact как сущностей. Источники следует сохранять до проверки переноса.

`Organization` оставлена контрагентом. Связи Contact → Organization → Opportunity/Activity не переименовывались. Для доступных REST путей queryset и related-field validation ограничены Business; попытки подставить чужие Organization/Contact в поддерживаемые create API отклоняются.

## Business и база данных

Read-only проверки подключённой PostgreSQL:

- Business: **1**, slug `storepcshop`.
- BusinessMembership для StorePCShop: **1**, дубликатов пары Business/User: **0**.
- Проверенные модели с обязательным `business_id`: NULL-ссылок — **0**; FK constraint check — **успешен**.
- Складов StorePCShop: **1**. Заказов: **0**.
- CRM-таблицы, проверенные до Business-перехода, были пусты; после перехода они остались пустыми. Единственная запись Warehouse — основной склад, созданный миграцией.
- Добавленные миграции Business создают таблицы/поля и backfill-ят Business до `NOT NULL`; таблицы не удаляются. В существующей commerce-цепочке присутствуют `RemoveField` для двух ссылок Order; теперь они защищены preflight-проверкой. Других `DeleteModel`/удаления таблиц в проверенных миграциях не найдено.
- Проверка `commerce.0003` использовала только тестовую SQLite-схему; рабочая PostgreSQL не менялась.
- Проверки и отчёт не читали и не выводили секреты `.env`, пароли или токены.

## Frontend auth и ограничения

- После входа frontend запрашивает `/api/v1/me/` и строит sidebar/routes по роли; прямой URL сотруднику без роли перенаправляет на доступный маршрут.
- При `401` API-клиент один раз обновляет access token и повторяет запрос; параллельные refresh используют общий promise. Ошибка refresh `401` очищает токены и переводит на `/login`; сетевые ошибки не запускают refresh и показывают экран ошибки профиля с повтором.
- Профиль обновляется при фокусе окна и по 30-секундному интервалу, чтобы смена роли/деактивация отражалась в навигации. Backend проверяет членство и capability на каждом защищённом API-запросе независимо от UI.
- Права интерфейса не расширяют серверные права. Основные модульные страницы теперь вызывают реальные API; покрытие Playwright включает auth, сотрудников и каталог-фильтры, но не полный браузерный сценарий продажи/склада.

## Результаты проверок

| Проверка | Результат |
|---|---|
| `python manage.py check` | Успешно, ошибок system check нет. |
| `python -m pytest -q` | **53 passed** на SQLite `config.test_settings`. |
| Isolated SQLite migration test run | **2 passed** earlier; this is not the final PostgreSQL verification. |
| Полный PostgreSQL backend suite | **53 passed** на отдельной Django test-БД с PostgreSQL backend; `REQUIRE_POSTGRES_MIGRATION_TESTS=1` guard проверил имя test database. |
| `python manage.py makemigrations --check --dry-run` | Успешно: `No changes detected`. |
| `python manage.py migrate --check` | Возвращает код 1 из-за трёх новых неприменённых миграций в рабочей БД; проверка read-only. `showmigrations` подтверждает, что `commerce.0003` применена, а `inventory.0005`, `commerce.0006`, `finance.0005` ещё нет. Ни одна миграция в рабочую БД не запускалась. |
| `npm run lint` | Успешно. |
| `npm run build` | Успешно. Rollup вывел предупреждения о расположении комментариев в стороннем `zod`; сборка завершилась. |
| `npm run test:e2e` | **9 passed**: auth, сотрудники, смена роли, refresh/revocation, сетевой сбой, каталог-фильтры. |
| PostgreSQL FK/Business audit | Успешно: обязательные Business FK заполнены, constraint check пройден, членств-дубликатов нет. |

## Непроверенные сценарии и дальнейшая работа

- Не проверялись развёрнутые production-инстансы, внешние backup-копии, Windows/Tauri runtime и поведение сторонних интеграций.
- Невозможно доказать отсутствие уже потерянных ссылок на Orders в другой базе после выполнения старой `0003`; проверенная база не содержит заказов.
- Django Admin остаётся привилегированной поверхностью для Django staff/superuser с активной ролью ADMIN. Если появится более одного Business, административные ModelAdmin queryset потребуется отдельно ограничить Business; текущая конфигурация рассчитана на одну организацию StorePCShop.
- Не проверен полный браузерный пользовательский цикл создания продажи, частичной оплаты и складского движения; соответствующие backend API-сценарии включены в тестовый suite.
- Не проверена интеграция с `storepcshop.uz`: API сайта в workspace/документации не обнаружен, production-сайт и его БД не изменялись.
- Не проверены backup/restore рабочей базы, нагрузочное тестирование, Windows/Tauri runtime и production-инфраструктура.
- Применение трёх новых миграций к рабочей БД остаётся отдельным deploy-действием после backup/согласования.

## Дополнение: фактические API после MVP (2026-11-02)

Этот раздел актуализирует исходную матрицу выше. Права ниже относятся только к зарегистрированным endpoints; frontend-видимость не является контролем доступа.

| Роль | Фактически разрешённые функции |
|---|---|
| **ADMIN** | Capability `*`, включая управление сотрудниками, CRM, каталогом, складом, заказами, финансами, сервисом, аудитом и отчётами. `DELETE /products/{id}/` архивирует товар. Заказы разрешают чтение/создание/оплату, но не произвольное редактирование/удаление. |
| **MANAGER** | Клиенты CRUD; каталог/категории чтение и управление (архивация товара); поставщики чтение/создание/обновление; склады чтение и складские движения чтение/создание; заказы чтение всех записей, создание и регистрация платежей; финансовые операции только чтение; отчёты продаж. Нет управления сотрудниками, Organization/Contact, аудитом, сервисом или расходами. |
| **CASHIER** | Клиенты чтение/создание/обновление; каталог и категории чтение; создание продаж; чтение только собственных заказов и регистрация оплат только для собственных заказов; собственные уведомления. Нет скидок, управления сотрудниками/поставщиками/складом/финансами. |
| **STOREKEEPER** | Dashboard, каталог/категории чтение; склады чтение; складские движения чтение/создание. Нет клиентов, продаж, поставщиков, сотрудников и финансов. |

`BusinessMembership` проверяется на защищённых API. Querysets для новых сущностей ограничиваются активным Business; проверки сериализаторов не позволяют присоединить к товару/движению контрагента, категорию, продукт или склад другого Business. Продажа и создание оплаты используют PostgreSQL-транзакции и ключи идемпотентности; склад блокирует строку продукта и отклоняет отрицательный баланс. Это подтверждено автоматическими тестами, но не независимым внешним penetration test.
