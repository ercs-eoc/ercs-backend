import strawberry
import strawberry_django
from django.db import models
from django.db.models import Q
from strawberry.types import Info

from apps.geo.graphql.types import AdminAreaType
from apps.pmer.models import PmerCategory, PmerDocumentType, PmerReport
from apps.reports.models import ReportVisibility
from apps.users.graphql.types import UserType
from apps.users.models import UserRole
from main.graphql.permissions import visibility_condition
from utils.graphql.types import DjangoFileType


@strawberry_django.type(PmerCategory)
class PmerCategoryType:
    id: strawberry.ID
    name: strawberry.auto
    created_at: strawberry.auto
    updated_at: strawberry.auto


@strawberry_django.type(PmerDocumentType)
class PmerDocumentTypeType:
    id: strawberry.ID
    name: strawberry.auto
    created_at: strawberry.auto
    updated_at: strawberry.auto


@strawberry_django.type(PmerReport)
class PmerReportType:
    id: strawberry.ID
    title: strawberry.auto
    description: strawberry.auto
    file: DjangoFileType
    category: PmerCategoryType
    report_type: PmerDocumentTypeType
    created_by: UserType
    created_at: strawberry.auto
    updated_at: strawberry.auto
    region: AdminAreaType | None
    department: strawberry.auto
    project: strawberry.auto
    visibility: ReportVisibility

    @strawberry.field
    def visibility_display(self) -> str:
        return self.get_visibility_display()  # type: ignore[reportAttributeAccessIssue]

    @classmethod
    def get_queryset(cls, queryset: models.QuerySet[PmerReport], info: Info) -> models.QuerySet[PmerReport]:
        """PUBLIC reports are visible to everyone.

        PRIVATE reports are visible only to ``UserRole.pmer_private_read_roles``
        (Super Admin, PMER User, Regional Admin, Regional User); HQ User sees
        public reports only. Signed-in regional roles see only reports tagged
        with their own region, public or private.
        """
        condition = visibility_condition(
            info.context.request.user,
            Q(visibility=ReportVisibility.PUBLIC),
            UserRole.pmer_private_read_roles(),
        )
        return queryset.filter(condition)
