import datetime
import typing
import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django_choices_field import IntegerChoicesField
from django_stubs_ext.db.models.manager import RelatedManager

from utils.region_scope import REGION_NOT_ASSIGNED_MESSAGE

from .managers import UserManager

OTHER_REGION_USER_MESSAGE = "You can only manage Regional Admin and Regional User accounts in your own region."


class UserRole(models.IntegerChoices):
    """Access-control roles per the EOC Users Role Matrix.

    - SUPER_ADMIN: HQ EOC Team / HQ ICT. Full CRUD on the EOC Portal + CMS,
      national scope (all regions), user management.
    - HQ_USER: HQ program team / management / partners. View only, national scope.
    - PMER_USER: HQ PMER users. Read/Create/Update limited to the PMER section
      of the CMS (no delete), national scope. On the EOC Portal they see public
      data of all sections, private data only in the PMER section, and no Teams.
    - REGIONAL_ADMIN: Regional EOC Coordinators. Full CRUD on Portal + CMS,
      scoped to their assigned region.
    - REGIONAL_USER: Regional branch users. View only, scoped to their region.
    """

    SUPER_ADMIN = 10, "Super Admin"
    HQ_USER = 20, "HQ User"
    PMER_USER = 30, "PMER User"
    REGIONAL_ADMIN = 40, "Regional Admin"
    REGIONAL_USER = 50, "Regional User"

    @classmethod
    def national_roles(cls) -> tuple["UserRole", ...]:
        """Roles whose scope covers all regions."""
        return (cls.SUPER_ADMIN, cls.HQ_USER, cls.PMER_USER)

    @classmethod
    def regional_roles(cls) -> tuple["UserRole", ...]:
        """Roles whose scope is limited to the user's assigned region."""
        return (cls.REGIONAL_ADMIN, cls.REGIONAL_USER)

    @classmethod
    def admin_roles(cls) -> tuple["UserRole", ...]:
        """Roles allowed to create, update and delete content."""
        return (cls.SUPER_ADMIN, cls.REGIONAL_ADMIN)

    @classmethod
    def view_only_roles(cls) -> tuple["UserRole", ...]:
        """Roles with read-only access."""
        return (cls.HQ_USER, cls.REGIONAL_USER)

    @classmethod
    def cms_roles(cls) -> tuple["UserRole", ...]:
        """Roles that may sign in to the EOC CMS."""
        return (cls.SUPER_ADMIN, cls.PMER_USER, cls.REGIONAL_ADMIN)

    @classmethod
    def portal_roles(cls) -> tuple["UserRole", ...]:
        """Roles that may sign in to the EOC Portal."""
        return (cls.SUPER_ADMIN, cls.HQ_USER, cls.PMER_USER, cls.REGIONAL_ADMIN, cls.REGIONAL_USER)

    @classmethod
    def report_private_read_roles(cls) -> tuple["UserRole", ...]:
        """Roles that may see private Reports (and their summaries).

        Regional roles are further limited to their own region (see
        ``region_scope_condition``). PMER User sees public Reports only.
        """
        return (cls.SUPER_ADMIN, cls.HQ_USER, cls.REGIONAL_ADMIN, cls.REGIONAL_USER)

    @classmethod
    def pmer_section_roles(cls) -> tuple["UserRole", ...]:
        """Roles that may manage the PMER section."""
        return (cls.SUPER_ADMIN, cls.PMER_USER, cls.REGIONAL_ADMIN)

    @classmethod
    def pmer_private_read_roles(cls) -> tuple["UserRole", ...]:
        """Roles that may see private PMER reports.

        Regional roles are further limited to their own region (see
        ``region_scope_condition``). HQ User sees public PMER reports only.
        """
        return (cls.SUPER_ADMIN, cls.PMER_USER, cls.REGIONAL_ADMIN, cls.REGIONAL_USER)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user model with email as the login identifier.

    Roles drive access control throughout the app (see UserRole). Regional
    roles (REGIONAL_ADMIN, REGIONAL_USER) are scoped to the region set on
    `region`; national roles must not have one.
    """

    Role = UserRole  # convenience alias

    id = models.UUIDField[uuid.UUID, uuid.UUID](
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    email = models.EmailField[str, str](unique=True)
    full_name = models.CharField[str, str](max_length=255)
    role: int = IntegerChoicesField(choices_enum=UserRole)  # type: ignore[reportAssignmentType]
    region = models.ForeignKey(
        "geo.AdminArea",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="regional_admins",
        help_text="Region scoping for REGIONAL_ADMIN and REGIONAL_USER; must be a REGION-level area.",
    )
    if typing.TYPE_CHECKING:
        region_id: uuid.UUID | None  # set by the region FK
    is_active = models.BooleanField[bool, bool](default=True)  # type: ignore[reportAssignmentType]
    is_staff = models.BooleanField[bool, bool](default=False)
    mfa_enabled = models.BooleanField[bool, bool](default=False)
    created_at = models.DateTimeField[datetime.datetime, datetime.datetime](auto_now_add=True)

    # last_login is provided by AbstractBaseUser

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    # reverse relation type hints
    uploaded_reports: typing.ClassVar[RelatedManager["apps.reports.models.Report"]]  # type: ignore[name-defined]  # noqa: F821
    news_posts: typing.ClassVar[RelatedManager["apps.content.models.NewsPost"]]  # type: ignore[name-defined]  # noqa: F821

    class Meta:  # type: ignore[reportIncompatibleVariableOverride]
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ["full_name"]

    @typing.override
    def __str__(self) -> str:
        return f"{self.full_name} <{self.email}>"

    # --- scope helpers -------------------------------------------------

    @property
    def is_national_scope(self) -> bool:
        """True when this role is not limited to a single region."""
        return self.role in UserRole.national_roles()

    @property
    def is_regional_scope(self) -> bool:
        """True when this role is limited to the region on `self.region`."""
        return self.role in UserRole.regional_roles()

    @property
    def is_content_admin(self) -> bool:
        """True when this role may create, update and delete content."""
        return self.role in UserRole.admin_roles()

    @property
    def can_access_cms(self) -> bool:
        """True when this role may use the EOC CMS frontend."""
        return self.role in UserRole.cms_roles()

    @property
    def can_access_portal(self) -> bool:
        """True when this role may use the EOC Portal frontend."""
        return self.role in UserRole.portal_roles()

    # --- user management ---------------------------------------------

    def user_management_error(self, target: "User") -> str | None:
        """Why this user may not manage *target*, or None when allowed.

        Super Admin manages everyone. Regional Admin manages only regional-role
        users in their own region. Every other role manages nobody (the GraphQL
        permission classes reject them before this is reached).
        """
        if self.role == UserRole.SUPER_ADMIN:
            return None
        if self.role != UserRole.REGIONAL_ADMIN:
            return OTHER_REGION_USER_MESSAGE
        if self.region.id is None:
            return REGION_NOT_ASSIGNED_MESSAGE
        if target.role not in UserRole.regional_roles() or target.region_id != self.region_id:
            return OTHER_REGION_USER_MESSAGE
        return None

    def accessible_region_ids(self) -> set[uuid.UUID] | None:
        """Region ids this user may see data for.

        Returns None for national roles, meaning "no restriction".
        Regional roles get exactly their assigned region.
        """
        if not self.is_regional_scope:
            return None
        return {self.region.id} if self.region else set()
