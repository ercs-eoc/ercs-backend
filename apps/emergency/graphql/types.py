import strawberry
import strawberry_django
from django.db import models

from apps.emergency.models import Emergency
from main.graphql.permissions import apply_region_scope


@strawberry_django.type(Emergency)
class EmergencyType:
    id: strawberry.ID
    go_id: strawberry.auto
    name: strawberry.auto
    disaster_type: strawberry.auto
    status: strawberry.auto
    region_id: strawberry.ID | None
    start_date: strawberry.auto
    affected_pop: strawberry.auto
    go_url: strawberry.auto
    synced_at: strawberry.auto

    @classmethod
    def get_queryset(cls, queryset: models.QuerySet[Emergency], info: strawberry.Info) -> models.QuerySet[Emergency]:
        """Scope emergencies to the requesting regional user's region."""
        return apply_region_scope(queryset, info)
