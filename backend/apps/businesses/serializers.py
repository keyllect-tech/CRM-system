from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from apps.businesses.models import Business, BusinessMembership


class BusinessSerializer(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = ["id", "name", "slug"]
        read_only_fields = fields


class CurrentProfileSerializer(serializers.Serializer):
    id = serializers.IntegerField(source="user.id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)
    role = serializers.CharField(read_only=True)
    business = BusinessSerializer(read_only=True)


class EmployeeSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    username = serializers.CharField(source="user.username", read_only=True)
    first_name = serializers.CharField(source="user.first_name", read_only=True)
    last_name = serializers.CharField(source="user.last_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = BusinessMembership
        fields = [
            "id",
            "user_id",
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class EmployeeCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    role = serializers.ChoiceField(choices=BusinessMembership.Role.choices)

    def validate_username(self, value):
        User = get_user_model()
        try:
            User._meta.get_field("username").run_validators(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        if User._default_manager.filter(username=value).exists():
            raise serializers.ValidationError("Пользователь с таким логином уже существует.")
        return value

    def validate_password(self, value):
        User = get_user_model()
        user = User(
            username=self.initial_data.get("username", ""),
            email=self.initial_data.get("email", ""),
        )
        try:
            validate_password(value, user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc
        return value

    @transaction.atomic
    def create(self, validated_data):
        User = get_user_model()
        password = validated_data.pop("password")
        role = validated_data.pop("role")
        user = User._default_manager.create_user(
            **validated_data,
            password=password,
            is_staff=False,
            is_superuser=False,
        )
        membership = BusinessMembership.objects.create(
            business=self.context["business"],
            user=user,
            role=role,
            is_active=True,
        )
        return membership


class EmployeeUpdateSerializer(serializers.ModelSerializer):
    first_name = serializers.CharField(
        source="user.first_name", max_length=150, required=False, allow_blank=True
    )
    last_name = serializers.CharField(
        source="user.last_name", max_length=150, required=False, allow_blank=True
    )
    email = serializers.EmailField(source="user.email", required=False, allow_blank=True)

    class Meta:
        model = BusinessMembership
        fields = ["first_name", "last_name", "email", "role", "is_active"]

    def validate(self, attrs):
        instance = self.instance
        request = self.context["request"]
        incoming_role = attrs.get("role", instance.role)
        incoming_active = attrs.get("is_active", instance.is_active)

        if instance.user_id == request.user.id and (
            incoming_role != instance.role or incoming_active != instance.is_active
        ):
            raise serializers.ValidationError(
                "Нельзя изменять собственную роль или статус учётной записи."
            )

        loses_admin = instance.role == BusinessMembership.Role.ADMIN and (
            incoming_role != BusinessMembership.Role.ADMIN or not incoming_active
        )
        if loses_admin:
            active_admins = BusinessMembership.objects.filter(
                business=instance.business,
                role=BusinessMembership.Role.ADMIN,
                is_active=True,
                user__is_active=True,
            ).count()
            if active_admins <= 1:
                raise serializers.ValidationError(
                    "Нельзя деактивировать или понизить последнего активного администратора."
                )
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        user_fields = validated_data.pop("user", {})
        for field, value in user_fields.items():
            setattr(instance.user, field, value)
        if user_fields:
            instance.user.save(update_fields=[*user_fields.keys()])

        for field, value in validated_data.items():
            setattr(instance, field, value)
        if validated_data:
            instance.save(update_fields=[*validated_data.keys(), "updated_at"])
        return instance
