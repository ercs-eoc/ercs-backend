import strawberry
import strawberry_django
from strawberry_django.pagination import OffsetPaginated

from main.graphql.permissions import IsPortalUserQuery

from .filters import LinkFilter, ReportFilter, ReportSummaryFilter, ThematicAreaFilter
from .orders import LinkOrder
from .types import LinkType, ReportSummaryType, ReportType, ThematicAreaType


@strawberry.type
class Query:
    # thematic_areas, reports, links: EOC Portal (not accessible to PMER User)
    thematic_areas: OffsetPaginated[ThematicAreaType] = strawberry_django.offset_paginated(
        filters=ThematicAreaFilter,
        permission_classes=[IsPortalUserQuery],
    )

    reports: OffsetPaginated[ReportType] = strawberry_django.offset_paginated(
        filters=ReportFilter,
        permission_classes=[IsPortalUserQuery],
    )

    report: ReportType = strawberry_django.field(permission_classes=[IsPortalUserQuery])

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

    report_summaries: OffsetPaginated[ReportSummaryType] = strawberry_django.offset_paginated(
        filters=ReportSummaryFilter,
        permission_classes=[IsPortalUserQuery],
    )

    report_summary: ReportSummaryType = strawberry_django.field(permission_classes=[IsPortalUserQuery])
