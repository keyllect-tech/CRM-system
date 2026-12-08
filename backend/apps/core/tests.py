import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.utils import DatabaseError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework.throttling import AnonRateThrottle

from apps.activities.models import Activity
from apps.businesses.models import Business, BusinessMembership
from apps.commerce.models import Order, OrderItem
from apps.customers.models import Customer
from apps.finance.models import Expense, Payment
from apps.inventory.models import Product, StockMovement
from apps.organizations.models import Contact, Organization
from apps.sales.models import Opportunity
from config import settings


class DjangoSettingsEnvironmentTests(SimpleTestCase):
    def run_settings_import(self, *, debug: bool):
        environment = os.environ.copy()
        for name in (
            "DJANGO_DEBUG",
            "DJANGO_SECRET_KEY",
            "DJANGO_ALLOWED_HOSTS",
            "DATABASE_URL",
            "POSTGRES_PASSWORD",
        ):
            environment.pop(name, None)
        environment.update(
            {
                "DJANGO_SKIP_ROOT_ENV_FILE": "1",
                "DJANGO_SETTINGS_MODULE": "config.settings",
                "DJANGO_DEBUG": str(debug).lower(),
            }
        )
        if not debug:
            environment.update(
                {
                    "DATABASE_URL": (
                        "postgresql://test:test@127.0.0.1:5432/test?sslmode=require"
                    ),
                    "DJANGO_ALLOWED_HOSTS": "localhost",
                }
            )
        return subprocess.run(
            [
                sys.executable,
                "-c",
                "from django.conf import settings; "
                "assert settings.DEBUG is " + str(debug) + "; "
                "assert settings.SECRET_KEY; "
                "print('settings-loaded')",
            ],
            capture_output=True,
            check=False,
            env=environment,
            text=True,
        )

    def test_debug_mode_loads_without_secret_key(self):
        result = self.run_settings_import(debug=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("settings-loaded", result.stdout)

    def test_production_mode_requires_secret_key(self):
        result = self.run_settings_import(debug=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn(
            "DJANGO_SECRET_KEY must be configured when DJANGO_DEBUG is disabled.",
            result.stderr,
        )


class PublicEndpointTests(SimpleTestCase):
    def setUp(self):
        self.client = APIClient()

    def test_test_endpoint_is_public(self):
        response = self.client.get("/api/v1/test/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")

    @patch("apps.core.views.connection")
    def test_root_health_endpoint_reports_database_status(self, connection):
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok", "database": "ok"})

    @patch("apps.core.views.connection")
    def test_health_endpoint_reports_database_status(self, connection):
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok", "database": "ok"})

    @patch("apps.core.views.connection")
    def test_health_uses_its_own_rate_limit(self, connection):
        address = "192.0.2.10"
        anon = AnonRateThrottle()
        cache_key = anon.cache_format % {"scope": anon.scope, "ident": address}
        cache.set(cache_key, [anon.timer()] * anon.num_requests, anon.duration)
        self.addCleanup(cache.delete, cache_key)
        connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)

        self.assertEqual(self.client.get("/api/v1/test/", REMOTE_ADDR=address).status_code, 429)
        self.assertEqual(self.client.get("/health/", REMOTE_ADDR=address).status_code, 200)

    @patch("apps.core.views.connection")
    def test_health_reports_database_failure(self, connection):
        connection.cursor.side_effect = DatabaseError("database down")
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.data,
            {"status": "unhealthy", "database": "unavailable"},
        )
        self.assertNotIn(b"database down", response.content)


class StagingDatabaseCheckCommandTests(SimpleTestCase):
    staging_database = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "storepcshop_staging",
        "USER": "storepcshop_staging_user",
        "HOST": "staging-fixture.pg.koyeb.app",
        "PORT": "5432",
        "OPTIONS": {"sslmode": "require"},
    }

    def test_check_confirms_target_tls_and_postgresql_version_without_writes(self):
        with (
            patch(
                "django.conf.settings.DATABASES",
                {"default": self.staging_database},
            ),
            patch(
                "apps.core.management.commands.check_staging_db.connection"
            ) as connection,
            patch.dict(
                os.environ, {"DJANGO_SETTINGS_MODULE": "config.staging_settings"}
            ),
            patch.dict(os.environ, {"STAGING_DB_HOST": self.staging_database["HOST"]}),
        ):
            connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (
                "storepcshop_staging",
                "storepcshop_staging_user",
                "PostgreSQL 18.6",
                5432,
                False,
                180004,
            )
            connection.connection.pgconn.ssl_in_use = True
            output = StringIO()
            call_command("check_staging_db", stdout=output)

        query = (
            connection.cursor.return_value.__enter__.return_value.execute.call_args.args[0]
        )
        self.assertTrue(query.lstrip().startswith("SELECT"))
        self.assertIn("PostgreSQL 18", output.getvalue())
        self.assertIn("TLS enabled on the client connection", output.getvalue())
        self.assertIn("pg_stat_ssl=False", output.getvalue())
        self.assertNotIn("password", output.getvalue().lower())
        self.assertNotIn(".pg.koyeb.app", output.getvalue())

    def test_check_rejects_connection_without_client_tls(self):
        with (
            patch(
                "django.conf.settings.DATABASES",
                {"default": self.staging_database},
            ),
            patch(
                "apps.core.management.commands.check_staging_db.connection"
            ) as connection,
            patch.dict(
                os.environ, {"DJANGO_SETTINGS_MODULE": "config.staging_settings"}
            ),
            patch.dict(os.environ, {"STAGING_DB_HOST": self.staging_database["HOST"]}),
        ):
            connection.cursor.return_value.__enter__.return_value.fetchone.return_value = (
                "storepcshop_staging",
                "storepcshop_staging_user",
                "PostgreSQL 18.6",
                5432,
                False,
                180004,
            )
            connection.connection.pgconn.ssl_in_use = False

            with self.assertRaisesRegex(CommandError, "client TLS is not active"):
                call_command("check_staging_db")

    @patch("apps.core.management.commands.check_staging_db.connection")
    def test_check_refuses_host_mismatch_without_connecting(self, connection):
        with (
            patch(
                "django.conf.settings.DATABASES",
                {"default": self.staging_database},
            ),
            patch.dict(
                os.environ,
                {
                    "DJANGO_SETTINGS_MODULE": "config.staging_settings",
                    "STAGING_DB_HOST": "other-fixture.pg.koyeb.app",
                },
            ),
        ):
            with self.assertRaisesMessage(
                CommandError, "database configuration is not the approved staging target"
            ):
                call_command("check_staging_db")

        connection.cursor.assert_not_called()

    @patch("apps.core.management.commands.check_staging_db.connection")
    def test_check_refuses_non_staging_settings_without_connecting(self, connection):
        with patch.dict(os.environ, {"DJANGO_SETTINGS_MODULE": "config.settings"}):
            with self.assertRaisesMessage(
                CommandError, "use --settings=config.staging_settings"
            ):
                call_command("check_staging_db")

        connection.cursor.assert_not_called()


class RetailSchemaTests(SimpleTestCase):
    def test_database_url_builds_postgresql_settings_with_ssl(self):
        database = settings.build_database_config(
            "postgresql://crm_user:encoded%40password@db.example:5432/storedb",
            debug=False,
        )

        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["NAME"], "storedb")
        self.assertEqual(database["USER"], "crm_user")
        self.assertEqual(database["PASSWORD"], "encoded@password")
        self.assertEqual(database["HOST"], "db.example")
        self.assertEqual(database["PORT"], "5432")
        self.assertEqual(database["OPTIONS"]["sslmode"], "require")
        self.assertTrue(database["CONN_HEALTH_CHECKS"])

    def test_database_url_preserves_strict_ssl_mode(self):
        database = settings.build_database_config(
            "postgres://crm_user:password@db.example/storedb?sslmode=verify-full",
            debug=False,
        )

        self.assertEqual(database["OPTIONS"]["sslmode"], "verify-full")

    def test_production_database_url_rejects_disabled_ssl(self):
        with self.assertRaisesRegex(RuntimeError, "must require PostgreSQL SSL"):
            settings.build_database_config(
                "postgres://crm_user:password@db.example/storedb?sslmode=disable",
                debug=False,
            )

    def test_production_database_url_rejects_missing_credentials(self):
        with self.assertRaisesRegex(RuntimeError, "must include PostgreSQL credentials"):
            settings.build_database_config(
                "postgres://db.example/storedb",
                debug=False,
            )

    def test_production_database_url_rejects_insecure_ssl_modes(self):
        for sslmode in ("prefer", "allow"):
            with self.subTest(sslmode=sslmode):
                with self.assertRaisesRegex(RuntimeError, "must require PostgreSQL SSL"):
                    settings.build_database_config(
                        f"postgres://crm_user:password@db.example/storedb?sslmode={sslmode}",
                        debug=False,
                    )

    def test_database_url_rejects_non_postgresql_schemes(self):
        with self.assertRaisesRegex(RuntimeError, "PostgreSQL scheme"):
            settings.build_database_config("sqlite:///db.sqlite3", debug=False)

    def test_production_secret_strength_guard(self):
        from config.settings import is_strong_secret_key

        self.assertFalse(is_strong_secret_key("short"))
        self.assertFalse(is_strong_secret_key("django-insecure-" + "x" * 60))
        self.assertTrue(is_strong_secret_key("aB3!strong-random-secret-value-that-is-at-least-50-characters-long"))

    def test_requested_retail_models_are_registered(self):
        from django.apps import apps

        expected = {
            "Customer", "Category", "Supplier", "Product", "Warehouse", "StockMovement",
            "Order", "OrderItem", "Payment", "Expense", "FinancialTransaction",
            "Warranty", "RepairRequest", "Notification", "AuditLog", "IntegrationEvent",
        }
        registered = {model.__name__ for model in apps.get_models()}
        self.assertTrue(expected.issubset(registered))

    def test_payment_and_expense_details_share_transaction_amount(self):
        self.assertTrue(Payment._meta.get_field("transaction").one_to_one)
        self.assertTrue(Expense._meta.get_field("transaction").one_to_one)
        self.assertNotIn("amount", {field.name for field in Payment._meta.fields})
        self.assertNotIn("amount", {field.name for field in Expense._meta.fields})

    def test_inventory_and_order_totals_are_not_stored_redundantly(self):
        self.assertNotIn("stock_quantity", {field.name for field in Product._meta.fields})
        self.assertIn("product", {field.name for field in StockMovement._meta.fields})
        self.assertIn("unit_price", {field.name for field in OrderItem._meta.fields})
        self.assertNotIn("total", {field.name for field in Order._meta.fields})

    def test_roles_and_permissions_reuse_django_auth(self):
        from django.contrib.auth.models import Group, Permission

        self.assertEqual(Group._meta.app_label, "auth")
        self.assertEqual(Permission._meta.app_label, "auth")

    def test_root_env_file_loads_without_overriding_process_environment(self):
        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(settings, "BASE_DIR", Path(r"C:\project\backend")),
            patch.object(Path, "is_file", return_value=True),
            patch.object(
                Path,
                "read_text",
                return_value='CRM_ROOT_ENV_TEST="from-file"\nexport CRM_ROOT_ENV_EXISTING=from-file\n',
            ),
        ):
            os.environ.pop("CRM_ROOT_ENV_TEST", None)
            os.environ["CRM_ROOT_ENV_EXISTING"] = "from-process"
            settings.load_root_env_file()
            self.assertEqual(os.environ["CRM_ROOT_ENV_TEST"], "from-file")
            self.assertEqual(os.environ["CRM_ROOT_ENV_EXISTING"], "from-process")


class JwtAndRoleTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="staff", password="Strong-test-password-2026"
        )
        self.client = APIClient()
        self.business, _ = Business.objects.get_or_create(
            slug="storepcshop", defaults={"name": "StorePCShop"}
        )
        BusinessMembership.objects.create(
            business=self.business, user=self.user, role=BusinessMembership.Role.ADMIN
        )

    def test_unauthenticated_requests_are_rejected(self):
        response = self.client.get(reverse("customer-list"))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_authenticated_user_with_membership_can_access_permitted_api(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(reverse("customer-list"))
        self.assertEqual(response.status_code, 200)

    def test_jwt_token_obtain_and_refresh_rotation_blacklists_old_refresh(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {"username": "staff", "password": "Strong-test-password-2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        Customer.objects.create(
            name="JWT-accessible customer", owner=self.user, business=self.business
        )
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {response.data['access']}"
        )
        protected = self.client.get(reverse("customer-list"))
        self.assertEqual(protected.status_code, 200)
        self.assertEqual(protected.data["count"], 1)

        old_refresh = response.data["refresh"]

        refreshed = self.client.post(
            reverse("token_refresh"), {"refresh": old_refresh}, format="json"
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertNotEqual(refreshed.data["refresh"], old_refresh)

        replay = self.client.post(
            reverse("token_refresh"), {"refresh": old_refresh}, format="json"
        )
        self.assertEqual(replay.status_code, 401)


class ExistingApiCrudTests(TestCase):
    resources = (
        ("customer", Customer),
        ("organization", Organization),
        ("contact", Contact),
        ("opportunity", Opportunity),
        ("activity", Activity),
    )

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="crm-staff", password="Strong-test-password-2026"
        )
        self.other_user = get_user_model().objects.create_user(
            username="other-staff", password="Strong-test-password-2026"
        )
        self.business, _ = Business.objects.get_or_create(
            slug="storepcshop", defaults={"name": "StorePCShop"}
        )
        BusinessMembership.objects.create(
            business=self.business, user=self.user, role=BusinessMembership.Role.ADMIN
        )
        BusinessMembership.objects.create(
            business=self.business, user=self.other_user, role=BusinessMembership.Role.MANAGER
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _create_related_records(self, owner):
        organization = Organization.objects.create(
            name=f"Org {owner.username}", owner=owner, business=self.business
        )
        contact = Contact.objects.create(
            organization=organization,
            first_name="Amina",
            last_name="Buyer",
            owner=owner,
        )
        return organization, contact

    def _create_payload(self, resource, owner):
        if resource == "customer":
            return {"kind": "individual", "name": "Retail Customer"}
        if resource == "organization":
            return {"name": "Retail Organization"}
        organization, contact = self._create_related_records(owner)
        if resource == "contact":
            return {
                "organization": organization.pk,
                "first_name": "Amina",
                "last_name": "Buyer",
            }
        if resource == "opportunity":
            return {
                "name": "Computer order",
                "organization": organization.pk,
                "primary_contact": contact.pk,
                "amount": "1250000.00",
            }
        return {
            "kind": "call",
            "subject": "Customer call",
            "organization": organization.pk,
            "contact": contact.pk,
            "occurred_at": "2026-11-02T10:00:00Z",
        }

    def _put_payload(self, resource, instance):
        if resource == "customer":
            return {
                "kind": instance.kind,
                "name": "Updated customer",
                "phone": "+998901234567",
                "email": "",
                "address": "",
                "notes": "",
            }
        if resource == "organization":
            return {"name": "Updated organization", "website": "", "phone": ""}
        if resource == "contact":
            return {
                "organization": instance.organization_id,
                "first_name": "Updated",
                "last_name": "Buyer",
                "email": "",
                "phone": "",
                "title": "",
            }
        if resource == "opportunity":
            return {
                "name": "Updated opportunity",
                "organization": instance.organization_id,
                "primary_contact": instance.primary_contact_id,
                "stage": "qualified",
                "amount": "2000000.00",
                "expected_close_date": None,
            }
        return {
            "kind": instance.kind,
            "subject": "Updated activity",
            "description": "",
            "organization": instance.organization_id,
            "contact": instance.contact_id,
            "opportunity": instance.opportunity_id,
            "occurred_at": "2026-11-03T10:00:00Z",
        }

    @staticmethod
    def _patch_payload(resource):
        fields = {
            "customer": {"name": "Patched customer"},
            "organization": {"name": "Patched organization"},
            "contact": {"first_name": "Patched"},
            "opportunity": {"name": "Patched opportunity"},
            "activity": {"subject": "Patched activity"},
        }
        return fields[resource]

    def test_existing_model_viewsets_support_list_create_retrieve_put_patch_delete(self):
        for resource, model in self.resources:
            with self.subTest(resource=resource):
                list_url = reverse(f"{resource}-list")
                create_response = self.client.post(
                    list_url, self._create_payload(resource, self.user), format="json"
                )
                self.assertEqual(create_response.status_code, 201, create_response.data)
                instance_id = create_response.data["id"]
                detail_url = reverse(f"{resource}-detail", args=[instance_id])

                self.assertEqual(self.client.get(list_url).status_code, 200)
                self.assertEqual(self.client.get(detail_url).status_code, 200)

                put_response = self.client.put(
                    detail_url,
                    self._put_payload(resource, model.objects.get(pk=instance_id)),
                    format="json",
                )
                self.assertEqual(put_response.status_code, 200, put_response.data)

                patch_response = self.client.patch(
                    detail_url, self._patch_payload(resource), format="json"
                )
                self.assertEqual(patch_response.status_code, 200, patch_response.data)

                delete_response = self.client.delete(detail_url)
                self.assertEqual(delete_response.status_code, 204)
                self.assertFalse(model.objects.filter(pk=instance_id).exists())

    def test_business_scope_shares_records_between_members(self):
        customer = Customer.objects.create(
            name="Shared customer", owner=self.other_user, business=self.business
        )
        detail_url = reverse("customer-detail", args=[customer.pk])

        self.assertEqual(self.client.get(detail_url).status_code, 200)
        self.assertEqual(self.client.get(reverse("customer-list")).data["count"], 1)

        no_permissions_user = get_user_model().objects.create_user(username="no-perms")
        self.client.force_authenticate(no_permissions_user)
        self.assertEqual(self.client.get(reverse("customer-list")).status_code, 403)

    def test_related_objects_from_another_business_are_rejected(self):
        other_business = Business.objects.create(name="Other", slug="other")
        other_organization = Organization.objects.create(
            name="Other business", owner=self.other_user, business=other_business
        )
        response = self.client.post(
            reverse("contact-list"),
            {"organization": other_organization.pk, "first_name": "Wrong", "last_name": "Owner"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_invalid_input_returns_field_errors(self):
        response = self.client.post(
            reverse("customer-list"), {"kind": "individual", "name": ""}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.data["success"])
        self.assertIn("name", response.data["error"]["details"])

    def test_opportunity_rejects_contact_from_another_organization(self):
        organization, _ = self._create_related_records(self.user)
        other_organization = Organization.objects.create(
            name="Unrelated organization", owner=self.user, business=self.business
        )
        foreign_contact = Contact.objects.create(
            organization=other_organization,
            first_name="Wrong",
            last_name="Organization",
            owner=self.user,
        )
        response = self.client.post(
            reverse("opportunity-list"),
            {
                "name": "Invalid opportunity",
                "organization": organization.pk,
                "primary_contact": foreign_contact.pk,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("primary_contact", response.data["error"]["details"])
