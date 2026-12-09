import json
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from apps.businesses.models import Business, BusinessMembership
from apps.inventory.models import CatalogPhoto, Category, Product, Warehouse
from apps.operations.models import IntegrationEvent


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

    @staticmethod
    def _image(name="photo.png", color="red"):
        buffer = BytesIO()
        Image.new("RGB", (48, 32), color=color).save(buffer, format="PNG")
        return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")

    @override_settings(
        STOREFRONT_CATALOG_ENABLED=True, SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=["crm.example.test"],
    )
    def test_catalog_file_uploads_are_served_and_can_be_replaced_or_removed(self):
        self.client = APIClient(HTTP_HOST="crm.example.test")
        self.client.force_authenticate(self.manager)
        category = self.client.post(reverse("category-list"), {
            "payload": json.dumps({"name": "Images from disk"}),
            "photos": [self._image()],
        }, format="multipart", secure=True)
        self.assertEqual(category.status_code, 201, category.data)
        category_url = reverse("category-detail", args=[category.data["id"]])
        photos = [self._image("front.png"), self._image("back.png", color="blue")]
        product = self.client.post(reverse("product-list"), {
            "payload": json.dumps({
                "sku": "FILE-PHOTOS", "name": "Uploaded product", "unit_price": "250.00",
                "category": category.data["id"], "show_in_storefront": True,
            }),
            "photos": photos,
        }, format="multipart", secure=True)
        self.assertEqual(product.status_code, 201, product.data)
        first, second = product.data["images"]
        first_path = urlsplit(first["image_url"]).path
        old_category_photo = urlsplit(category.data["photo_url"]).path
        guest = APIClient(HTTP_HOST="crm.example.test")
        public_product = guest.get(reverse("storefront-catalog"), secure=True).data["results"][0]
        self.assertEqual(public_product["images"], [first["image_url"], second["image_url"]])
        public_category = guest.get(reverse("storefront-categories"), secure=True).data["results"][0]
        self.assertEqual(public_category["photo_url"], category.data["photo_url"])
        for url in [old_category_photo, first_path]:
            image = guest.get(url)
            self.assertEqual(image.status_code, 200)
            self.assertEqual(image["Content-Type"], "image/webp")
            self.assertEqual(Image.open(BytesIO(image.content)).size, (48, 32))

        detail = reverse("product-detail", args=[product.data["id"]])
        legacy_edit = self.client.patch(detail, {
            "unit_price": "260.00", "images": [first, second],
        }, format="json", secure=True)
        self.assertEqual(legacy_edit.status_code, 200, legacy_edit.data)
        self.assertEqual(legacy_edit.data["images"], [first, second])
        product_edit = self.client.patch(detail, {
            "payload": json.dumps({"remove_image_ids": [first["id"]]}),
            "photos": [self._image("new.png")],
        }, format="multipart", secure=True)
        self.assertEqual(product_edit.status_code, 200, product_edit.data)
        self.assertEqual(product_edit.data["images"][0]["id"], second["id"])
        self.assertEqual(product_edit.data["images"][0]["image_url"], second["image_url"])
        self.assertEqual(guest.get(first_path).status_code, 404)

        replaced = self.client.patch(category_url, {
            "payload": "{}", "photos": [self._image(color="blue")],
        }, format="multipart", secure=True)
        self.assertEqual(replaced.status_code, 200, replaced.data)
        self.assertNotEqual(replaced.data["photo_url"], category.data["photo_url"])
        self.assertEqual(guest.get(old_category_photo).status_code, 404)
        removed = self.client.patch(category_url, {"remove_photo": True}, format="json", secure=True)
        self.assertIsNone(removed.data["photo_url"])
        self.assertEqual(CatalogPhoto.objects.count(), 2)

    def test_invalid_or_unauthorized_upload_never_creates_catalog_data(self):
        self.client.force_authenticate(self.manager)
        data = {
            "payload": json.dumps({"sku": "BAD-FILE", "name": "Bad file", "unit_price": "1.00"}),
            "photos": [self._image(), SimpleUploadedFile("fake.png", b"not a picture", "image/png")],
        }
        response = self.client.post(reverse("product-list"), data, format="multipart")
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Product.objects.filter(sku="BAD-FILE").exists())
        self.assertFalse(CatalogPhoto.objects.exists())

        self.client.force_authenticate(self.cashier)
        response = self.client.post(reverse("category-list"), {
            "payload": json.dumps({"name": "Unauthorized picture"}), "photos": [self._image()],
        }, format="multipart")
        self.assertEqual(response.status_code, 403, response.data)
        self.assertFalse(Category.objects.filter(name="Unauthorized picture").exists())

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

    def test_storefront_import_previews_then_saves_products_once(self):
        categories = [{"id": 7, "name_ru": "Website catalog", "slug": "website-catalog"}]
        products = [{
            "id": 42,
            "category_id": 7,
            "slug": "website-product",
            "name_ru": "Website product",
            "name_uz": "Mahsulot",
            "price": 1250000,
            "stock": 99,
            "images": ["https://example.test/product.jpg"],
        }]
        with TemporaryDirectory() as directory:
            category_file = Path(directory) / "categories.json"
            product_file = Path(directory) / "products.json"
            category_file.write_text(json.dumps(categories), encoding="utf-8")
            product_file.write_text(json.dumps(products), encoding="utf-8")
            options = {"categories": category_file, "products": product_file, "stdout": StringIO()}

            call_command("import_storefront_catalog", **options)
            self.assertFalse(Product.objects.filter(sku="STOREPCSHOP-42").exists())
            self.assertFalse(IntegrationEvent.objects.filter(provider="storepcshop.uz").exists())

            call_command("import_storefront_catalog", apply=True, **options)
            product = Product.objects.get(sku="STOREPCSHOP-42")
            self.assertEqual(product.images.get().image_url, "https://example.test/product.jpg")
            product.name = "Edited in CRM"
            product.save(update_fields=["name"])
            call_command("import_storefront_catalog", apply=True, **options)

            products.append({"id": 43, "category_id": 999, "name_ru": "Invalid product", "price": 1})
            product_file.write_text(json.dumps(products), encoding="utf-8")
            with self.assertRaises(CommandError):
                call_command("import_storefront_catalog", apply=True, **options)

        self.client.force_authenticate(self.admin)
        response = self.client.get(reverse("product-detail", args=[product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["name"], "Edited in CRM")
        self.assertEqual(response.data["unit_price"], "1250000.00")
        self.assertEqual(response.data["available_stock"], 0)
        self.assertEqual(Product.objects.filter(sku__startswith="STOREPCSHOP-").count(), 1)

    @override_settings(STOREFRONT_CATALOG_ENABLED=False)
    def test_storefront_is_disabled_until_configured(self):
        self.assertEqual(self.client.get(reverse("storefront-catalog")).status_code, 404)

    @override_settings(STOREFRONT_CATALOG_ENABLED=True)
    def test_only_published_active_products_show_on_storefront_with_public_fields(self):
        other_business = Business.objects.create(name="Other store", slug="other-store")
        for business, sku, active in (
            (self.business, "SITE-ARCHIVED", False),
            (other_business, "SITE-OTHER", True),
        ):
            Product.objects.create(
                business=business, sku=sku, name=sku, unit_price="10.00",
                active=active, show_in_storefront=True,
            )
        visible = Product.objects.create(
            business=self.business, sku="SITE-PUBLISHED", name="For sale",
            unit_price="12.00", purchase_price="4.00", barcode="private-code",
        )
        self.assertEqual(self.client.get(reverse("storefront-catalog")).data["count"], 0)

        self.client.force_authenticate(self.manager)
        change = self.client.patch(
            reverse("product-detail", args=[visible.pk]),
            {"show_in_storefront": True, "unit_price": "13.00"}, format="json",
        )
        self.assertEqual(change.status_code, 200)

        public = APIClient().get(reverse("storefront-catalog"))
        self.assertEqual(public.status_code, 200)
        self.assertIn("no-store", public["Cache-Control"])
        self.assertEqual(public.data["count"], 1)
        self.assertEqual(public.data["results"][0], {
            "id": visible.pk, "name": "For sale", "description": "", "category": None,
            "category_id": None, "unit_price": "13.00", "currency": "UZS", "images": [],
            "available_stock": 0, "specifications": {},
        })

        self.assertEqual(self.client.delete(reverse("product-detail", args=[visible.pk])).status_code, 204)
        self.assertEqual(APIClient().get(reverse("storefront-catalog")).data["count"], 0)

    @override_settings(STOREFRONT_CATALOG_ENABLED=True)
    def test_seller_manages_and_filters_a_catalog_branch_without_creating_cycles(self):
        self.client.force_authenticate(self.manager)
        category_url = reverse("category-list")
        root = self.client.post(category_url, {"name": "Computers", "description": "Private"}, format="json")
        self.assertEqual(root.status_code, 201)
        child = self.client.post(category_url, {"name": "Portable", "parent": root.data["id"]}, format="json")
        self.assertEqual(child.status_code, 201)
        leaf = self.client.post(category_url, {"name": "Gaming", "parent": child.data["id"]}, format="json")
        self.assertEqual(leaf.status_code, 201)
        foreign = Business.objects.create(name="Other category business", slug="other-category-business")
        Category.objects.create(business=foreign, name="Foreign-only category")

        product = self.client.post(reverse("product-list"), {
            "name": "Gaming laptop", "sku": "CATEGORY-BRANCH-01",
            "unit_price": "1000.00", "category": leaf.data["id"],
        }, format="json")
        self.assertEqual(product.status_code, 201)
        self.assertEqual(self.client.get(reverse("product-list"), {"category": root.data["id"]}).data["count"], 1)

        root_url = reverse("category-detail", args=[root.data["id"]])
        self.assertEqual(self.client.patch(root_url, {"parent": leaf.data["id"]}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(root_url, {"parent": root.data["id"]}, format="json").status_code, 400)
        self.assertIsNone(Category.objects.get(pk=root.data["id"]).parent_id)

        guest = APIClient().get(reverse("storefront-categories"))
        self.assertEqual(guest.status_code, 200)
        self.assertEqual(guest.data["count"], 3)
        self.assertIn({
            "id": leaf.data["id"], "name": "Gaming", "parent": child.data["id"], "photo_url": None,
        }, guest.data["results"])
        self.assertNotIn("description", guest.data["results"][0])

        moved = self.client.patch(reverse("category-detail", args=[leaf.data["id"]]), {
            "name": "Gaming laptops", "parent": None,
        }, format="json")
        self.assertEqual(moved.status_code, 200)
        self.assertEqual(self.client.get(reverse("product-list"), {"category": root.data["id"]}).data["count"], 0)
        saved = Product.objects.get(pk=product.data["id"])
        self.assertEqual(saved.category_id, leaf.data["id"])
