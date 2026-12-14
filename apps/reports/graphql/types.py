import strawberry
import strawberry_django
from asgiref.sync import sync_to_async
from django.db import models
from django.db.models import Exists, OuterRef, Q
from strawberry.types import Info

from apps.reports.models import (
    DocumentExtraction,
    DocumentExtractionStatus,
    Link,
    Report,
    ReportContentType,
    ReportVisibility,
    ThematicArea,
)
from apps.reports.models import LinkType as LinkTypeEnum
from apps.reports.models import ReportType as ReportTypeEnum
from apps.users.models import UserRole
from main.graphql.permissions import visibility_condition
from utils.graphql.types import DjangoFileType

# Register collision-prone enums under distinct GraphQL names before the
# @strawberry_django.type decorators below process the field annotations.
# Without this, strawberry would auto-register both as "LinkType"/"ReportType",
# clashing with the object types of the same name defined in this file.
strawberry.enum(LinkTypeEnum, name="LinkTypeEnum")
strawberry.enum(ReportTypeEnum, name="ReportTypeEnum")


@strawberry_django.type(Link)
class LinkType:
    id: strawberry.ID
    title: strawberry.auto
    description: strawberry.auto
    url: strawberry.auto
    link_type: LinkTypeEnum
    created_at: strawberry.auto
    updated_at: strawberry.auto

    @strawberry.field
    def link_type_display(self) -> str:
        return self.get_link_type_display()  # type: ignore[reportAttributeAccessIssue]


@strawberry_django.type(ThematicArea)
class ThematicAreaType:
    id: strawberry.ID
    name: strawberry.auto
    created_at: strawberry.auto
    updated_at: strawberry.auto


@strawberry_django.type(Report)
class ReportType:
    id: strawberry.ID
    title: strawberry.auto
    description: strawberry.auto
    cover_image: DjangoFileType | None
    content_type: ReportContentType
    file: DjangoFileType | None
    iframe_url: strawberry.auto
    visibility: ReportVisibility
    report_type: ReportTypeEnum
    thematic_area_id: strawberry.ID | None

    @strawberry.field
    def content_type_display(self) -> str:
        return self.get_content_type_display()  # type: ignore[reportAttributeAccessIssue]

    @strawberry.field
    def visibility_display(self) -> str:
        return self.get_visibility_display()  # type: ignore[reportAttributeAccessIssue]

    @strawberry.field
    @sync_to_async
    def report_type_display(self) -> str:
        return self.get_report_type_display()  # type: ignore[reportAttributeAccessIssue]

    region_id: strawberry.ID | None
    disaster_type: strawberry.auto
    owner: strawberry.auto
    uploaded_by_id: strawberry.ID
    published_at: strawberry.auto
    created_at: strawberry.auto
    updated_at: strawberry.auto

    # Annotated by the optimizer as a single EXISTS subquery, so list queries avoid N+1.
    has_summary: bool = strawberry_django.field(
        description="Whether this FILE report has a successfully generated document summary.",
        annotate=Exists(
            DocumentExtraction.objects.filter(
                report=OuterRef("pk"),
                report__content_type=ReportContentType.FILE,
                chunk_type=DocumentExtraction.ExtractionType.DOCUMENT_SUMMARY,
                status=DocumentExtractionStatus.SUCCESS,
            ),
        ),
    )

    @classmethod
    def get_queryset(cls, queryset: models.QuerySet[Report], info: Info) -> models.QuerySet[Report]:
        """PUBLIC reports for anonymous callers; PRIVATE ones too for ``UserRole.report_private_read_roles``.

        Signed-in regional roles see only reports tagged with their own region.
        """
        condition = visibility_condition(
            info.context.request.user,
            Q(visibility=ReportVisibility.PUBLIC),
            UserRole.report_private_read_roles(),
        )
        return queryset.filter(condition)


@strawberry_django.type(DocumentExtraction)
class ReportSummaryType:
    id: strawberry.ID
    report: strawberry.auto
    text: strawberry.auto
    page_number: strawberry.auto
    chunk_type: DocumentExtraction.ExtractionType
    status: DocumentExtractionStatus

    @classmethod
    def get_queryset(
        cls,
        queryset: models.QuerySet[DocumentExtraction],
        info: Info,
    ) -> models.QuerySet[DocumentExtraction]:
        """Summaries follow their report's visibility."""
        condition = visibility_condition(
            info.context.request.user,
            Q(report__visibility=ReportVisibility.PUBLIC),
            UserRole.report_private_read_roles(),
            prefix="report__",
        )
        return queryset.filter(condition)
