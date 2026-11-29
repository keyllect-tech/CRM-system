from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from apps.businesses.models import Business, BusinessMembership
from apps.inventory.models import Category, Product, Warehouse


class CatalogApiTests(APITestCase):
    def setUp(self):
        self.business = Business.objects.get(slug="storepcshop")
        self.admin = self._member("catalog-admin", BusinessMembership.Role.ADMIN)
        self.manager = self._member("catalog-manager", BusinessMembership.Role.MANAGER)
        self.cashier = self._member("catalog-cashier", BusinessMembership.Role.CASHIER)
        self.storekeeper = self._member(
            "catalog-storekeeper", BusinessMembership.Role.STOREKEEPER
        )
        self.client = APIClient()

    def _member(self, username, role):
        user = get_user_model().objects.create_user(
            username=username, password="D0nt-use-this-test-password!"
        )
        BusinessMembership.objects.create(
            business=self.business, user=user, role=role
        )
        return user

    def test_manager_creates_product_and_cashier_can_only_read_it(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            reverse("product-list"),
            {
                "sku": "CATALOG-001",
                "name": "Business laptop",
                "unit_price": "1250.00",
                "purchase_price": "1000.00",
                "currency": "USD",
                "barcode": "123456789",
                "specifications": {"memory": "16 GB"},
                "images": [
                    {
                        "image_url": "https://cdn.example.test/laptop.png",
                        "alt_text": "Laptop",
                        "position": 0,
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        product_id = response.data["id"]

        self.client.force_authenticate(self.cashier)
        listed = self.client.get(reverse("product-list"), {"search": "Business"})
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["count"], 1)
        self.assertEqual(listed.data["results"][0]["id"], product_id)
        forbidden = self.client.post(
            reverse("product-list"),
            {"sku": "NO-ACCESS", "name": "No access", "unit_price": "1.00"},
            format="json",
        )
        self.assertEqual(forbidden.status_code, 403)

    def test_product_archive_is_soft_and_preserves_history_relationship(self):
        product = Product.objects.create(
            business=self.business,
            sku="ARCHIVE-001",
            name="Archived item",
            unit_price="10.00",
        )
        self.client.force_authenticate(self.admin)
        response = self.client.delete(
            reverse("product-detail", args=[product.pk])
        )
        self.assertEqual(response.status_code, 204)
        product.refresh_from_db()
        self.assertFalse(product.active)
        self.assertTrue(Product.objects.filter(pk=product.pk).exists())

    def test_manager_can_update_local_product_but_cannot_access_another_business(self):
        product = Product.objects.create(
            business=self.business,
            sku="UPDATE-LOCAL-001",
            name="Local product",
            unit_price="10.00",
        )
        other_business = Business.objects.create(
            name="Other product business", slug="other-product-business"
        )
        foreign_product = Product.objects.create(
            business=other_business,
            sku="UPDATE-FOREIGN-001",
            name="Foreign product",
            unit_price="20.00",
        )
        self.client.force_authenticate(self.manager)

        updated = self.client.patch(
            reverse("product-detail", args=[product.pk]),
            {"name": "Updated product", "unit_price": "12.50"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.data["name"], "Updated product")
        self.assertEqual(updated.data["unit_price"], "12.50")

        own_detail = self.client.get(reverse("product-detail", args=[product.pk]))
        self.assertEqual(own_detail.status_code, 200)
        foreign_detail = self.client.get(
            reverse("product-detail", args=[foreign_product.pk])
        )
        self.assertEqual(foreign_detail.status_code, 404)

    def test_product_rejects_unsupported_currency_before_database_write(self):
        self.client.force_authenticate(self.manager)
        response = self.client.post(
            reverse("product-list"),
            {
                "sku": "INVALID-CURRENCY",
                "name": "Invalid currency",
                "unit_price": "10.00",
                "currency": "EUR",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Product.objects.filter(sku="INVALID-CURRENCY").exists())

    def test_category_parent_and_product_links_cannot_cross_business(self):
        other_business = Business.objects.create(
            name="Other catalog business", slug="other-catalog-business"
        )
        foreign_category = Category.objects.create(
            business=other_business, name="Foreign category"
        )
        self.client.force_authenticate(self.manager)

        bad_category = self.client.post(
            reverse("category-list"),
            {"name": "Local child", "parent": foreign_category.pk},
            format="json",
        )
        self.assertEqual(bad_category.status_code, 400)

        bad_product = self.client.post(
            reverse("product-list"),
            {
                "sku": "FOREIGN-CATEGORY",
                "name": "Bad relation",
                "unit_price": "1.00",
                "category": foreign_category.pk,
            },
            format="json",
        )
        self.assertEqual(bad_product.status_code, 400)
        self.assertFalse(Product.objects.filter(sku="FOREIGN-CATEGORY").exists())

    def test_storekeeper_cannot_manage_catalog_but_can_list_products(self):
        self.client.force_authenticate(self.storekeeper)
        listed = self.client.get(reverse("product-list"))
        self.assertEqual(listed.status_code, 200)
        created = self.client.post(
            reverse("product-list"),
            {"sku": "STOREKEEPER-CREATE", "name": "Forbidden", "unit_price": "1"},
            format="json",
        )
        self.assertEqual(created.status_code, 403)
