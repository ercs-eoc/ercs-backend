import typing

from rest_framework import serializers

from apps.geo.models import AdminArea
from utils.region_scope import REGION_NOT_ASSIGNED_MESSAGE

from .models import OTHER_REGION_USER_MESSAGE, User, UserRole


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["email", "full_name", "role", "region", "is_active", "password"]

    @typing.override
    def validate(self, attrs: dict[str, typing.Any]) -> dict[str, typing.Any]:
        role = attrs.get("role", self.instance.role if self.instance else UserRole.HQ_USER)
        region = attrs.get("region", self.instance.region if self.instance else None)
        actor = self._actor()
        if actor is not None and actor.role == UserRole.REGIONAL_ADMIN:
            region = self._validate_regional_admin_scope(actor, attrs, role, region)
        if role in UserRole.regional_roles() and region is None:
            raise serializers.ValidationError(
                {"region": "The selected role is region-scoped and requires a region."},
            )
        if region is not None and region.level != AdminArea.Level.REGION:
            raise serializers.ValidationError({"region": "The selected area is not a region."})
        if role in UserRole.national_roles() and region is not None:
            raise serializers.ValidationError(
                {"region": "The selected role has national scope and cannot be assigned a region."},
            )
        return attrs

    def _actor(self) -> User | None:
        """The signed-in user making the change, if any."""
        request = self.context.get("request")
        user = getattr(request, "user", None)
        return user if user is not None and user.is_authenticated else None

    def _validate_regional_admin_scope(
        self,
        actor: User,
        attrs: dict[str, typing.Any],
        role: int,
        region: AdminArea | None,
    ) -> AdminArea | None:
        """Keep a Regional Admin to regional roles in their own region.

        A missing region on create defaults to the Regional Admin's region.
        Returns the region the rest of ``validate`` should check.
        """
        if actor.region_id is None:
            raise serializers.ValidationError(REGION_NOT_ASSIGNED_MESSAGE)
        if self.instance is not None and (error := actor.user_management_error(self.instance)):
            raise serializers.ValidationError(error)
        if role not in UserRole.regional_roles():
            raise serializers.ValidationError({"role": OTHER_REGION_USER_MESSAGE})
        if self.instance is None and "region" not in attrs:
            region = attrs["region"] = actor.region
        if region is not None and region.pk != actor.region_id:
            raise serializers.ValidationError({"region": OTHER_REGION_USER_MESSAGE})
        return region

    @typing.override
    def create(self, validated_data: dict[str, typing.Any]) -> User:
        password = validated_data.pop("password", None)
        return User.objects.create_user(password=password or "", **validated_data)  # type: ignore[reportAttributeAccessIssue]

    @typing.override
    def update(self, instance: User, validated_data: dict[str, typing.Any]) -> User:
        validated_data.pop("password", None)
        return super().update(instance, validated_data)
