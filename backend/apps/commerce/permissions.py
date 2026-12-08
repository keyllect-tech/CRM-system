from rest_framework.permissions import BasePermission

from apps.businesses.models import BusinessMembership
from apps.businesses.permissions import get_active_membership


class OrderAccessPermission(BasePermission):
    message = "У вас нет доступа к операциям продаж."

    def has_permission(self, request, view):
        membership = get_active_membership(request.user)
        if membership is None:
            return False
        request.business_membership = membership
        role = membership.role
        if view.action in {"list", "retrieve"}:
            return role in {
                BusinessMembership.Role.ADMIN,
                BusinessMembership.Role.MANAGER,
                BusinessMembership.Role.CASHIER,
            }
        if view.action in {"create", "payment"}:
            return role in {
                BusinessMembership.Role.ADMIN,
                BusinessMembership.Role.MANAGER,
                BusinessMembership.Role.CASHIER,
            }
        if view.action in {"fulfill_website", "cancel_website"}:
            return role in {BusinessMembership.Role.ADMIN, BusinessMembership.Role.MANAGER}
        return False

    def has_object_permission(self, request, view, obj):
        if view.action in {"payment"}:
            return (
                obj.owner_id == request.user.pk
                or request.business_membership.role
                in {BusinessMembership.Role.ADMIN, BusinessMembership.Role.MANAGER}
            )
        return (
            obj.owner_id == request.user.pk
            or request.business_membership.role
            in {BusinessMembership.Role.ADMIN, BusinessMembership.Role.MANAGER}
        )
