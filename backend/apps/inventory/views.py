import json

from django.conf import settings
from django.db import transaction
from django.db.models import (
    IntegerField,
    OuterRef,
    Prefetch,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import generics, mixins, status, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.businesses.models import Business
from apps.businesses.permissions import HasBusinessCapability
from apps.inventory.models import (
    Category,
    Product,
    ProductImage,
    StockMovement,
    Supplier,
    Warehouse,
)
from apps.inventory.serializers import (
    CategorySerializer,
    ProductSerializer,
    StockMovementSerializer,
    StorefrontCategorySerializer,
    StorefrontProductSerializer,
    SupplierSerializer,
    WarehouseSerializer,
)
from apps.operations.models import AuditLog


@method_decorator(never_cache, name="dispatch")
class StorefrontCategoryList(generics.ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = StorefrontCategorySerializer

    def get_queryset(self):
        if not settings.STOREFRONT_CATALOG_ENABLED:
            raise NotFound()
        return Category.objects.filter(
            business__slug="storepcshop", business__is_active=True,
        ).select_related("uploaded_photo").defer("uploaded_photo__data").order_by("name", "id")


def category_branch(business, category_id):
    children = {}
    for item_id, parent_id in Category.objects.filter(business=business).values_list("id", "parent_id"):
        children.setdefault(parent_id, []).append(item_id)
    seen = set()
    remaining = [category_id]
    while remaining:
        item_id = remaining.pop()
        if item_id not in seen:
            seen.add(item_id)
            remaining.extend(children.get(item_id, []))
    return seen


def catalog_with_available_stock(queryset):
    def movements(warehouse_field):
        return (
            StockMovement.objects.filter(
                business_id=OuterRef("business_id"),
                product_id=OuterRef("pk"),
                **{f"{warehouse_field}__active": True},
            )
            .values("product_id")
            .annotate(total=Sum("quantity"))
            .values("total")
        )

    return queryset.select_related("category").prefetch_related(Prefetch(
        "images", queryset=ProductImage.objects.select_related("uploaded_photo").defer("uploaded_photo__data"),
    )).annotate(
        available_stock=Coalesce(
            Subquery(movements("destination_warehouse"), output_field=IntegerField()), Value(0)
        ) - Coalesce(
            Subquery(movements("source_warehouse"), output_field=IntegerField()), Value(0)
        )
    )


@method_decorator(never_cache, name="dispatch")
class StorefrontCatalogView(generics.ListAPIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    serializer_class = StorefrontProductSerializer

    def get_queryset(self):
        if not settings.STOREFRONT_CATALOG_ENABLED:
            raise NotFound()
        return catalog_with_available_stock(
            Product.objects.filter(
                business__slug="storepcshop", business__is_active=True,
                active=True, show_in_storefront=True,
            )
        )


class BusinessSearchMixin:
    search_fields = ()
    ordering_fields = ()

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        search = self.request.query_params.get("search", "").strip()
        if search and self.search_fields:
            from django.db.models import Q

            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": search})
            queryset = queryset.filter(query)
        ordering = self.request.query_params.get("ordering", "")
        requested = [field.strip() for field in ordering.split(",") if field.strip()]
        allowed = set(self.ordering_fields)
        if requested and all(field.lstrip("-") in allowed for field in requested):
            queryset = queryset.order_by(*requested)
        return queryset


class CatalogUploadMixin:
    def get_serializer(self, *args, **kwargs):
        if "data" in kwargs and self.request.content_type.split(";", 1)[0] == "multipart/form-data":
            try:
                payload = json.loads(self.request.data["payload"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValidationError("Не удалось прочитать данные карточки.") from exc
            if not isinstance(payload, dict):
                raise ValidationError("Не удалось прочитать данные карточки.")
            payload["photos"] = self.request.FILES.getlist("photos")
            kwargs["data"] = payload
        return super().get_serializer(*args, **kwargs)


class CategoryViewSet(CatalogUploadMixin, BusinessSearchMixin, viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = [HasBusinessCapability]
    search_fields = ("name", "description")
    ordering_fields = ("name",)
    capabilities_by_action = {
        "list": "products.view",
        "retrieve": "products.view",
        "create": "products.add",
        "update": "products.change",
        "partial_update": "products.change",
        "destroy": "products.delete",
    }

    def get_queryset(self):
        return Category.objects.filter(
            business=self.request.business_membership.business
        ).select_related("parent", "uploaded_photo").defer("uploaded_photo__data")

    def perform_create(self, serializer):
        serializer.save(business=self.request.business_membership.business)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        Business.objects.select_for_update().only("pk").get(pk=request.business_membership.business_id)
        return super().update(request, *args, **kwargs)


class SupplierViewSet(
    BusinessSearchMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = SupplierSerializer
    permission_classes = [HasBusinessCapability]
    search_fields = ("name", "contact_name", "email", "phone")
    ordering_fields = ("name", "created_at")
    capabilities_by_action = {
        "list": "suppliers.view",
        "retrieve": "suppliers.view",
        "create": "suppliers.manage",
        "update": "suppliers.manage",
        "partial_update": "suppliers.manage",
    }

    def get_queryset(self):
        return Supplier.objects.filter(
            business=self.request.business_membership.business
        )

    def perform_create(self, serializer):
        serializer.save(business=self.request.business_membership.business)


class ProductViewSet(CatalogUploadMixin, BusinessSearchMixin, viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [HasBusinessCapability]
    search_fields = ("sku", "name", "barcode", "description")
    ordering_fields = ("name", "sku", "unit_price", "created_at")
    capabilities_by_action = {
        "list": "products.view",
        "retrieve": "products.view",
        "create": "products.add",
        "update": "products.change",
        "partial_update": "products.change",
        "destroy": "products.change",
    }

    def get_queryset(self):
        business = self.request.business_membership.business
        queryset = catalog_with_available_stock(
            Product.objects.filter(business=business).select_related("supplier")
        )
        active = self.request.query_params.get("active")
        if active in {"true", "false"}:
            queryset = queryset.filter(active=active == "true")
        category = self.request.query_params.get("category")
        if category and category.isdecimal():
            queryset = queryset.filter(category_id__in=category_branch(business, int(category)))
        return queryset

    def perform_create(self, serializer):
        serializer.save(business=self.request.business_membership.business)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save(update_fields=["active", "updated_at"])
        AuditLog.objects.create(
            business=instance.business,
            actor=self.request.user,
            action=AuditLog.Action.UPDATE,
            entity_type="Product",
            entity_id=str(instance.pk),
            changes={"active": False, "archived": True},
        )


class WarehouseViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = WarehouseSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "inventory.view",
        "retrieve": "inventory.view",
    }

    def get_queryset(self):
        return Warehouse.objects.filter(
            business=self.request.business_membership.business,
            active=True,
        )


class StockMovementViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = StockMovementSerializer
    permission_classes = [HasBusinessCapability]
    capabilities_by_action = {
        "list": "inventory.view",
        "retrieve": "inventory.view",
        "create": "inventory.manage",
    }

    def get_queryset(self):
        return (
            StockMovement.objects.filter(
                business=self.request.business_membership.business
            )
            .select_related(
                "product",
                "source_warehouse",
                "destination_warehouse",
                "created_by",
            )
        )

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        business = request.business_membership.business
        validated = serializer.validated_data

        Product.objects.select_for_update().get(
            pk=validated["product"].pk, business=business
        )
        warehouses = {}
        for field in ("source_warehouse", "destination_warehouse"):
            warehouse = validated.get(field)
            if warehouse:
                warehouses[field] = Warehouse.objects.select_for_update().get(
                    pk=warehouse.pk, business=business, active=True
                )

        source = warehouses.get("source_warehouse")
        destination = warehouses.get("destination_warehouse")
        if source:
            self._ensure_sufficient_stock(
                business, validated["product"], source, validated["quantity"]
            )

        movement = serializer.save(
            business=business,
            created_by=request.user,
            occurred_at=timezone.now(),
        )
        AuditLog.objects.create(
            business=business,
            actor=request.user,
            action=AuditLog.Action.CREATE,
            entity_type="StockMovement",
            entity_id=str(movement.pk),
            changes={
                "kind": movement.kind,
                "product_id": movement.product_id,
                "quantity": movement.quantity,
                "reference": movement.reference,
            },
        )
        return Response(
            self.get_serializer(movement).data, status=status.HTTP_201_CREATED
        )

    @staticmethod
    def _ensure_sufficient_stock(business, product, warehouse, quantity):
        movements = StockMovement.objects.filter(
            business=business, product=product
        )
        inbound = movements.filter(
            destination_warehouse=warehouse
        ).aggregate(total=Coalesce(Sum("quantity"), Value(0)))["total"]
        outbound = movements.filter(source_warehouse=warehouse).aggregate(
            total=Coalesce(Sum("quantity"), Value(0))
        )["total"]
        balance = inbound - outbound
        if balance < quantity:
            raise ValidationError(
                {
                    "quantity": (
                        f"Недостаточно остатка на складе. Доступно: {balance}."
                    )
                }
            )
