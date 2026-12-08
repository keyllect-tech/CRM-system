import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.businesses.models import Business
from apps.inventory.models import Category, Product
from apps.inventory.serializers import ProductSerializer
from apps.operations.models import IntegrationEvent


PROVIDER = "storepcshop.uz"
PRODUCT_EVENT = "catalog.product.imported"
CATEGORY_EVENT = "catalog.category.imported"


def read_rows(path):
    try:
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise CommandError(f"Cannot read catalog file {path.name}.") from exc
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise CommandError(f"{path.name} must contain an array of catalog records.")

    indexed = {}
    for row in rows:
        identity = row.get("id")
        if type(identity) is not int or identity <= 0 or identity in indexed:
            raise CommandError(f"{path.name} contains an invalid or duplicate website ID.")
        indexed[identity] = row
    return indexed


def record_import(business, kind, source_id, crm_id, data):
    IntegrationEvent.objects.create(
        business=business,
        provider=PROVIDER,
        event_type=kind,
        external_id=f"{kind}:{source_id}",
        status=IntegrationEvent.Status.SUCCEEDED,
        payload={"crm_id": crm_id, "storefront": data},
        processed_at=timezone.now(),
    )


class Command(BaseCommand):
    help = "Preview or import StorePCShop storefront catalog JSON without changing existing products or stock."

    def add_arguments(self, parser):
        parser.add_argument("--categories", required=True, type=Path)
        parser.add_argument("--products", required=True, type=Path)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        categories = read_rows(options["categories"])
        products = read_rows(options["products"])
        apply = options["apply"]
        businesses = Business.objects.filter(slug="storepcshop", is_active=True)
        if apply:
            businesses = businesses.select_for_update()
        business = businesses.first()
        if business is None:
            raise CommandError("The active StorePCShop business does not exist.")

        events = {
            event.external_id: event
            for event in IntegrationEvent.objects.filter(provider=PROVIDER)
        }
        category_map = {}
        new_categories = 0
        reused_categories = 0
        seen_names = set()
        for source_id, row in categories.items():
            name = row.get("name_ru")
            if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
                raise CommandError(f"Website category {source_id} has an invalid name.")
            name = name.strip()
            if name in seen_names:
                raise CommandError(f"Website category {source_id} has a duplicate name.")
            seen_names.add(name)
            event = events.get(f"{CATEGORY_EVENT}:{source_id}")
            if event is not None:
                category = Category.objects.filter(pk=event.payload.get("crm_id")).first()
                if event.business_id != business.pk or not category or category.business_id != business.pk:
                    raise CommandError(f"Website category {source_id} has a missing or foreign CRM category.")
                category_map[source_id] = category.pk
                reused_categories += 1
                continue
            category = Category.objects.filter(name=name).first()
            if category and category.business_id != business.pk:
                raise CommandError(f"Website category {source_id} conflicts with another business.")
            if category:
                reused_categories += 1
            else:
                new_categories += 1
                if apply:
                    category = Category.objects.create(
                        business=business, name=name, description=row.get("description_ru") or "",
                    )
            category_map[source_id] = category.pk if category else None
            if apply:
                record_import(business, CATEGORY_EVENT, source_id, category.pk, {
                    field: row[field] for field in ("slug", "name_uz", "description_uz", "is_active") if field in row
                })

        new_products = 0
        existing_products = 0
        for source_id, row in products.items():
            event = events.get(f"{PRODUCT_EVENT}:{source_id}")
            if event is not None:
                product = Product.objects.filter(pk=event.payload.get("crm_id"), business=business).first()
                if event.business_id != business.pk or product is None:
                    raise CommandError(f"Website product {source_id} has a missing or foreign CRM product.")
                existing_products += 1
                continue
            sku = f"STOREPCSHOP-{source_id}"
            if row.get("category_id") not in category_map:
                raise CommandError(f"Website product {source_id} references an unknown category.")
            images = row.get("images") or ([row["image"]] if row.get("image") else [])
            if not isinstance(images, list) or not all(isinstance(url, str) for url in images):
                raise CommandError(f"Website product {source_id} has an invalid image list.")
            uzs_price = row.get("price")
            use_usd = uzs_price in (None, 0, "0", "0.00") and row.get("price_usd") is not None
            serializer = ProductSerializer(data={
                "sku": sku,
                "name": row.get("name_ru"),
                "description": row.get("description_ru") or "",
                "category": category_map[row["category_id"]],
                "unit_price": row.get("price_usd") if use_usd else uzs_price,
                "currency": "USD" if use_usd else "UZS",
                "active": row.get("is_active", True),
                "specifications": row.get("specs") or {},
                "images": [
                    {"image_url": url, "position": position}
                    for position, url in enumerate(dict.fromkeys(images))
                ],
            })
            if not serializer.is_valid():
                raise CommandError(f"Website product {source_id} failed validation: {serializer.errors}")
            if apply:
                product = serializer.save(business=business)
                record_import(business, PRODUCT_EVENT, source_id, product.pk, {
                    field: row[field]
                    for field in (
                        "slug", "category_id", "name_uz", "description_uz", "brand",
                        "price", "price_usd", "old_price", "old_price_usd", "warranty_months",
                        "is_new", "is_featured", "is_weekly_offer", "characteristics", "images_detail",
                    )
                    if field in row
                })
            new_products += 1

        self.stdout.write(
            f"{'Applied' if apply else 'Preview'}: categories new={new_categories}, "
            f"reused={reused_categories}; products new={new_products}, "
            f"already imported={existing_products}. Stock was not copied."
        )
