# Резервное копирование и восстановление PostgreSQL

## Политика

До эксплуатации задайте владельца backup-процесса, RPO/RTO, retention, шифрование, место хранения и регулярное тестовое восстановление. Не считайте managed database backup достаточным, пока restore реально не проверен. Не храните backup в Git, в frontend artifacts или на том же диске без дополнительной копии.

## Создание backup

Для онлайн PostgreSQL используйте custom-format `pg_dump`; он не требует остановки PostgreSQL, но для консистентного переключения CRM перед финальным backup остановите записи:

```powershell
pg_dump -h <db-host> -p <db-port> -U <db-user> -d <db-name> -W -Fc -f .\storepcshop-YYYYMMDD-HHMM.dump
pg_restore --list .\storepcshop-YYYYMMDD-HHMM.dump
Get-FileHash .\storepcshop-YYYYMMDD-HHMM.dump -Algorithm SHA256
```

Пароль вводится в prompt, не передаётся параметром. При подключении к Koyeb установите `$env:PGSSLMODE = "require"` в текущей PowerShell-сессии. Не выводите connection URI.

Для этих команд требуются PostgreSQL client tools (`pg_dump`, `pg_restore`, `psql`). При проверке 4 ноября 2026 они в текущей Windows-среде не обнаружены, поэтому backup, list и restore фактически не выполнялись.

Для Koyeb Managed PostgreSQL дополнительно настройте встроенные автоматические backups/PITR и retention в текущей панели. Точные возможности зависят от выбранного региона/плана; подтвердите окно восстановления и стоимость до production.

## Восстановление только в отдельную пустую БД

1. Выберите новую пустую тестовую БД, проверьте endpoint/user/database и доступность backup.
2. Убедитесь, что backup читается командой `pg_restore --list`.
3. Восстановите без владельца/ACL и в одной транзакции:

   ```powershell
   $env:PGSSLMODE = "require"
   pg_restore -h <db-host> -p <db-port> -U <db-user> -d <new-empty-database> -W --no-owner --no-privileges --single-transaction .\storepcshop-YYYYMMDD-HHMM.dump
   ```

   `--single-transaction` не допускает частичного восстановления при ошибке; `--no-owner --no-privileges` избегают ссылок на роли исходного сервера. Не добавляйте `--clean` к существующей базе.
4. Проверьте миграции и данные:

   ```powershell
   python manage.py showmigrations
   python manage.py migrate --plan
   python manage.py migrate --check
   python manage.py check
   ```

   Если план содержит неприменённые миграции, не выполняйте `migrate` автоматически. Сверьте план с владельцем данных; `commerce.0003` блокирует удаление legacy order links, если они ещё используются.
5. Выполните SQL-проверку невалидированных FK и сравните counts основных таблиц:

   ```sql
   SELECT conrelid::regclass AS table_name, conname
   FROM pg_constraint
   WHERE contype = 'f' AND NOT convalidated;
   ```

6. Запустите backend на staging и проверьте `/api/v1/health/`, sign-in/refresh, RBAC и критичные операции только на тестовых данных.
7. Production recovery выполняйте отдельным change plan: остановить записи, выбрать согласованную точку восстановления, задеплоить совместимый код, проверить целостность и только затем вернуть трафик. Восстановление в production может потерять записи, сделанные после backup; требуется явное подтверждение владельца и план сверки/повторного ввода.

## Регулярная проверка

- Автоматизируйте backup и alert на пропуск/ошибку.
- Периодически восстановите архив в изолированную БД и измерьте RTO.
- Храните checksum отдельно от самого архива.
- Доступ к backup и connection credentials выдавайте по принципу минимальных привилегий.
- После переноса удаление исходной БД и backup выполняйте только по утверждённой retention policy и отдельному подтверждению.
