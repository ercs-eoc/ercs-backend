from rest_framework import serializers

from utils.region_scope import RegionScopedSerializerMixin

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
