"""Region scoping for writes by region-scoped roles (Regional Admin).

Reads are filtered in each GraphQL type's ``get_queryset`` (see
``main.graphql.permissions.apply_region_scope``). Writes are checked here:

- A regional user may only create, update or delete records tagged with their own region.
- Records with no region (national content) are read-only for regional users.
- On create, a missing region defaults to the regional user's region.
- National roles (Super Admin, HQ User, PMER User) are never restricted.
"""

import typing

from rest_framework import serializers
from rest_framework.settings import api_settings

if typing.TYPE_CHECKING:
    from django.db import models

REGION_NOT_ASSIGNED_MESSAGE = "Your account has no region assigned. Contact a Super Admin."
OTHER_REGION_MESSAGE = "You can only manage records in your own region."


def _scoped_user(user: typing.Any) -> typing.Any:
    """Return *user* if it is an authenticated, region-scoped user; else None."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    return user if getattr(user, "is_regional_scope", False) else None


def _resolve_region_id(instance: "models.Model", region_path: str) -> typing.Any:
    """Follow a dotted path such as ``"region"`` or ``"newspost.region"`` to a region id."""
    *parents, field = region_path.split(".")
    obj: typing.Any = instance
    for parent in parents:
        obj = getattr(obj, parent, None)
        if obj is None:
            return None
    return getattr(obj, f"{field}_id", None)


def region_write_error(user: typing.Any, instance: "models.Model", region_path: str = "region") -> str | None:
    """Return an error message if *user* may not modify *instance*, else None."""
    scoped = _scoped_user(user)
    if scoped is None:
        return None
    if scoped.region_id is None:
        return REGION_NOT_ASSIGNED_MESSAGE
    if _resolve_region_id(instance, region_path) != scoped.region_id:
        return OTHER_REGION_MESSAGE
    return None


def model_region_path(model: type["models.Model"]) -> str | None:
    """Default region path for *model*: ``"region"`` if it has that field, else None."""
    try:
        model._meta.get_field("region")
    except Exception:
        return None
    return "region"


class RegionScopedSerializerMixin:
    """Enforce region scope on create/update for region-scoped users.

    Hooked into ``run_validation`` (not ``validate``) so it still runs when the
    concrete serializer overrides ``validate`` without calling ``super()``.
    Must be listed before ``serializers.ModelSerializer`` in the bases.
    """

    region_field: typing.ClassVar[str] = "region"

    def run_validation(self, data: typing.Any = serializers.empty) -> typing.Any:
        attrs = super().run_validation(data)  # type: ignore[misc]
        context = getattr(self, "context", {})
        request = context.get("request")
        scoped = _scoped_user(getattr(request, "user", None))
        if scoped is None:
            return attrs
        if scoped.region_id is None:
            raise serializers.ValidationError({str(api_settings.NON_FIELD_ERRORS_KEY): [REGION_NOT_ASSIGNED_MESSAGE]})

        instance = getattr(self, "instance", None)
        if instance is not None and getattr(instance, f"{self.region_field}_id", None) != scoped.region_id:
            raise serializers.ValidationError({str(api_settings.NON_FIELD_ERRORS_KEY): [OTHER_REGION_MESSAGE]})

        if self.region_field in attrs:
            region = attrs[self.region_field]
            if getattr(region, "pk", region) != scoped.region_id:
                raise serializers.ValidationError({self.region_field: [OTHER_REGION_MESSAGE]})
        elif instance is None:
            attrs[self.region_field] = scoped.region
        return attrs
