# StorePCShop CRM — технический аудит реализации

Дата аудита: 2026-11-02

## Краткий вывод

Большинство разделов CRM показывает заглушку не из-за ошибки маршрутизации или соединения с PostgreSQL. В `frontend/src/pages/ModulePage.tsx` намеренно реализована одна общая страница «Раздел подготовлен к разработке», и все маршруты клиентов, каталога, склада, продаж, финансов, сервиса, отчётов и настроек передают в неё имя модуля. При этом backend REST API сейчас предоставляет CRUD только для клиентов и базовых CRM-сущностей; для большей части retail-моделей REST serializers и ViewSets отсутствуют.

Фактические исключения — Dashboard (только health probe, остальные числа отсутствуют; график демонстрационный), вход (JWT) и CRUD API для клиентов, организаций, контактов, opportunity и activities. Реальных REST API товаров, складов, розничных заказов, финансов, ремонта, отчётов и интеграций в коде нет. Наличие модели Django или записи в БД само по себе не означает наличие API или завершённой бизнес-функции.

Аудит ограничен чтением кода, безопасными Django checks, тестами и E2E. В этом этапе приложение и схема PostgreSQL не менялись; миграции не создавались и не применялись. Файл `.env` не открывался.

## Frontend: маршруты и фактическое поведение

Роуты объявлены в [App.tsx](../frontend/src/App.tsx), навигация — в [navigation.ts](../frontend/src/layout/navigation.ts).

| Route | Страница | Фактическое содержимое |
|---|---|---|
| `/login` | `LoginPage` | Реальный POST на JWT endpoint; валидация username/password на клиенте |
| `/` | `DashboardPage` | Запрос `/api/v1/health/`; пустые метрики; демонстрационный график |
| `/customers` | `ModulePage` | Заглушка |
| `/products` | `ModulePage` | Заглушка каталога |
| `/inventory` | `ModulePage` | Заглушка склада |
| `/orders` | `ModulePage` | Заглушка продаж/заказов |
| `/finance` | `ModulePage` | Заглушка финансов |
| `/service` | `ModulePage` | Заглушка сервиса/гарантий |
| `/reports` | `ModulePage` | Заглушка отчётов |
| `/settings` | `ModulePage` | Заглушка настроек |
| `*` | Redirect | Перенаправляет на `/`; неавторизованный пользователь попадает на `/login` |

### Источники заглушек и mock/demo UI

- Все страницы модулей используют один `ModulePage`: описания различаются, но таблиц, форм, запросов и действий модуля нет.
- `DashboardPage` запрашивает только health endpoint. `demoSales` — демонстрационные значения Recharts, явно подписанные как демо; карточки выручки, заказов, клиентов и остатков показывают `—`.
- В sidebar для «Продажи» показывается фиксированный badge `4`, не загружаемый из API.
- Кнопка периода графика, строка поиска, профиль пользователя не имеют обработчиков. Кнопка «Новая продажа» ведёт на `/orders`, который всё ещё заглушка.
- «Уведомления» и «Связаться с поддержкой» только показывают toast; они не подключены к backend. «Забыли пароль?» тоже не запускает сброс пароля, а предлагает обратиться к администратору.
- Навигация, переключение темы, мобильное меню, показать/скрыть пароль и выход из frontend-сессии имеют локальное поведение.

### API client и авторизация

В [api.ts](../frontend/src/lib/api.ts) есть общий `apiRequest`, `signIn` и `signOut`. Из всех frontend-файлов реальные API-вызовы сейчас ограничены:

1. `POST /api/v1/auth/token/` при входе.
2. `GET /api/v1/health/` на Dashboard.

Общая функция клиента готова к расширению, но доменных методов и запросов CRUD пока нет. Клиент автоматически добавляет access JWT из `sessionStorage`. Refresh-токен сохраняется, но refresh endpoint нигде не вызывается; автоматического обновления, обработки 401/refresh и перехода на вход после истечения access-токена нет. `ProtectedRoute` проверяет только наличие строки access token, а не срок действия.

DRF отдаёт ошибки в формате `{success:false,error:{code,message,details}}` через [exceptions.py](../backend/apps/core/exceptions.py). Frontend разбирает только `body.detail`, поэтому теряет серверное `error.message/details` и обычно показывает общий текст с HTTP status. Ошибки входа показываются через toast; обработчика общих ошибок TanStack Query для доменных запросов пока нет.

Vite proxy настроен для `/api` на `API_BASE_URL` из корневого окружения. В production API base задаётся `VITE_API_BASE_URL`; отдельной настройки API для StorePCShop.uz нет.

## Backend: apps, модели и миграции

Установленные Django apps: `core`, `organizations`, `customers`, `sales`, `activities`, `inventory`, `commerce`, `finance`, `service`, `operations`, а также Django и SimpleJWT. Реальные retail-модели:

| Django app | Модели | REST serializers / ViewSets |
|---|---|---|
| `organizations` | `Organization`, `Contact` | Есть |
| `customers` | `Customer` | Есть |
| `sales` | `Opportunity` | Есть |
| `activities` | `Activity` | Есть |
| `inventory` | `Category`, `Supplier`, `Product`, `Warehouse`, `StockMovement` | Нет |
| `commerce` | `Order`, `OrderItem` | Нет |
| `finance` | `FinancialTransaction`, `Payment`, `Expense` | Нет |
| `service` | `Warranty`, `RepairRequest` | Нет |
| `operations` | `Notification`, `AuditLog`, `IntegrationEvent` | Нет |
| `core` | health/test views, общие permission/error helpers | Только health/test API |

Миграции существуют у всех перечисленных доменных apps. По `showmigrations --plan` обнаруженные миграции были отмечены применёнными в настроенной БД; `makemigrations --check --dry-run` вернул `No changes detected`. В ходе аудита миграции не применялись.

## Реальные URL и методы

Маршруты определены в [config/urls.py](../backend/config/urls.py). `DefaultRouter` подключает `ModelViewSet`, поэтому для пяти list/detail ресурсов DRF предоставляет:

- list: `GET`, `POST`;
- detail: `GET`, `PUT`, `PATCH`, `DELETE`;
- вспомогательно — `HEAD`/`OPTIONS`.

| Endpoint | Методы | Доступ |
|---|---|---|
| `/api/v1/health/` | `GET` | Публичный; проверяет SQL `SELECT 1` |
| `/api/v1/test/` | `GET` | Публичный; возвращает доступность API, не проверяет бизнес-модули |
| `/api/v1/auth/token/` | `POST` | Получить JWT access/refresh |
| `/api/v1/auth/token/refresh/` | `POST` | Обновить токены; старый refresh блокируется после ротации |
| `/api/v1/customers/`, `/api/v1/customers/{pk}/` | CRUD | `CustomerViewSet` |
| `/api/v1/organizations/`, `/api/v1/organizations/{pk}/` | CRUD | `OrganizationViewSet` |
| `/api/v1/contacts/`, `/api/v1/contacts/{pk}/` | CRUD | `ContactViewSet` |
| `/api/v1/opportunities/`, `/api/v1/opportunities/{pk}/` | CRUD | `OpportunityViewSet` |
| `/api/v1/activities/`, `/api/v1/activities/{pk}/` | CRUD | `ActivityViewSet` |
| `/admin/` | Django Admin | Django staff/superuser |

Для пяти CRUD endpoint список и detail API подтверждаются DRF router и тестами; все CRUD-методы проверяются в `ExistingApiCrudTests`. Бизнес-endpoint’ов остальных моделей нет.

## Права, изоляция и бизнес-связи

- Все пять существующих ViewSet используют `ModelPermissionsWithView`: требуются Django model permissions `view/add/change/delete`. Роли могут быть представлены Django `Group`; отдельного CRUD API сотрудников или управления ролями нет.
- Каждый существующий ViewSet фильтрует queryset по `owner=request.user`. Связанные сущности в serializers ограничены текущим владельцем; проверки связывают opportunity с организацией/contact и activity с допустимыми CRM-записями.
- Это **изоляция по пользователю**, а не по магазину/организации. Модель tenant/StorePCShop organization для сотрудников не определена; сотрудник не может получить общие записи другого пользователя через текущий API. Розничные глобальные справочники (товары, категории, склады, поставщики) не имеют owner/tenant полей, но пока и REST endpoint’ов для них нет.
- Django permissions назначаются вручную через admin/groups; автоматическое создание ролей и назначение набора permissions не реализовано.

### Связи retail-моделей и незавершённые процессы

- `Order.customer → Customer`; `OrderItem.order → Order`; `OrderItem.product → Product`. `Order.total` и позиционный итог вычисляются из строк, но нет endpoint/service для создания заказа/позиций или транзакционного проведения продажи.
- `StockMovement` хранит количество, вид движения и источник/назначение склада. Он **не связан с заказом, закупкой или возвратом**; автоматического списания/резервирования остатков при заказе нет. Представление остатков требует агрегации движений и пока отсутствует.
- Модели `Purchase`/`PurchaseOrder` нет. Наличие `Supplier` и `Expense` не реализует процесс закупки товара и приёмку на склад.
- `Payment` ссылается на `FinancialTransaction` и опционально на `Order`; `Expense` также ссылается на финансовую проводку. API, подтверждение платежа, сверка суммы платежей с заказом и операции возврата не реализованы.
- `Opportunity` — отдельная CRM-сущность, связанная с `Organization`/`Contact`; она не преобразуется в розничный `Order` и не связана с `Customer`.
- `Warranty` связывается с `OrderItem`; `RepairRequest` ссылается на `Product`, `Contact` и опциональную гарантию. CRUD и обработка жизненного цикла заявки отсутствуют.
- `FinancialTransaction`, `Payment`/`Expense`, `RepairRequest`, `Warranty` и другие модели реализуют часть проверок в `clean()`. Django `save()` сам по себе не вызывает `full_clean()`, а REST сериализаторов для этих моделей пока нет; ограничения, содержащиеся только в `clean()`, нельзя считать гарантией для всех путей записи.
- `Notification`, `AuditLog`, `IntegrationEvent` — таблицы и admin-регистрация. Нет API доставки/прочтения уведомлений, автоматики записи аудита, обработчика/worker для интеграционных событий или Telegram отправителя.

## Интеграция с StorePCShop.uz

В коде не найдено реализованного клиента к интернет-магазину, его endpoint’ов, webhook URL, очереди синхронизации, задач, конфигурации provider credentials или Telegram bot. `IntegrationEvent` — только Django-модель для хранения event payload/status; она не подтверждает подключённую интеграцию. В `.env.example` содержатся только локальные адреса frontend/API и общие параметры запуска. Фактический `.env` не инспектировался.

До реализации потребуются подтверждённые владельцем магазина материалы/API:

1. Документация/схема API именно установленной платформы StorePCShop.uz и версия; sandbox/staging при наличии.
2. Точный список направлений синхронизации и авторитетных источников (SKU/остатки/цены/заказы/клиенты/статусы); допустимые задержки и разрешение конфликтов.
3. Предоставленные безопасным каналом учётные данные с минимально необходимыми read/write scopes, список IP/TLS требований, ограничения rate limit и сроки ротации.
4. Поддерживаемые webhook/event форматы, подпись, идемпотентность, retry semantics и подтверждённые callback URLs — если это поддерживается магазином.
5. Правила обработки персональных данных и согласование доступа к заказам/клиентам.

Endpoint’ы магазина намеренно не перечислены: их нельзя вывести из текущего репозитория без документации владельца.

## Карта модулей и реализации

Приоритет: **P0** — препятствует получению достоверной картины/использованию; **P1** — основной рабочий процесс; **P2** — операционная аналитика/автоматизация. Оценка относится к следующему этапу, а не к уровню риска безопасности.

| Модуль | Существующий frontend | Существующий backend | Реальные API endpoints | Что отсутствует | Что необходимо реализовать | Приоритет |
|---|---|---|---|---|---|---|
| Dashboard | Экран, статические метрики `—`, демо-график, health status | Только `HealthView`; нет агрегатов | `GET /api/v1/health/` | Реальные KPI, график из данных, фильтры периода | Определить метрики и добавить агрегирующий read API; заменить demo values только после согласования формул | P1 |
| Клиенты | Маршрут `/customers`, общая заглушка | `Customer` + serializer, owner-scoped CRUD | `/api/v1/customers/` CRUD | Таблица, поиск/пагинация UI, карточка/форма, интеграция с запросами | Подключить typed query/mutation, формы, состояния загрузки/ошибки/пустого списка | P1 |
| Товары и каталог | `/products`, заглушка | `Product`, цена/SKU/активность | Нет | Serializer, permissions, ViewSet, CRUD UI | API каталога, фильтрация/поиск, ввод/валидация товара | P1 |
| Категории | Отдельного route нет; предполагаются внутри каталога | `Category`, parent self-FK | Нет | API и UI управления иерархией | Определить UX дерева и реализовать API/валидацию циклов/доступа | P1 |
| Склад и остатки | `/inventory`, заглушка | `Warehouse`, `StockMovement`; остаток выводится из журнала | Нет | API склада/движений/остатков, правила отрицательного остатка, списание/резервирование | Определить инварианты, агрегаты и транзакционные операции; связать продажу и stock ledger | P1 |
| Поставщики | Отдельной страницы нет | `Supplier`, FK на Product; Expense может ссылаться на Supplier | Нет | CRUD поставщика, доступ и frontend | Подключить справочник поставщиков; согласовать привязку к закупкам | P1 |
| Закупки | Нет | Модель закупки отсутствует | Нет | Заказ поставщику, строки, приёмка, цена себестоимости и складской приход | Спроектировать закупочный процесс и его транзакционную связь со StockMovement/Finance | P1 |
| Продажи | Sidebar и `/orders`; страница — заглушка; action только переходит на route | `Opportunity` CRM CRUD, но это не retail sale | `/api/v1/opportunities/` CRUD | POS/checkout, розничный workflow, API и UI | Разделить CRM pipeline и розничную продажу; определить оплату/остатки/возврат | P1 |
| Заказы | `/orders`, общая заглушка | `Order`/`OrderItem` модели, API отсутствует | Нет | CRUD, статусы и проведение, доступ к order item, отмена | API с транзакционными бизнес-правилами и защитой от чужих Customer/Product | P1 |
| Платежи | Специального интерфейса нет; общая finance заглушка | `Payment` + `FinancialTransaction` | Нет | API, статус/идемпотентность, связь с заказом и сверка суммы | Платёжный workflow и проверяемые invariants; интеграции оплаты только по отдельному ТЗ | P1 |
| Финансы | `/finance`, заглушка | `FinancialTransaction`, `Expense`, Payment details | Нет | API, отчётность, права доступа | Описать план счетов/валютные и кассовые правила, реализовать контролируемый ledger API | P1 |
| Гарантии | `/service`, единая заглушка | `Warranty` на `OrderItem` | Нет | Регистрация/поиск по serial, проверка срока, UI | API, серийный номер и правила гарантийного обслуживания | P2 |
| Ремонт и сервис | `/service`, заглушка | `RepairRequest` с Product/Contact/Warranty и статусами | Нет | API и UI переходов статуса/назначения | Сервисный workflow, права, проверки переходов и история статусов | P2 |
| Сотрудники и роли | `/settings` заглушка; header показывает статическую подпись «Администратор» | Django User/Group/Permission; model permissions на пяти CRUD API | Django `/admin/`; публичных employee API нет | Управление сотрудниками/группами в UI, scope организации | Определить роли и tenant policy; API создавать лишь после фиксации матрицы прав | P1 |
| Отчёты | `/reports`, заглушка | Отдельного отчётного API нет | Нет | KPI, фильтры, экспорт, отчётные запросы | Утвердить определения метрик/периодов и безопасные read-only агрегаты | P2 |
| Поиск | Поля поиска на module placeholder и header без handler | Общего Search endpoint нет; CRUD query filtering не заявлен | Нет | Сквозная/локальная фильтрация | Определить сущности, права и индексы; реализовать domain search API и UI | P2 |
| Уведомления Telegram | Кнопка bell показывает toast «Уведомлений пока нет» | `Notification` — внутренняя запись; нет Telegram provider | Нет | Bot, доставка, настройки/secret, подписки, retry, API статуса | Получить bot credentials у владельца и требования событий; спроектировать отправку/очередь/аудит | P2 |
| Интеграция StorePCShop.uz | Отдельного интеграционного UI/config нет | Нет connector/webhook/worker; есть только общая `IntegrationEvent` модель | Нет | Подтверждённый API контракт, credential storage, mapping, retries | Получить официальную документацию и scopes; затем согласовать направление, идемпотентность и мониторинг | P1 |
| История действий (Audit Log) | Нет UI | `AuditLog` модель/admin | Нет | Автоматическая запись, API, политика неизменяемости/retention | Подключить аудит к важным бизнес-командам с редактированием секретных/персональных полей и ограничением чтения | P2 |

## Рекомендуемый порядок реализации

1. **Утвердить правила доступа до расширения CRUD.** Решить, владелец ли записи пользователь или магазин/организация; определить совместный доступ сотрудников и группы. Текущая owner-фильтрация подходит для персональных данных одного владельца, но не для общей CRM сотрудников магазина.
2. **Зафиксировать retail-схему и инварианты:** Order ↔ Customer/Product, reservation/stock ledger, purchase ↔ supplier ↔ stock receipt, payment ↔ order ↔ ledger, возвраты и гарантия. Утвердить стратегию для миграций/данных перед реализацией; в аудите destructive migrations не выполнялись.
3. **Сначала минимальные API ядра:** категории/товары/склады/остатки/поставщики, затем заказы/позиции/проведение и платежи. Добавить тесты на транзакционность, cross-owner/tenant доступ и валидность ссылок.
4. **Подключить frontend:** общий `apiRequest` уже есть; добавить типизированные domain modules, queries/mutations и error boundary для DRF `error.details`; заменить заглушки реальными состояниями loading/empty/error. Удалять demo-график только при появлении подтверждённого endpoint.
5. **Аутентификация в SPA:** подключить refresh endpoint с корректной обработкой параллельных 401, истечения и очистки токенов; показывать реальные сведения текущего пользователя/прав. Сейчас сохранение refresh token не означает, что он используется.
6. **После основного процесса:** аудит действий, уведомления, отчёты, сквозной поиск и Telegram — каждый с явными владельцами событий, правами, retry и проверками.
7. **StorePCShop integration — только после получения настоящего контракта и доступов.** Зафиксировать sandbox contract tests до включения синхронизации production данных.

## Выполненные проверки аудита

| Проверка | Результат |
|---|---|
| `backend\.venv\Scripts\python.exe manage.py check` | Успешно: `System check identified no issues` |
| `backend\.venv\Scripts\python.exe -m pytest -q` | Успешно: **17 passed** (test-only конфигурация SQLite из `config/test_settings.py`) |
| `backend\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | Успешно: `No changes detected`; без изменения схемы |
| `frontend\npm run lint` | Успешно |
| `frontend\npm run build` | Успешно; есть предупреждения от комментариев-аннотаций Zod/Rollup, сборка завершилась |
| `frontend\npm run test:e2e` | Успешно: **2 passed** (login redirect и отображение dashboard при недоступном API) |
| PostgreSQL health probe | Успешно: `GET /api/v1/health/` → `200`, `database: ok` |
| `showmigrations --plan` | Обнаруженные миграции отмечены применёнными; миграции в аудите не применялись |

### Ограничения проверок

- Текущий E2E набор покрывает только login redirect и отображение Dashboard при API 503; функциональность domain страниц он не проверяет, так как её ещё нет.
- Pytest по умолчанию использует in-memory SQLite test settings; в предыдущей проверке тот же набор отдельно проходил на PostgreSQL test database. SQLite здесь тестовая среда, не runtime/production база.
- Health probe подтверждает доступ к PostgreSQL, но сам по себе не тестирует бизнес-операции.
- Production `manage.py check --deploy` ранее выдавал необязательное предупреждение `security.W021` про HSTS preload; включать preload без проверки всех доменов/поддоменов не рекомендуется.
