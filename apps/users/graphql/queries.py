import typing

import strawberry
import strawberry_django
from asgiref.sync import sync_to_async
from django.db.models import QuerySet
from strawberry_django.fields.field import StrawberryDjangoField
from strawberry_django.pagination import OffsetPaginated

from apps.users.managers import manageable_users_condition
from apps.users.models import User
from main.graphql.context import Info
from main.graphql.permissions import IsAdmin

from .filters import UserFilter
from .orders import UserOrder
from .types import UserMeType, UserType


class ManageableUsersField(StrawberryDjangoField):
    """Limit a users field to the accounts the caller may manage."""

    @typing.override
    def get_queryset(self, queryset: QuerySet[User], info: Info, **kwargs: typing.Any) -> QuerySet[User]:
        condition = manageable_users_condition(info.context.request.user)
        if condition is not None:
            queryset = queryset.filter(condition)
        return super().get_queryset(queryset, info, **kwargs)


@strawberry.type
class Query:
    @strawberry.field
    @sync_to_async
    def me(self, info: Info) -> UserMeType | None:
        user = info.context.request.user
        if user.is_authenticated:
            return user  # type: ignore[reportGeneralTypeIssues]
        return None

    # Super Admin sees everyone; Regional Admin only regional users in their own region.
    users: OffsetPaginated[UserType] = strawberry_django.offset_paginated(
        filters=UserFilter,
        ordering=UserOrder,
        permission_classes=[IsAdmin],
        field_cls=ManageableUsersField,
    )

    user: UserType = strawberry_django.field(permission_classes=[IsAdmin], field_cls=ManageableUsersField)
