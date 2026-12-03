import strawberry
import strawberry_django
from strawberry_django.pagination import OffsetPaginated

from main.graphql.permissions import IsPortalUserQuery

from .filters import CapacityAndResourceFilter, ExternalDashboardFilter
from .orders import CapacityAndResourceOrder, ExternalDashboardOrder
from .types import CapacityAndResourceType, ExternalDashboardType


@strawberry.type
class Query:
    external_dashboards: OffsetPaginated[ExternalDashboardType] = strawberry_django.offset_paginated(
        filters=ExternalDashboardFilter,
        ordering=ExternalDashboardOrder,
        permission_classes=[IsPortalUserQuery],
    )

    external_dashboard: ExternalDashboardType = strawberry_django.field(
        permission_classes=[IsPortalUserQuery],
    )

    capacity_and_resources: OffsetPaginated[CapacityAndResourceType] = strawberry_django.offset_paginated(
        filters=CapacityAndResourceFilter,
        ordering=CapacityAndResourceOrder,
        permission_classes=[IsPortalUserQuery],
    )

    capacity_and_resource: CapacityAndResourceType = strawberry_django.field(
        permission_classes=[IsPortalUserQuery],
    )
