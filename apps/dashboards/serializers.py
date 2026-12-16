import typing

from django.db.models import Max
from rest_framework import serializers

from apps.geo.models import AdminArea
from apps.users.models import UserRole
from utils.region_scope import RegionScopedSerializerMixin

from .models import CapacityAndResource, DashboardPage, ExternalDashboard

ORDER_CHANGE_NOT_ALLOWED_MESSAGE = "Only Super Admin users can change the order."


def _next_order(queryset: typing.Any) -> int:
    """One past the highest ``order`` in *queryset* (1 when it is empty)."""
    return (queryset.aggregate(max_order=Max("order"))["max_order"] or 0) + 1


def _is_super_admin(request: typing.Any) -> bool:
    user = getattr(request, "user", None)
    return getattr(user, "role", None) == UserRole.SUPER_ADMIN


class ExternalDashboardSerializer(RegionScopedSerializerMixin, serializers.ModelSerializer):
    capacity_and_resource = serializers.PrimaryKeyRelatedField(
        queryset=CapacityAndResource.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = ExternalDashboard
        fields = [
            "title",
            "description",
            "url",
            "page",
            "region",
            "capacity_and_resource",
            "show_on_home",
            "order",
            "is_active",
            "created_by",
        ]
        extra_kwargs = {
            "created_by": {"required": False},
        }

    HOME_DASHBOARD_LIMIT = 6

    @typing.override
    def validate(self, data: dict) -> dict:  # type: ignore[reportIncompatibleMethodOverride]
        instance = self.instance
        is_active = data.get("is_active", instance.is_active if instance else True)
        show_on_home = data.get("show_on_home", instance.show_on_home if instance else False)

        # NOTE: This is intentional. If a dashboard is marked inactive, we automatically
        # remove it from the home page to keep it consistent with the frontend
        # "Show on Home" logic.
        if not is_active and show_on_home:
            data["show_on_home"] = False

        # Order is managed by Super Admin only. Other roles get an automatic order on
        # create (see ``create``) and may not change it on update.
        if "order" in data and not _is_super_admin(self.context.get("request")):
            if instance is None:
                data.pop("order")
            elif data["order"] != instance.order:
                raise serializers.ValidationError({"order": ORDER_CHANGE_NOT_ALLOWED_MESSAGE})

        # Home dashboard limit validation
        if show_on_home:
            qs = ExternalDashboard.objects.filter(show_on_home=True)
            if instance:
                qs = qs.exclude(pk=instance.pk)
            if qs.count() >= self.HOME_DASHBOARD_LIMIT:
                raise serializers.ValidationError(
                    {
                        "show_on_home": (
                            f"Maximum of {self.HOME_DASHBOARD_LIMIT} dashboards can be shown on the home page."
                        ),
                    },
                )

        # Capacity & Resource validation
        capacity_and_resource = data.get(
            "capacity_and_resource",
            getattr(instance, "capacity_and_resource", None),
        )
        page = data.get("page", getattr(instance, "page", None))

        if capacity_and_resource is not None and page != DashboardPage.CAPACITY_RESOURCES:
            raise serializers.ValidationError(
                {
                    "capacity_and_resource": (
                        "Only dashboards with page CAPACITY_RESOURCES can be linked to a Capacity & Resource entry."
                    ),
                },
            )

        return data

    @typing.override
    def create(self, validated_data: dict) -> ExternalDashboard:
        request = self.context.get("request")
        if request and hasattr(request, "user"):
            validated_data.setdefault("created_by", request.user)
        if "order" not in validated_data:
            validated_data["order"] = self._auto_order(validated_data)
        return super().create(validated_data)

    @staticmethod
    def _auto_order(validated_data: dict) -> int:
        """Next order among siblings: same entry and region, or same page and region without an entry."""
        region = validated_data.get("region")
        capacity_and_resource = validated_data.get("capacity_and_resource")
        siblings = ExternalDashboard.objects.filter(region=region, capacity_and_resource=capacity_and_resource)
        if capacity_and_resource is None:
            siblings = siblings.filter(page=validated_data.get("page"))
        return _next_order(siblings)


class CapacityAndResourceSerializer(serializers.ModelSerializer):
    region = serializers.PrimaryKeyRelatedField(
        queryset=AdminArea.objects.all(),
        required=False,
        write_only=True,
    )

    class Meta:
        model = CapacityAndResource
        fields = [
            "id",
            "title",
            "description",
            "region",
            "is_active",
            "order",
        ]
        read_only_fields = ["order"]

    @typing.override
    def create(self, validated_data: dict[str, typing.Any]) -> CapacityAndResource:
        request = self.context["request"]
        return CapacityAndResource.objects.create(
            created_by=request.user,
            order=_next_order(CapacityAndResource.objects.all()),
            **validated_data,
        )

    @typing.override
    def update(self, instance: CapacityAndResource, validated_data: dict[str, typing.Any]) -> CapacityAndResource:
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance
