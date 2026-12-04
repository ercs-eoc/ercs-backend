import typing

from django.contrib.auth.base_user import BaseUserManager
from django.db import models


def manageable_users_condition(actor: typing.Any) -> models.Q | None:
    """Q limiting users to those *actor* may manage; None means no limit.

    Super Admin: everyone. Regional Admin: regional-role users in their own
    region. Anyone else: nobody.
    """
    from .models import UserRole

    role = getattr(actor, "role", None)
    if role == UserRole.SUPER_ADMIN:
        return None
    if role == UserRole.REGIONAL_ADMIN and actor.region_id is not None:
        return models.Q(role__in=UserRole.regional_roles(), region_id=actor.region_id)
    return models.Q(pk__in=[])


class UserManager(BaseUserManager):
    """Custom manager using email as the unique identifier instead of username."""

    def create_user(self, email: str, password: str, **extra_fields):
        if not email:
            raise ValueError("The Email field must be set.")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save()
        return user

    def manageable_by(self, actor: typing.Any) -> models.QuerySet[typing.Any]:
        """Users that *actor* may list and manage (see ``User.user_management_error``)."""
        condition = manageable_users_condition(actor)
        return self.all() if condition is None else self.filter(condition)

    def create_superuser(self, email: str, password: str, **extra_fields):
        from .models import UserRole

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", UserRole.SUPER_ADMIN)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)
