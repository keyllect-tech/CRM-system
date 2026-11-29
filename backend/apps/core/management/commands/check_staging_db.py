import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection


EXPECTED_DATABASE = "storepcshop_staging"
EXPECTED_USER = "storepcshop_staging_user"


class Command(BaseCommand):
    help = "Check the approved Koyeb staging PostgreSQL connection using read-only queries."

    def handle(self, *args, **options):
        if os.environ.get("DJANGO_SETTINGS_MODULE") != "config.staging_settings":
            raise CommandError(
                "Refusing connection check: use --settings=config.staging_settings."
            )

        database = settings.DATABASES["default"]
        expected_host = os.environ.get("STAGING_DB_HOST", "").strip()
        if (
            database["ENGINE"] != "django.db.backends.postgresql"
            or database["NAME"] != EXPECTED_DATABASE
            or database["USER"] != EXPECTED_USER
            or not expected_host.lower().endswith(".pg.koyeb.app")
            or database["HOST"] != expected_host
            or database["PORT"] != "5432"
            or database.get("OPTIONS", {}).get("sslmode") != "require"
        ):
            raise CommandError(
                "Refusing connection check: database configuration is not the approved staging target."
            )

        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT current_database(), current_user, version(),
                           inet_server_port(),
                           (SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()),
                           current_setting('server_version_num')::integer
                    """
                )
                (
                    database_name,
                    database_user,
                    server_version,
                    port,
                    server_ssl,
                    version_num,
                ) = cursor.fetchone()
            client_ssl = connection.connection.pgconn.ssl_in_use
        except DatabaseError as exc:
            raise CommandError(
                "Could not connect to staging PostgreSQL. Verify the staging credentials, "
                "network access, and Koyeb database status; connection details were omitted."
            ) from exc

        mismatches = []
        if database_name != EXPECTED_DATABASE:
            mismatches.append(f"database={database_name!r}, expected {EXPECTED_DATABASE!r}")
        if database_user != EXPECTED_USER:
            mismatches.append(f"user={database_user!r}, expected {EXPECTED_USER!r}")
        if port != 5432:
            mismatches.append(f"port={port!r}, expected 5432")
        if version_num // 10000 != 18:
            mismatches.append(
                f"PostgreSQL major={version_num // 10000}, expected 18"
            )
        if client_ssl is not True:
            mismatches.append("client TLS is not active (libpq ssl_in_use is false)")

        if mismatches:
            raise CommandError(
                "Staging connection verification failed: "
                + "; ".join(mismatches)
                + f". pg_stat_ssl for backend: {server_ssl!r}."
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Staging PostgreSQL 18 connection verified: {database_name}, "
                f"user {database_user}, port {port}, "
                f"sslmode={database['OPTIONS']['sslmode']}, "
                f"TLS enabled on the client connection. PostgreSQL "
                f"pg_stat_ssl={server_ssl!r}. No data was changed."
            )
        )
