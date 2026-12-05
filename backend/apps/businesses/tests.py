from unittest.mock import Mock
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Q
from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.activities.models import Activity
from apps.businesses.models import Business, BusinessMembership
from apps.customers.models import Customer
from apps.organizations.models import Contact, Organization
from apps.sales.models import Opportunity


class BusinessMembershipApiTests(TestCase):
    def setUp(self):
        self.business, _ = Business.objects.get_or_create(
            slug="storepcshop", defaults={"name": "StorePCShop"}
        )
        self.admin = self._create_member("admin", BusinessMembership.Role.ADMIN)
        self.manager = self._create_member("manager", BusinessMembership.Role.MANAGER)
        self.cashier = self._create_member("cashier", BusinessMembership.Role.CASHIER)
        self.storekeeper = self._create_member(
            "storekeeper", BusinessMembership.Role.STOREKEEPER
        )
        self.admin_client = APIClient()
        self.admin_client.force_authenticate(self.admin)

    def _create_member(self, username, role, *, active=True):
        user = get_user_model().objects.create_user(
            username=username, password="V3ry-Strong!test-passphrase-2026"
        )
        BusinessMembership.objects.create(
            business=self.business, user=user, role=role, is_active=active
        )
        return user

    def test_admin_lists_and_creates_employees_without_granting_django_admin(self):
        list_response = self.admin_client.get(reverse("employee-list"))
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(list_response.data["count"], 4)

        response = self.admin_client.post(
            reverse("employee-list"),
            {
                "username": "new-employee",
                "first_name": "New",
                "last_name": "Employee",
                "email": "new@example.com",
                "password": "V3ry-Strong!test-passphrase-2026",
                "role": BusinessMembership.Role.CASHIER,
                "business": "00000000-0000-0000-0000-000000000001",
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        new_user = get_user_model().objects.get(username="new-employee")
        membership = BusinessMembership.objects.get(user=new_user)
        self.assertEqual(membership.business, self.business)
        self.assertEqual(membership.role, BusinessMembership.Role.CASHIER)
        self.assertFalse(new_user.is_staff)
        self.assertFalse(new_user.is_superuser)
        self.assertNotEqual(new_user.password, "V3ry-Strong!test-passphrase-2026")

    def test_admin_can_read_financial_transactions(self):
        response = self.admin_client.get(reverse("financial-transaction-list"))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["count"], 0)

    def test_finance_capabilities_allow_manager_reads_but_restrict_expense_creation(self):
        manager_client = APIClient()
        manager_client.force_authenticate(self.manager)
        url = reverse("financial-transaction-list")

        self.assertEqual(manager_client.get(url).status_code, 200)
        self.assertEqual(manager_client.post(url, {}, format="json").status_code, 403)

        cashier_client = APIClient()
        cashier_client.force_authenticate(self.cashier)
        self.assertEqual(cashier_client.get(url).status_code, 403)

    @patch(
        "apps.businesses.management.commands.bootstrap_store_admin.getpass",
        side_effect=[
            "V3ry-Strong!bootstrap-passphrase-2026",
            "V3ry-Strong!bootstrap-passphrase-2026",
        ],
    )
    @patch(
        "builtins.input",
        side_effect=["first-store-admin", "First", "Admin", "first@example.test"],
    )
    def test_bootstrap_command_creates_first_admin_only_without_an_active_admin(
        self, _input, _password
    ):
        admin_membership = BusinessMembership.objects.get(user=self.admin)
        admin_membership.is_active = False
        admin_membership.save(update_fields=["is_active"])
        call_command("bootstrap_store_admin")

        user = get_user_model().objects.get(username="first-store-admin")
        membership = BusinessMembership.objects.get(user=user, business=self.business)
        self.assertEqual(membership.role, BusinessMembership.Role.ADMIN)
        self.assertTrue(membership.is_active)
        self.assertTrue(user.check_password("V3ry-Strong!bootstrap-passphrase-2026"))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    @patch(
        "apps.businesses.management.commands.bootstrap_store_admin.getpass",
        side_effect=["V3ry-Strong!bootstrap-passphrase-2026"] * 2,
    )
    @patch(
        "builtins.input",
        side_effect=["second-admin", "Second", "Admin", "second@example.test"],
    )
    def test_bootstrap_command_refuses_when_an_active_admin_exists(
        self, _input, _password
    ):
        with self.assertRaisesMessage(
            CommandError, "An active StorePCShop administrator already exists"
        ):
            call_command("bootstrap_store_admin")
        self.assertFalse(
            get_user_model().objects.filter(username="second-admin").exists()
        )

    def test_employee_creation_rejects_weak_passwords(self):
        response = self.admin_client.post(
            reverse("employee-list"),
            {
                "username": "weak-password-user",
                "password": "password",
                "role": BusinessMembership.Role.CASHIER,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            get_user_model().objects.filter(username="weak-password-user").exists()
        )

    def test_admin_can_change_employee_role_and_deactivate_membership(self):
        membership = BusinessMembership.objects.get(user=self.cashier)
        detail_url = reverse("employee-detail", args=[membership.pk])

        changed = self.admin_client.patch(
            detail_url, {"role": BusinessMembership.Role.MANAGER}, format="json"
        )
        self.assertEqual(changed.status_code, 200, changed.data)
        membership.refresh_from_db()
        self.assertEqual(membership.role, BusinessMembership.Role.MANAGER)

        deactivated = self.admin_client.delete(detail_url)
        self.assertEqual(deactivated.status_code, 204)
        membership.refresh_from_db()
        self.assertFalse(membership.is_active)
        self.assertTrue(get_user_model().objects.get(pk=self.cashier.pk).is_active)

    def test_non_admin_roles_cannot_manage_employees(self):
        for user in (self.manager, self.cashier, self.storekeeper):
            with self.subTest(role=user.username):
                client = APIClient()
                client.force_authenticate(user)
                self.assertEqual(client.get(reverse("employee-list")).status_code, 403)
                self.assertEqual(
                    client.post(
                        reverse("employee-list"),
                        {"username": "forbidden"},
                        format="json",
                    ).status_code,
                    403,
                )

    def test_manager_cannot_promote_self_or_change_another_admin(self):
        client = APIClient()
        client.force_authenticate(self.manager)
        manager_membership = BusinessMembership.objects.get(user=self.manager)
        admin_membership = BusinessMembership.objects.get(user=self.admin)

        self_promotion = client.patch(
            reverse("employee-detail", args=[manager_membership.pk]),
            {"role": BusinessMembership.Role.ADMIN},
            format="json",
        )
        other_admin_change = client.patch(
            reverse("employee-detail", args=[admin_membership.pk]),
            {"role": BusinessMembership.Role.MANAGER},
            format="json",
        )
        self.assertEqual(self_promotion.status_code, 403)
        self.assertEqual(other_admin_change.status_code, 403)
        manager_membership.refresh_from_db()
        admin_membership.refresh_from_db()
        self.assertEqual(manager_membership.role, BusinessMembership.Role.MANAGER)
        self.assertEqual(admin_membership.role, BusinessMembership.Role.ADMIN)

    def test_inactive_membership_and_user_are_denied(self):
        inactive_member = self._create_member(
            "inactive-member", BusinessMembership.Role.CASHIER, active=False
        )
        inactive_user = self._create_member(
            "inactive-user", BusinessMembership.Role.MANAGER
        )
        inactive_user.is_active = False
        inactive_user.save(update_fields=["is_active"])

        for user in (inactive_member, inactive_user):
            with self.subTest(user=user.username):
                client = APIClient()
                client.force_authenticate(user)
                self.assertEqual(client.get(reverse("current_profile")).status_code, 403)
                self.assertEqual(client.get(reverse("customer-list")).status_code, 403)

    def test_admin_cannot_change_own_role_or_membership_status(self):
        membership = BusinessMembership.objects.get(user=self.admin)
        response = self.admin_client.patch(
            reverse("employee-detail", args=[membership.pk]),
            {"role": BusinessMembership.Role.CASHIER},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        membership.refresh_from_db()
        self.assertEqual(membership.role, BusinessMembership.Role.ADMIN)

    def test_members_share_business_data_but_cannot_access_another_business(self):
        shared_customer = Customer.objects.create(
            business=self.business, owner=self.admin, name="Shared"
        )
        other_business = Business.objects.create(name="Other", slug="other-business")
        Customer.objects.create(
            business=other_business, owner=self.admin, name="Private"
        )

        cashier_client = APIClient()
        cashier_client.force_authenticate(self.cashier)
        response = cashier_client.get(reverse("customer-list"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], shared_customer.pk)

    def test_other_business_records_are_hidden_from_all_existing_detail_actions(self):
        other_business = Business.objects.create(name="Other", slug="other-business")
        other_customer = Customer.objects.create(
            business=other_business, owner=self.admin, name="Private"
        )
        organization = Organization.objects.create(
            business=other_business, owner=self.admin, name="Private Org"
        )
        contact = Contact.objects.create(
            organization=organization,
            owner=self.admin,
            first_name="Private",
            last_name="Contact",
        )
        opportunity = Opportunity.objects.create(
            business=other_business,
            organization=organization,
            primary_contact=contact,
            owner=self.admin,
            name="Private Opportunity",
        )
        activity = Activity.objects.create(
            business=other_business,
            organization=organization,
            contact=contact,
            opportunity=opportunity,
            owner=self.admin,
            kind=Activity.Kind.CALL,
            subject="Private Activity",
            occurred_at="2026-11-02T10:00:00Z",
        )
        detail_paths = [
            ("customer-detail", other_customer.pk),
            ("organization-detail", organization.pk),
            ("contact-detail", contact.pk),
            ("opportunity-detail", opportunity.pk),
            ("activity-detail", activity.pk),
        ]
        for route_name, pk in detail_paths:
            with self.subTest(route=route_name):
                url = reverse(route_name, args=[pk])
                self.assertEqual(self.admin_client.get(url).status_code, 404)
                self.assertEqual(
                    self.admin_client.patch(url, {"name": "Changed"}, format="json").status_code,
                    404,
                )
                self.assertEqual(self.admin_client.delete(url).status_code, 404)

    def test_existing_crm_endpoints_enforce_business_role_capabilities(self):
        test_cases = [
            (self.admin, "customer-list", 200),
            (self.manager, "customer-list", 200),
            (self.cashier, "customer-list", 200),
            (self.storekeeper, "customer-list", 403),
            (self.manager, "organization-list", 403),
            (self.cashier, "organization-list", 403),
            (self.manager, "opportunity-list", 200),
            (self.cashier, "opportunity-list", 403),
            (self.manager, "activity-list", 403),
            (self.cashier, "activity-list", 200),
        ]
        for user, route_name, expected_status in test_cases:
            with self.subTest(user=user.username, route=route_name):
                client = APIClient()
                client.force_authenticate(user)
                self.assertEqual(client.get(reverse(route_name)).status_code, expected_status)

    def test_related_objects_from_another_business_are_rejected_on_write(self):
        other_business = Business.objects.create(name="Other", slug="other-business")
        foreign_org = Organization.objects.create(
            business=other_business, owner=self.admin, name="Foreign Org"
        )
        foreign_contact = Contact.objects.create(
            organization=foreign_org,
            owner=self.admin,
            first_name="Foreign",
            last_name="Contact",
        )
        contact_response = self.admin_client.post(
            reverse("contact-list"),
            {
                "organization": foreign_org.pk,
                "first_name": "Invalid",
                "last_name": "Contact",
            },
            format="json",
        )
        opportunity_response = self.admin_client.post(
            reverse("opportunity-list"),
            {
                "name": "Cross-business opportunity",
                "organization": foreign_org.pk,
                "primary_contact": foreign_contact.pk,
            },
            format="json",
        )
        self.assertEqual(contact_response.status_code, 400)
        self.assertEqual(opportunity_response.status_code, 400)
        self.assertEqual(Opportunity.objects.filter(business=self.business).count(), 0)

    def test_client_cannot_assign_crm_record_to_another_business(self):
        other_business = Business.objects.create(name="Other", slug="other-business")
        response = self.admin_client.post(
            reverse("customer-list"),
            {"name": "Scoped by server", "business": str(other_business.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        customer = Customer.objects.get(pk=response.data["id"])
        self.assertEqual(customer.business, self.business)
        patch_response = self.admin_client.patch(
            reverse("customer-detail", args=[customer.pk]),
            {"business": str(other_business.pk)},
            format="json",
        )
        self.assertEqual(patch_response.status_code, 200, patch_response.data)
        customer.refresh_from_db()
        self.assertEqual(customer.business, self.business)

    def test_employee_creation_ignores_submitted_business_and_privilege_fields(self):
        other_business = Business.objects.create(name="Other", slug="other-business")
        response = self.admin_client.post(
            reverse("employee-list"),
            {
                "username": "scoped-cashier",
                "password": "V3ry-Strong!test-passphrase-2026",
                "role": BusinessMembership.Role.CASHIER,
                "business": str(other_business.pk),
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        user = get_user_model().objects.get(username="scoped-cashier")
        membership = BusinessMembership.objects.get(user=user)
        self.assertEqual(membership.business, self.business)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_profile_and_current_business_are_membership_scoped(self):
        profile = self.admin_client.get(reverse("current_profile"))
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.data["role"], BusinessMembership.Role.ADMIN)
        self.assertEqual(profile.data["business"]["slug"], "storepcshop")

        current_business = self.admin_client.get(reverse("current_business"))
        self.assertEqual(current_business.status_code, 200)
        self.assertEqual(current_business.data["id"], str(self.business.pk))

    def test_unauthenticated_requests_receive_401(self):
        self.assertEqual(
            APIClient().get(reverse("employee-list")).status_code, 401
        )

    def test_user_without_membership_cannot_obtain_tokens_or_use_api(self):
        user = get_user_model().objects.create_user(
            username="no-membership", password="V3ry-Strong!test-passphrase-2026"
        )
        client = APIClient()
        token_response = client.post(
            reverse("token_obtain_pair"),
            {"username": user.username, "password": "V3ry-Strong!test-passphrase-2026"},
            format="json",
        )
        self.assertEqual(token_response.status_code, 403)

        client.force_authenticate(user)
        self.assertEqual(client.get(reverse("current_business")).status_code, 403)

    def test_refresh_token_is_revoked_when_membership_is_deactivated(self):
        response = self.admin_client.post(
            reverse("token_obtain_pair"),
            {"username": self.admin.username, "password": "V3ry-Strong!test-passphrase-2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        BusinessMembership.objects.filter(user=self.admin).update(is_active=False)

        refresh_response = APIClient().post(
            reverse("token_refresh"),
            {"refresh": response.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_inactive_django_user_cannot_refresh_an_existing_token(self):
        response = self.admin_client.post(
            reverse("token_obtain_pair"),
            {"username": self.admin.username, "password": "V3ry-Strong!test-passphrase-2026"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        get_user_model().objects.filter(pk=self.admin.pk).update(is_active=False)

        refresh_response = APIClient().post(
            reverse("token_refresh"),
            {"refresh": response.data["refresh"]},
            format="json",
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_django_admin_requires_active_business_admin_membership(self):
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.save(update_fields=["is_staff", "is_superuser"])
        staff_client = APIClient()
        staff_client.force_login(self.admin)
        self.assertEqual(staff_client.get("/admin/").status_code, 200)

        self.manager.is_staff = True
        self.manager.save(update_fields=["is_staff"])
        non_admin_client = APIClient()
        non_admin_client.force_login(self.manager)
        self.assertEqual(non_admin_client.get("/admin/").status_code, 403)

        BusinessMembership.objects.filter(user=self.admin).update(is_active=False)
        self.assertEqual(staff_client.get("/admin/").status_code, 403)

    def test_django_admin_rejects_authenticated_user_without_membership(self):
        user = self._create_member(
            "staff-without-membership", BusinessMembership.Role.CASHIER
        )
        BusinessMembership.objects.filter(user=user).delete()
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        client = Client()
        client.force_login(user)
        self.assertEqual(client.get("/admin/").status_code, 403)

    def test_order_migration_refuses_to_drop_existing_counterparty_links(self):
        from importlib import import_module

        migration = import_module(
            "apps.commerce.migrations."
            "0003_remove_order_contact_remove_order_organization_and_more"
        )
        queryset = Mock()
        queryset.using.return_value = queryset
        queryset.filter.return_value = queryset
        queryset.exists.return_value = True
        order_model = Mock(objects=queryset)
        historical_apps = Mock()
        historical_apps.get_model.return_value = order_model
        schema_editor = Mock()

        with self.assertRaisesRegex(RuntimeError, "must be migrated to customers"):
            migration.prevent_order_relationship_loss(historical_apps, schema_editor)

        queryset.filter.assert_called_once_with(
            Q(organization__isnull=False) | Q(contact__isnull=False)
        )
        queryset.exists.return_value = False
        self.assertIsNone(
            migration.prevent_order_relationship_loss(historical_apps, schema_editor)
        )
