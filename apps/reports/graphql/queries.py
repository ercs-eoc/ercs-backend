import strawberry
import strawberry_django
from strawberry_django.pagination import OffsetPaginated

from main.graphql.permissions import IsPortalUserQuery

from .filters import LinkFilter, ReportFilter, ReportSummaryFilter, ThematicAreaFilter
from .orders import LinkOrder
from .types import LinkType, ReportSummaryType, ReportType, ThematicAreaType


@strawberry.type
class Query:
    # Open to everyone: ReportType.get_queryset hides PRIVATE reports from anyone
    # without a portal role. Thematic areas stay open so public reports can be filtered.
    thematic_areas: OffsetPaginated[ThematicAreaType] = strawberry_django.offset_paginated(
        filters=ThematicAreaFilter,
    )

    reports: OffsetPaginated[ReportType] = strawberry_django.offset_paginated(
        filters=ReportFilter,
    )

    report: ReportType = strawberry_django.field()

    # public_links intentionally stays open (no login required)
    public_links: OffsetPaginated[LinkType] = strawberry_django.offset_paginated(
        filters=LinkFilter,
        ordering=LinkOrder,
    )

    internal_links: OffsetPaginated[LinkType] = strawberry_django.offset_paginated(
        filters=LinkFilter,
        ordering=LinkOrder,
        permission_classes=[IsPortalUserQuery],
    )

    link: LinkType = strawberry_django.field(permission_classes=[IsPortalUserQuery])

    # Summaries follow their report's visibility (ReportSummaryType.get_queryset).
    report_summaries: OffsetPaginated[ReportSummaryType] = strawberry_django.offset_paginated(
        filters=ReportSummaryFilter,
    )

    report_summary: ReportSummaryType = strawberry_django.field()
