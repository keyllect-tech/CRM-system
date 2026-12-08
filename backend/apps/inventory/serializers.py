from django.db import transaction
from rest_framework import serializers

from apps.inventory.models import (
    Category,
    Product,
    ProductImage,
    StockMovement,
    Supplier,
    Warehouse,
)


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "description", "parent"]
        read_only_fields = ["id"]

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
    class Meta:
        model = Category
        fields = ["id", "name", "parent"]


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


class ProductSerializer(serializers.ModelSerializer):
    images = ProductImageSerializer(many=True, required=False)
    currency = serializers.ChoiceField(
        choices=["UZS", "USD"], required=False, default="UZS"
    )
    available_stock = serializers.IntegerField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "sku", "name", "description", "category", "supplier",
            "unit_price", "purchase_price", "currency", "barcode",
            "specifications", "active", "show_in_storefront", "images", "available_stock",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "available_stock", "created_at", "updated_at"]

    def validate(self, attrs):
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
        product = super().create(validated_data)
        self._save_images(product, images)
        return product

    @transaction.atomic
    def update(self, instance, validated_data):
        images = validated_data.pop("images", None)
        product = super().update(instance, validated_data)
        if images is not None:
            product.images.all().delete()
            self._save_images(product, images)
        return product

    @staticmethod
    def _save_images(product, images):
        ProductImage.objects.bulk_create(
            [ProductImage(product=product, **image) for image in images]
        )


class StorefrontProductSerializer(serializers.ModelSerializer):
    category_id = serializers.IntegerField(read_only=True)
    category = serializers.CharField(source="category.name", allow_null=True)
    images = serializers.SlugRelatedField(many=True, read_only=True, slug_field="image_url")
    available_stock = serializers.IntegerField()

    class Meta:
        model = Product
        fields = [
            "id", "name", "description", "category", "category_id", "unit_price", "currency",
            "images", "available_stock", "specifications",
        ]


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
