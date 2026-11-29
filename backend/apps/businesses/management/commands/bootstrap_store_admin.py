from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.businesses.models import Business, BusinessMembership


class Command(BaseCommand):
    help = "Create the first StorePCShop ADMIN account on an explicitly managed server."

    def handle(self, *args, **options):
        username = input("Username: ").strip()
        if not username:
            raise CommandError("Username cannot be empty.")
        first_name = input("First name: ").strip()
        last_name = input("Last name: ").strip()
        email = input("Email: ").strip()
        password = getpass("Password: ")
        password_confirmation = getpass("Confirm password: ")
        if password != password_confirmation:
            raise CommandError("Passwords do not match.")

        User = get_user_model()
        username_field = User._meta.get_field(User.USERNAME_FIELD)
        try:
            username = username_field.clean(username, None)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc
        user = User(
            **{User.USERNAME_FIELD: username},
            first_name=first_name,
            last_name=last_name,
            email=email,
        )
        try:
            validate_password(password, user=user)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc

        with transaction.atomic():
            business = Business.objects.select_for_update().filter(
                slug="storepcshop", is_active=True
            ).first()
            if business is None:
                raise CommandError(
                    "Active StorePCShop Business is missing. Apply reviewed migrations first."
                )
            has_admin = BusinessMembership.objects.filter(
                business=business,
                role=BusinessMembership.Role.ADMIN,
                is_active=True,
                user__is_active=True,
            ).exists()
            if has_admin:
                raise CommandError(
                    "An active StorePCShop administrator already exists; no account was created."
                )
            if User._default_manager.filter(
                **{User.USERNAME_FIELD: username}
            ).exists():
                raise CommandError(
                    "That username already exists. This command only creates a new account."
                )

            created_user = User._default_manager.create_user(
                **{User.USERNAME_FIELD: username},
                first_name=first_name,
                last_name=last_name,
                email=email,
                password=password,
                is_staff=False,
                is_superuser=False,
            )
            BusinessMembership.objects.create(
                business=business,
                user=created_user,
                role=BusinessMembership.Role.ADMIN,
                is_active=True,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Created StorePCShop administrator account '{username}'."
            )
        )
