from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from apps.businesses.models import BusinessMembership
from apps.businesses.permissions import IsActiveBusinessMember, IsBusinessAdmin
from apps.businesses.serializers import (
    BusinessSerializer,
    CurrentProfileSerializer,
    EmployeeCreateSerializer,
    EmployeeSerializer,
    EmployeeUpdateSerializer,
)


class BusinessTokenObtainPairSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        User = get_user_model()
        user = User._default_manager.get_by_natural_key(attrs[User.USERNAME_FIELD])
        if not BusinessMembership.objects.filter(
            user=user,
            business__slug="storepcshop",
            business__is_active=True,
            is_active=True,
        ).exists():
            raise PermissionDenied("Для входа требуется активное членство в StorePCShop.")
        return data


class BusinessTokenObtainPairView(TokenObtainPairView):
    serializer_class = BusinessTokenObtainPairSerializer


class BusinessTokenRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        token = RefreshToken(attrs["refresh"])
        User = get_user_model()
        try:
            user = User._default_manager.get(pk=token[api_settings.USER_ID_CLAIM])
        except User.DoesNotExist as exc:
            raise InvalidToken("Пользователь не найден.") from exc

        if not user.is_active or not BusinessMembership.objects.filter(
            user=user,
            business__slug="storepcshop",
            business__is_active=True,
            is_active=True,
        ).exists():
            raise InvalidToken("Нет активного доступа к StorePCShop.")
        return super().validate(attrs)


class BusinessTokenRefreshView(TokenRefreshView):
    serializer_class = BusinessTokenRefreshSerializer


class CurrentProfileView(APIView):
    permission_classes = [IsAuthenticated, IsActiveBusinessMember]

    def get(self, request):
        membership = request.business_membership
        return Response(
            CurrentProfileSerializer(
                {
                    "user": request.user,
                    "role": membership.role,
                    "business": membership.business,
                }
            ).data
        )


class CurrentBusinessView(APIView):
    permission_classes = [IsAuthenticated, IsActiveBusinessMember]

    def get(self, request):
        return Response(BusinessSerializer(request.business_membership.business).data)


class EmployeeViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticated, IsBusinessAdmin]
    serializer_class = EmployeeSerializer

    def get_queryset(self):
        return BusinessMembership.objects.filter(
            business=self.request.business_membership.business
        ).select_related("user", "business")

    def get_serializer_class(self):
        if self.action == "create":
            return EmployeeCreateSerializer
        if self.action in {"update", "partial_update"}:
            return EmployeeUpdateSerializer
        return EmployeeSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if hasattr(self.request, "business_membership"):
            context["business"] = self.request.business_membership.business
        return context

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = serializer.save()
        return Response(
            EmployeeSerializer(membership).data,
            status=status.HTTP_201_CREATED,
        )

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        membership = self.get_object()
        membership.business.__class__.objects.select_for_update().get(
            pk=membership.business_id
        )
        membership = self.get_queryset().get(pk=membership.pk)
        partial = kwargs.pop("partial", False)
        serializer = self.get_serializer(membership, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(EmployeeSerializer(serializer.instance).data)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        membership = self.get_object()
        membership.business.__class__.objects.select_for_update().get(
            pk=membership.business_id
        )
        membership = self.get_queryset().get(pk=membership.pk)
        if membership.user_id == request.user.id:
            raise PermissionDenied("Нельзя деактивировать собственную учётную запись.")
        if membership.role == BusinessMembership.Role.ADMIN:
            active_admins = self.get_queryset().filter(
                role=BusinessMembership.Role.ADMIN, is_active=True, user__is_active=True
            ).count()
            if active_admins <= 1:
                raise PermissionDenied("Нельзя деактивировать последнего администратора.")
        membership.is_active = False
        membership.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)
