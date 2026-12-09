from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.activities.views import ActivityViewSet
from apps.businesses.views import (
    BusinessTokenObtainPairView,
    BusinessTokenRefreshView,
    CurrentBusinessView,
    CurrentProfileView,
    EmployeeViewSet,
)
from apps.core.views import HealthView, TestView
from apps.customers.views import CustomerViewSet
from apps.commerce.storefront import StorefrontCheckoutView
from apps.commerce.views import OrderViewSet
from apps.core.views import DashboardView, SalesReportView
from apps.finance.views import FinancialTransactionViewSet
from apps.inventory.views import (
    CategoryViewSet,
    ProductViewSet,
    StockMovementViewSet,
    StorefrontCatalogView,
    StorefrontCategoryList,
    SupplierViewSet,
    WarehouseViewSet,
)
from apps.organizations.views import ContactViewSet, OrganizationViewSet
from apps.operations.views import AuditLogViewSet, NotificationViewSet
from apps.inventory.photos import CatalogPhotoView
from apps.sales.views import OpportunityViewSet
from apps.service.views import RepairRequestViewSet, WarrantyViewSet

router = DefaultRouter()
router.register("customers", CustomerViewSet, basename="customer")
router.register("organizations", OrganizationViewSet, basename="organization")
router.register("contacts", ContactViewSet, basename="contact")
router.register("opportunities", OpportunityViewSet, basename="opportunity")
router.register("activities", ActivityViewSet, basename="activity")
router.register("employees", EmployeeViewSet, basename="employee")
router.register("categories", CategoryViewSet, basename="category")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("products", ProductViewSet, basename="product")
router.register("warehouses", WarehouseViewSet, basename="warehouse")
router.register("stock-movements", StockMovementViewSet, basename="stock-movement")
router.register("orders", OrderViewSet, basename="order")
router.register(
    "financial-transactions",
    FinancialTransactionViewSet,
    basename="financial-transaction",
)
router.register("warranties", WarrantyViewSet, basename="warranty")
router.register("repairs", RepairRequestViewSet, basename="repair")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")
router.register("notifications", NotificationViewSet, basename="notification")

urlpatterns = [
    path("api/v1/catalog-photos/<uuid:pk>/", CatalogPhotoView.as_view(), name="catalog-photo"),
    path("api/v1/storefront/categories/", StorefrontCategoryList.as_view(), name="storefront-categories"),
    path("api/v1/storefront/catalog/", StorefrontCatalogView.as_view(), name="storefront-catalog"),
    path("api/v1/storefront/checkout/", StorefrontCheckoutView.as_view(), name="storefront-checkout"),
    path("admin/", admin.site.urls),
    path("health/", HealthView.as_view(), name="root-health"),
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/test/", TestView.as_view(), name="test"),
    path("api/v1/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("api/v1/reports/sales/", SalesReportView.as_view(), name="sales-report"),
    path("api/v1/auth/token/", BusinessTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", BusinessTokenRefreshView.as_view(), name="token_refresh"),
    path("api/v1/me/", CurrentProfileView.as_view(), name="current_profile"),
    path("api/v1/business/current/", CurrentBusinessView.as_view(), name="current_business"),
    path("api/v1/", include(router.urls)),
]
