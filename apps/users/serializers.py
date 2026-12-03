import typing

from rest_framework import serializers

from apps.geo.models import AdminArea

from .models import User, UserRole


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ["email", "full_name", "role", "region", "is_active", "password"]

    @typing.override
    def validate(self, attrs: dict[str, typing.Any]) -> dict[str, typing.Any]:
        role = attrs.get("role", self.instance.role if self.instance else UserRole.HQ_USER)
        region = attrs.get("region", self.instance.region if self.instance else None)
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

    @typing.override
    def create(self, validated_data: dict[str, typing.Any]) -> User:
        password = validated_data.pop("password", None)
        return User.objects.create_user(password=password or "", **validated_data)  # type: ignore[reportAttributeAccessIssue]

    @typing.override
    def update(self, instance: User, validated_data: dict[str, typing.Any]) -> User:
        validated_data.pop("password", None)
        return super().update(instance, validated_data)
