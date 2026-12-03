import importlib

from django.apps import apps as django_apps

from apps.geo.factories import RegionFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase

remap_migration = importlib.import_module("apps.users.migrations.0003_remap_user_roles")


class TestRemapUserRolesMigration(TestCase):
    def _user_with_old_role(self, old_role: int, region=None) -> User:  # type: ignore[reportMissingParameterType]
        user = UserFactory.create(region=region)
        # Write the raw legacy value, bypassing enum validation.
        User.objects.filter(pk=user.pk).update(role=old_role)
        return user

    def test_forward_remap(self):
        region = RegionFactory.create()
        cases = [
            # (old role, region, expected new role, expected region)
            (remap_migration.OLD_HQ_ADMIN, None, User.Role.SUPER_ADMIN, None),
            (remap_migration.OLD_HQ_ADMIN, region, User.Role.SUPER_ADMIN, None),
            (remap_migration.OLD_REGIONAL_ADMIN, region, User.Role.REGIONAL_ADMIN, region),
            (remap_migration.OLD_STAFF, None, User.Role.HQ_USER, None),
            (remap_migration.OLD_STAFF, region, User.Role.REGIONAL_USER, region),
            (remap_migration.OLD_PARTNER, None, User.Role.HQ_USER, None),
            (remap_migration.OLD_PARTNER, region, User.Role.REGIONAL_USER, region),
            (remap_migration.OLD_VIEWER, None, User.Role.HQ_USER, None),
            (remap_migration.OLD_VIEWER, region, User.Role.REGIONAL_USER, region),
        ]
        users = [
            (self._user_with_old_role(old, reg), expected_role, expected_region)
            for old, reg, expected_role, expected_region in cases
        ]

        remap_migration.remap_forward(django_apps, None)

        for (user, expected_role, expected_region), (old, old_region, *_) in zip(users, cases, strict=True):
            with self.subTest(old_role=old, has_region=old_region is not None):
                user.refresh_from_db()
                assert user.role == expected_role
                assert user.region == expected_region

    def test_regional_admin_and_partner_do_not_swap_twice(self):
        # Old Regional Admin (20) -> 40 and old Partner (40) -> 20 must each be mapped exactly once.
        region = RegionFactory.create()
        regional_admin = self._user_with_old_role(remap_migration.OLD_REGIONAL_ADMIN, region)
        partner = self._user_with_old_role(remap_migration.OLD_PARTNER)

        remap_migration.remap_forward(django_apps, None)

        regional_admin.refresh_from_db()
        partner.refresh_from_db()
        assert regional_admin.role == User.Role.REGIONAL_ADMIN
        assert partner.role == User.Role.HQ_USER
