import typing

from django.db.models import Q
from strawberry.permission import BasePermission
from strawberry.types import Info

from apps.users.models import User, UserRole
from utils.graphql.drf import MutationCustomErrorType
from utils.graphql.types import DeleteMutationResponseType, MutationResponseType

NOT_AUTHENTICATED_MESSAGE = "You need to be signed in to perform this action."
PERMISSION_DENIED_MESSAGE = "You do not have permission to perform this action."


def _role_denied_message(roles: tuple[UserRole, ...]) -> str:
    """Human-readable denial message listing the allowed roles."""
    if not roles:
        return PERMISSION_DENIED_MESSAGE
    labels = [str(role.label) for role in roles]
    joined = labels[0] if len(labels) == 1 else f"{', '.join(labels[:-1])} or {labels[-1]}"
    return f"You do not have permission to perform this action. Only {joined} users can do this."


def get_user(info: Info) -> User | None:
    """Return the authenticated user behind the request, or None."""
    user = info.context.request.user
    if user and user.is_authenticated:
        return typing.cast("User", user)
    return None


# ---------------------------------------------------------------------------
# Base permission classes
# ---------------------------------------------------------------------------


class IsAuthenticated(BasePermission):
    """Reject anonymous callers.

    Used on query fields where a denial becomes a top-level GraphQL error.
    Mutations should use ``IsAuthenticatedMutation`` instead so the message
    lands on the mutation payload (where the client actually reads it).
    """

    message = NOT_AUTHENTICATED_MESSAGE
    error_extensions = {"code": "NOT_AUTHENTICATED"}  # noqa: RUF012

    @typing.override
    def has_permission(self, source: typing.Any, info: Info, **_: typing.Any) -> bool:
        return get_user(info) is not None


class _RolePermission(BasePermission):
    """Base for role-checked permissions.

    Subclasses declare ``allowed_roles`` as a class-level tuple and get a
    matching ``message`` automatically. The base ``allowed_roles`` is empty so
    that the message helper is never called against it at import time.
    """

    allowed_roles: typing.ClassVar[tuple[UserRole, ...]] = ()
    # message is set per-subclass below — do NOT evaluate _role_denied_message(())
    # here as that would IndexError on an empty sequence.
    message = PERMISSION_DENIED_MESSAGE
    error_extensions = {"code": "PERMISSION_DENIED"}  # noqa: RUF012

    @typing.override
    def has_permission(self, source: typing.Any, info: Info, **_: typing.Any) -> bool:
        user = get_user(info)
        return user is not None and user.role in self.allowed_roles


class IsSuperAdmin(_RolePermission):
    """Super Admin only.

    Matrix row: Super Admin | EOC Portal + CMS | National | All sections.
    """

    allowed_roles: typing.ClassVar[tuple[UserRole, ...]] = (UserRole.SUPER_ADMIN,)
    message = _role_denied_message(allowed_roles)


class IsAdmin(_RolePermission):
    """Super Admin or Regional Admin.

    Both roles have full CRUD on the Portal + CMS (Regional Admin is further
    limited to their own region by row-level filtering in ``get_queryset``).
    Used for content mutations outside the PMER section (except Gallery,
    which has no region and is Super Admin only), for Teams queries (which
    view-only roles are excluded from), and for user management (Regional Admin only manages regional users in their own
    region, enforced in the users queries/serializer).
    """

    allowed_roles: typing.ClassVar[tuple[UserRole, ...]] = UserRole.admin_roles()
    message = _role_denied_message(allowed_roles)


class IsPmerSection(_RolePermission):
    """Access to the PMER section of the CMS.

    Super Admin and Regional Admin (full CMS CRUD) plus PMER User (EOC CMS
    only, PMER section only, no delete). Delete on PMER records uses
    ``IsAdminDelete`` separately to block PMER Users from deleting.
    """

    allowed_roles: typing.ClassVar[tuple[UserRole, ...]] = UserRole.pmer_section_roles()
    message = _role_denied_message(allowed_roles)


class IsPortalUser(_RolePermission):
    """Any role that may access the EOC Portal (queries).

    Every role may read portal data (HQ/Regional/PMER Users are view-only on
    the Portal; Teams is separately gated to IsAdmin, and private records use
    per-type role sets such as ``report_private_read_roles``). Gallery is
    readable by every role (no region or visibility split).
    """

    allowed_roles: typing.ClassVar[tuple[UserRole, ...]] = UserRole.portal_roles()
    message = _role_denied_message(allowed_roles)


# ---------------------------------------------------------------------------
# Mutation mixin helpers
# ---------------------------------------------------------------------------


class MutationPermissionMixin:
    """Report a denial inside the mutation payload instead of raising.

    Strawberry's ``PermissionExtension`` wraps the field *outside* of
    ``strawberry_django``'s error handling, so a raised permission error
    surfaces to the client as an unexplained top-level failure with
    ``data: null``. Returning the response type keeps the message on the
    payload where the rest of our validation errors already live.
    """

    response_type: typing.ClassVar[type] = MutationResponseType

    def on_unauthorized(self) -> typing.Any:
        message = getattr(self, "message", None) or NOT_AUTHENTICATED_MESSAGE
        return self.response_type(ok=False, errors=MutationCustomErrorType.generate_message(message))


class DeleteMutationPermissionMixin(MutationPermissionMixin):
    """Denial payload for delete fields (which carry no ``result``)."""

    response_type: typing.ClassVar[type] = DeleteMutationResponseType


# Authenticated (any logged-in user)
class IsAuthenticatedMutation(MutationPermissionMixin, IsAuthenticated): ...


class IsAuthenticatedDelete(DeleteMutationPermissionMixin, IsAuthenticated): ...


# Super Admin only
class IsSuperAdminMutation(MutationPermissionMixin, IsSuperAdmin): ...


class IsSuperAdminDelete(DeleteMutationPermissionMixin, IsSuperAdmin): ...


# Admin (Super Admin + Regional Admin)
class IsAdminMutation(MutationPermissionMixin, IsAdmin): ...


class IsAdminDelete(DeleteMutationPermissionMixin, IsAdmin): ...


# PMER section (admin + PMER User for C/U; use IsAdminDelete for D)
class IsPmerSectionMutation(MutationPermissionMixin, IsPmerSection): ...


# Portal read access
class IsPortalUserQuery(IsPortalUser):
    """Query-side portal access check; denial becomes a top-level GraphQL error."""


# ---------------------------------------------------------------------------
# Regional scope filtering helpers
# ---------------------------------------------------------------------------


def region_scope_condition(user: User, prefix: str = "") -> Q | None:
    """Build a Q that limits results to the regional user's assigned region.

    Returns ``None`` for national-scope roles (no restriction is needed).

    Regional roles (Regional Admin, Regional User) see only rows tagged with
    their own region: rows from other regions and rows with no region
    (national content) are hidden. Signed out, they are treated like any other
    anonymous visitor, so this only applies while logged in.
    """
    if not user.is_regional_scope:
        return None
    region_id = getattr(user, "region_id", None)
    if not region_id:
        # Regional user with no region assigned: nothing is in scope.
        return Q(pk__in=[])
    return Q(**{f"{prefix}region_id": region_id})


def visibility_condition(
    user: typing.Any,
    public: Q,
    private_roles: tuple[UserRole, ...],
    prefix: str = "",
) -> Q:
    """Build a Q for records that have a public/private split.

    - Anonymous callers see public records (matching *public*) from all regions.
    - Signed-in *private_roles* also see non-public records.
    - Signed-in regional roles are limited to their own region for both public
      and non-public records (see ``region_scope_condition``).
    """
    if not (user and user.is_authenticated):
        return public
    condition = Q() if user.role in private_roles else public
    scope = region_scope_condition(typing.cast("User", user), prefix=prefix)
    if scope is not None:
        condition &= scope
    return condition


def request_region_condition(info: Info, prefix: str = "") -> Q | None:
    """Region-scope Q for the requesting user, or None when unrestricted."""
    user = getattr(info.context.request, "user", None)
    if user is None or not user.is_authenticated:
        return None
    return region_scope_condition(typing.cast("User", user), prefix=prefix)


def apply_region_scope(queryset: typing.Any, info: Info, prefix: str = "") -> typing.Any:
    """Filter *queryset* to rows accessible by the requesting user.

    Designed for use in a strawberry-django type's ``get_queryset`` classmethod.
    Anonymous callers and national-scope roles pass through unchanged.
    """
    condition = request_region_condition(info, prefix=prefix)
    if condition is None:
        return queryset
    return queryset.filter(condition)
