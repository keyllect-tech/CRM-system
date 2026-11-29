from django.http import HttpResponseForbidden

from apps.businesses.models import BusinessMembership
from apps.businesses.permissions import get_active_membership


class BusinessAdminAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info.startswith("/admin/") and request.user.is_authenticated:
            membership = get_active_membership(request.user)
            if (
                membership is None
                or membership.role != BusinessMembership.Role.ADMIN
            ):
                return HttpResponseForbidden("Active StorePCShop administrator access required.")
        return self.get_response(request)
