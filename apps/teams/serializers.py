import typing

from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from utils.region_scope import RegionScopedSerializerMixin, region_write_error

from .models import Team, TeamMember


class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["name", "description"]


class TeamMemberSerializer(RegionScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = TeamMember
        fields = [
            "team",
            "name",
            "position",
            "email",
            "phone_number",
            "sex",
            "region",
            "woreda",
            "training",
            "field_of_study",
            "order",
        ]
        extra_kwargs = {
            "email": {
                "validators": [
                    UniqueValidator(
                        queryset=TeamMember.objects.all(),
                        message="A team member with this email already exists.",
                        lookup="iexact",
                    ),
                ],
            },
        }


class TeamMemberBulkSerializer(TeamMemberSerializer):
    """Create a member, or update the one with the same email."""

    class Meta(TeamMemberSerializer.Meta):
        # An existing email means update, not an error. The email format is still validated.
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value: str) -> str:
        # The row being updated isn't `self.instance`, so the region mixin can't check it.
        existing = TeamMember.objects.filter(email__iexact=value).first()
        if existing and (error := region_write_error(self.context["request"].user, existing)):
            raise serializers.ValidationError(error)
        return value

    @typing.override
    def create(self, validated_data: dict[str, typing.Any]) -> TeamMember:
        member, _ = TeamMember.objects.update_or_create(
            email__iexact=validated_data["email"],
            defaults=validated_data,
        )
        return member
