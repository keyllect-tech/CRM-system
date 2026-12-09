from django.db import transaction
from rest_framework import serializers

from apps.inventory.models import (
    CatalogPhoto,
    Category,
    Product,
    ProductImage,
    StockMovement,
    Supplier,
    Warehouse,
)
from apps.inventory.photos import CatalogPhotoField, MAX_PRODUCT_PHOTOS, uploaded_photo_url


class CategorySerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()
    photos = serializers.ListField(child=CatalogPhotoField(), max_length=1, required=False, write_only=True)
    remove_photo = serializers.BooleanField(required=False, write_only=True)

    class Meta:
        model = Category
        fields = ["id", "name", "description", "parent", "photo_url", "photos", "remove_photo"]
        read_only_fields = ["id"]

    def get_photo_url(self, category):
        return uploaded_photo_url(category, self.context.get("request"))

    @transaction.atomic
    def create(self, validated_data):
        photos = validated_data.pop("photos", [])
        validated_data.pop("remove_photo", None)
        category = super().create(validated_data)
        if photos:
            CatalogPhoto.objects.create(category=category, data=photos[0])
        return category

    @transaction.atomic
    def update(self, category, validated_data):
        photos = validated_data.pop("photos", [])
        remove = validated_data.pop("remove_photo", False)
        category = super().update(category, validated_data)
        if photos or remove:
            CatalogPhoto.objects.filter(category=category).delete()
            category.uploaded_photo = None
        if photos:
            CatalogPhoto.objects.create(category=category, data=photos[0])
        return category

    def validate_parent(self, parent):
        if parent is None:
            return None
        business_id = self.context["request"].business_membership.business_id
        if parent.business_id != business_id:
            raise serializers.ValidationError("Родительская категория из другого бизнеса.")
        if self.instance:
            ancestors = dict(Category.objects.filter(business_id=business_id).values_list("id", "parent_id"))
            seen = {self.instance.pk}
            ancestor_id = parent.pk
            while ancestor_id is not None:
                if ancestor_id in seen:
                    raise serializers.ValidationError("Выберите категорию вне редактируемой ветки.")
                seen.add(ancestor_id)
                ancestor_id = ancestors.get(ancestor_id)
        return parent


class StorefrontCategorySerializer(serializers.ModelSerializer):
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = ["id", "name", "parent", "photo_url"]

    def get_photo_url(self, category):
        return uploaded_photo_url(category, self.context.get("request"))


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = [
            "id", "name", "contact_name", "email", "phone", "website", "notes",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "image_url", "alt_text", "position"]
        read_only_fields = ["id"]

    def validate_image_url(self, value):
        if not value.lower().startswith("https://"):
            raise serializers.ValidationError("Для изображения требуется HTTPS URL.")
        return value

    def to_representation(self, instance):
        result = super().to_representation(instance)
        result["image_url"] = uploaded_photo_url(instance, self.context.get("request")) or instance.image_url
        return result


class ProductSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, required=False)
    photos = serializers.ListField(
        child=CatalogPhotoField(), max_length=MAX_PRODUCT_PHOTOS, required=False, write_only=True,
    )
    remove_image_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, write_only=True,
    )
    currency = serializers.ChoiceField(
        choices=["UZS", "USD"], required=False, default="UZS"
    )
    available_stock = serializers.IntegerField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "sku", "name", "description", "category", "supplier",
            "unit_price", "purchase_price", "currency", "barcode",
            "specifications", "active", "show_in_storefront", "images", "photos", "remove_image_ids", "available_stock",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "available_stock", "created_at", "updated_at"]

    def validate(self, attrs):
        if "images" in attrs and (attrs.get("photos") or attrs.get("remove_image_ids")):
            raise serializers.ValidationError("Загрузите файлы отдельно от списка ссылок.")
        request = self.context.get("request")
        if request is None:
            return attrs
        business = request.business_membership.business
        for field in ("category", "supplier"):
            instance = attrs.get(field)
            if instance and instance.business_id != business.pk:
                raise serializers.ValidationError(
                    {field: "Связанная запись относится к другому бизнесу."}
                )
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        images = validated_data.pop("images", [])
        photos = validated_data.pop("photos", [])
        validated_data.pop("remove_image_ids", None)
        product = super().create(validated_data)
        self._save_images(product, images)
        self._append_uploads(product, photos, 0)
        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        images = validated_data.pop("images", None)
        uploads = validated_data.pop("photos", [])
        remove_ids = set(validated_data.pop("remove_image_ids", []))
        Product.objects.select_for_update().only("pk").get(pk=instance.pk)
        instance.refresh_from_db()
        product = super().update(instance, validated_data)
        if images is not None:
            self._replace_links(product, images)
        if uploads or remove_ids:
            existing = list(product.images.order_by("position", "id"))
            kept = [image for image in existing if image.pk not in remove_ids]
            if uploads and len(kept) + len(uploads) > MAX_PRODUCT_PHOTOS:
                raise serializers.ValidationError("Для товара можно выбрать до 8 фотографий.")
            product.images.filter(pk__in=remove_ids).delete()
            reordered = []
            for position, image in enumerate(kept):
                if image.position != position:
                    image.position = position
                    reordered.append(image)
            ProductImage.objects.bulk_update(reordered, ["position"])
            self._append_uploads(product, uploads, len(kept))
        return product

    @staticmethod
    def _save_images(product, images):
        ProductImage.objects.bulk_create(
            [ProductImage(product=product, **image) for image in images]
        )

    def _replace_links(self, product, images):
        uploaded = {
            uploaded_photo_url(image, self.context.get("request")): image
            for image in product.images.filter(uploaded_photo__isnull=False)
            .select_related("uploaded_photo").defer("uploaded_photo__data")
        }
        kept_ids = []
        new_links = []
        for fields in images:
            existing = uploaded.pop(fields["image_url"], None)
            if existing:
                existing.alt_text = fields.get("alt_text", "")
                existing.position = fields.get("position", 0)
                existing.save(update_fields=["alt_text", "position"])
                kept_ids.append(existing.pk)
            else:
                new_links.append(fields)
        product.images.exclude(pk__in=kept_ids).delete()
        self._save_images(product, new_links)

    @staticmethod
    def _append_uploads(product, photos, next_position):
        for position, data in enumerate(photos, start=next_position):
            image = ProductImage.objects.create(product=product, image_url="", position=position, alt_text=product.name)
            CatalogPhoto.objects.create(product_image=image, data=data)


class StorefrontProductSerializer(serializers.ModelSerializer):
    category_id = serializers.IntegerField(read_only=True)
    category = serializers.CharField(source="category.name", allow_null=True)
    images = serializers.SerializerMethodField()
    available_stock = serializers.IntegerField()

    class Meta:
        model = Product
        fields = [
            "id", "name", "description", "category", "category_id", "unit_price", "currency",
            "images", "available_stock", "specifications",
        ]

    def get_images(self, product):
        request = self.context.get("request")
        return [uploaded_photo_url(image, request) or image.image_url for image in product.images.all()]


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ["id", "name", "code", "address", "active", "created_at"]


class StockMovementSerializer(serializers.ModelSerializer):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    source_warehouse_name = serializers.CharField(
        source="source_warehouse.name", read_only=True
    )
    destination_warehouse_name = serializers.CharField(
        source="destination_warehouse.name", read_only=True
    )

    class Meta:
        model = StockMovement
        fields = [
            "id", "product", "product_sku", "product_name", "kind", "quantity",
            "source_warehouse", "source_warehouse_name", "destination_warehouse",
            "destination_warehouse_name", "unit_cost", "reference", "note",
            "created_by", "occurred_at", "created_at",
        ]
        read_only_fields = ["id", "created_by", "occurred_at", "created_at"]
        extra_kwargs = {"quantity": {"min_value": 1}}

    def validate(self, attrs):
        business = self.context["request"].business_membership.business
        product = attrs["product"]
        if product.business_id != business.pk:
            raise serializers.ValidationError(
                {"product": "Товар относится к другому бизнесу."}
            )
        for field in ("source_warehouse", "destination_warehouse"):
            warehouse = attrs.get(field)
            if warehouse and warehouse.business_id != business.pk:
                raise serializers.ValidationError(
                    {field: "Склад относится к другому бизнесу."}
                )
        source = attrs.get("source_warehouse")
        destination = attrs.get("destination_warehouse")
        kind = attrs["kind"]
        valid = {
            StockMovement.Kind.RECEIPT: not source and bool(destination),
            StockMovement.Kind.ISSUE: bool(source) and not destination,
            StockMovement.Kind.TRANSFER: bool(source and destination and source != destination),
            StockMovement.Kind.ADJUSTMENT: bool(source) ^ bool(destination),
        }
        if not valid.get(kind, False):
            raise serializers.ValidationError(
                {"kind": "Склады не соответствуют типу движения."}
            )
        return attrs
