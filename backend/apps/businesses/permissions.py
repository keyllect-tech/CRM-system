from rest_framework.permissions import BasePermission

from apps.businesses.models import BusinessMembership


ROLE_CAPABILITIES = {
    BusinessMembership.Role.ADMIN: frozenset({"*"}),
    BusinessMembership.Role.MANAGER: frozenset(
        {
            "dashboard.view",
            "customers.view",
            "customers.add",
            "customers.change",
            "customers.delete",
            "sales.view",
            "sales.add",
            "sales.change",
            "sales.delete",
            "products.view",
            "products.add",
            "products.change",
            "products.delete",
            "inventory.view",
            "inventory.manage",
            "suppliers.view",
            "suppliers.manage",
            "orders.view",
            "orders.manage",
            "finance.reports.view",
            "reports.view",
        }
    ),
    BusinessMembership.Role.CASHIER: frozenset(
        {
            "dashboard.view",
            "customers.view",
            "customers.add",
            "customers.change",
            "products.view",
            "sales.create",
            "orders.own.view",
            "payments.create",
            "operations.own.view",
            "operations.own.add",
        }
    ),
    BusinessMembership.Role.STOREKEEPER: frozenset(
        {
            "dashboard.view",
            "products.view",
            "inventory.view",
            "inventory.manage",
        }
    ),
}


def get_active_membership(user):
    if not getattr(user, "is_authenticated", False) or not user.is_active:
        return None
    try:
        return user.business_memberships.select_related("business").get(
            business__slug="storepcshop",
            business__is_active=True,
            is_active=True,
        )
    except BusinessMembership.DoesNotExist:
        return None
    except BusinessMembership.MultipleObjectsReturned:
        return None


class IsActiveBusinessMember(BasePermission):
    message = "An active StorePCShop membership is required."

    def has_permission(self, request, view):
        membership = get_active_membership(request.user)
        if membership is None:
            return False
        request.business_membership = membership
        return True


class IsBusinessAdmin(IsActiveBusinessMember):
    message = "Only StorePCShop administrators can manage employees."

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.business_membership.role == BusinessMembership.Role.ADMIN


class HasBusinessCapability(IsActiveBusinessMember):
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        action = getattr(view, "action", request.method.lower())
        capability = getattr(view, "capabilities_by_action", {}).get(action)
        if capability is None:
            return False
        capabilities = ROLE_CAPABILITIES.get(request.business_membership.role, frozenset())
        return "*" in capabilities or capability in capabilities
