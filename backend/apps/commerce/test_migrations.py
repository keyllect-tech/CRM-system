import os

from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase


class OrderCounterpartyMigrationTests(TransactionTestCase):
    migrate_from = ("commerce", "0002_alter_order_currency")
    migrate_to = (
        "commerce",
        "0003_remove_order_contact_remove_order_organization_and_more",
    )

    def setUp(self):
        super().setUp()
        if os.environ.get("REQUIRE_POSTGRES_MIGRATION_TESTS") == "1":
            if connection.vendor != "postgresql":
                raise AssertionError("This migration verification requires PostgreSQL.")
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database()")
                database_name = cursor.fetchone()[0]
            if database_name == "storepcshop" or not database_name.startswith("test_"):
                raise AssertionError(
                    "Migration tests must use an isolated PostgreSQL test database."
                )

        executor = MigrationExecutor(connection)
        self.latest_targets = executor.loader.graph.leaf_nodes()
        target_before_business_seed = [
            ("activities", "0002_activity_business"),
            ("customers", "0002_customer_business"),
            ("finance", "0003_financialtransaction_business"),
            ("inventory", "0003_category_business_product_business_and_more"),
            ("operations", "0002_auditlog_business_integrationevent_business_and_more"),
            ("organizations", "0002_organization_business"),
            ("sales", "0002_opportunity_business"),
            ("service", "0002_repairrequest_business"),
            ("businesses", "0001_initial"),
        ]
        self.legacy_targets = target_before_business_seed + [self.migrate_from]
        self.migration_targets = target_before_business_seed + [self.migrate_to]
        self.fixtures = []
        executor.migrate(self.legacy_targets)
        self.legacy_apps = MigrationExecutor(connection).loader.project_state(
            self.legacy_targets
        ).apps
        order_model = self.legacy_apps.get_model("commerce", "Order")
        if not {"organization", "contact"}.issubset(
            {field.name for field in order_model._meta.fields}
        ):
            raise AssertionError(
                "Could not establish the historical commerce.0002 schema: "
                f"{[field.name for field in order_model._meta.fields]}"
            )

    def tearDown(self):
        applied = MigrationRecorder(connection).applied_migrations()
        apps = MigrationExecutor(connection).loader.project_state(
            self.migration_targets
            if ("commerce", self.migrate_to[1]) in applied
            else self.legacy_targets
        ).apps
        user_model = apps.get_model(*settings.AUTH_USER_MODEL.split("."))
        organization_model = apps.get_model("organizations", "Organization")
        contact_model = apps.get_model("organizations", "Contact")
        order_model = apps.get_model("commerce", "Order")
        for user_id, organization_id, contact_id, order_id in self.fixtures:
            order_model.objects.filter(pk=order_id).delete()
            contact_model.objects.filter(pk=contact_id).delete()
            organization_model.objects.filter(pk=organization_id).delete()
            user_model.objects.filter(pk=user_id).delete()
        MigrationExecutor(connection).migrate(self.latest_targets)
        super().tearDown()

    def _create_legacy_records(self, number, *, attach_links):
        user_label = settings.AUTH_USER_MODEL.split(".")
        user_model = self.legacy_apps.get_model(*user_label)
        user = user_model.objects.create_user(
            username=f"migration-{number.lower()}",
            password="migration-test-password",
        )
        business, _ = self.legacy_apps.get_model(
            "businesses", "Business"
        ).objects.get_or_create(
            slug="storepcshop",
            defaults={"name": "StorePCShop", "is_active": True},
        )
        organization_model = self.legacy_apps.get_model(
            "organizations", "Organization"
        )
        organization = organization_model.objects.create(
            name=f"Legacy organization {number}", owner=user, business=business
        )
        contact_model = self.legacy_apps.get_model("organizations", "Contact")
        contact = contact_model.objects.create(
            first_name="Legacy",
            last_name=f"Contact {number}",
            owner=user,
            organization=organization,
        )
        order_model = self.legacy_apps.get_model("commerce", "Order")
        order = order_model.objects.create(
            number=number,
            owner=user,
            organization=organization if attach_links else None,
            contact=contact if attach_links else None,
        )
        self.fixtures.append((user.pk, organization.pk, contact.pk, order.pk))
        return user, organization, contact, order

    def _order_columns(self):
        order_model = self.legacy_apps.get_model("commerce", "Order")
        with connection.cursor() as cursor:
            return {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, order_model._meta.db_table
                )
            }

    def _assert_legacy_links_unchanged(self, order_id, organization_id, contact_id):
        order_model = self.legacy_apps.get_model("commerce", "Order")
        organization_model = self.legacy_apps.get_model(
            "organizations", "Organization"
        )
        contact_model = self.legacy_apps.get_model("organizations", "Contact")
        order = order_model.objects.get(pk=order_id)
        self.assertEqual(order.organization_id, organization_id)
        self.assertEqual(order.contact_id, contact_id)
        self.assertEqual(
            organization_model.objects.get(pk=organization_id).name,
            f"Legacy organization {order.number}",
        )
        contact = contact_model.objects.get(pk=contact_id)
        self.assertEqual(contact.organization_id, organization_id)
        self.assertEqual(contact.last_name, f"Contact {order.number}")

    def test_linked_legacy_order_aborts_without_changing_schema_or_data(self):
        user, organization, contact, order = self._create_legacy_records(
            "LINKED-ORDER", attach_links=True
        )
        legacy_columns = self._order_columns()

        for _ in range(2):
            with self.assertRaisesRegex(
                RuntimeError, "must be migrated to customers"
            ):
                MigrationExecutor(connection).migrate(self.migration_targets)

            self.assertFalse(
                MigrationRecorder(connection).migration_qs.filter(
                    app="commerce", name=self.migrate_to[1]
                ).exists()
            )
            self.assertEqual(self._order_columns(), legacy_columns)
            self._assert_legacy_links_unchanged(
                order.pk, organization.pk, contact.pk
            )

    def test_empty_legacy_links_migrate_and_repeated_target_is_harmless(self):
        user, organization, contact, order = self._create_legacy_records(
            "UNLINKED-ORDER", attach_links=False
        )

        MigrationExecutor(connection).migrate(self.migration_targets)
        migrated_apps = MigrationExecutor(connection).loader.project_state(
            self.migration_targets
        ).apps
        migrated_order = migrated_apps.get_model("commerce", "Order").objects.get(
            pk=order.pk
        )
        self.assertIsNone(migrated_order.customer_id)
        self.assertEqual(migrated_order.number, "UNLINKED-ORDER")

        order_table = migrated_order._meta.db_table
        with connection.cursor() as cursor:
            order_columns = {
                column.name
                for column in connection.introspection.get_table_description(
                    cursor, order_table
                )
            }
            table_names = set(connection.introspection.table_names(cursor))
        self.assertIn("customer_id", order_columns)
        self.assertNotIn("organization_id", order_columns)
        self.assertNotIn("contact_id", order_columns)
        self.assertIn("organizations_organization", table_names)
        self.assertIn("organizations_contact", table_names)

        MigrationExecutor(connection).migrate(self.migration_targets)
        migrated_order = migrated_apps.get_model(
            "commerce", "Order"
        ).objects.get(pk=order.pk)
        self.assertIsNone(migrated_order.customer_id)
        self.assertEqual(migrated_order.number, "UNLINKED-ORDER")

        organization_model = migrated_apps.get_model(
            "organizations", "Organization"
        )
        contact_model = migrated_apps.get_model("organizations", "Contact")
        self.assertEqual(
            organization_model.objects.get(pk=organization.pk).name,
            "Legacy organization UNLINKED-ORDER",
        )
        self.assertEqual(
            contact_model.objects.get(pk=contact.pk).organization_id,
            organization.pk,
        )
