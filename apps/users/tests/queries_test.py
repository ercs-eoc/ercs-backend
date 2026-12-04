import typing

from apps.geo.factories import RegionFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestUserQueries(TestCase):
    class Query:
        ME = """
            query Me {
                me {
                    id
                    email
                    fullName
                    role
                    isActive
                    mfaEnabled
                    createdAt
                    canAccessCms
                    canAccessPortal
                }
            }
        """

        USERS = """
            query Users {
                users(pagination: {limit: 10, offset: 0}) {
                    totalCount
                    results { id }
                }
            }
        """

        USER = """
            query User($id: ID!) {
                user(id: $id) { id email }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create(
            email="test@ercs.org",
            full_name="Test User",
            role=User.Role.REGIONAL_ADMIN,
        )

    def test_me_unauthenticated(self):
        self.logout()
        content = self.query_check(self.Query.ME)
        assert content["data"]["me"] is None

    def test_me_authenticated(self):
        self.force_login(self.user)
        content = self.query_check(self.Query.ME)
        me = content["data"]["me"]
        assert me["email"] == "test@ercs.org"
        assert me["fullName"] == "Test User"
        assert me["role"] == User.Role.REGIONAL_ADMIN.name
        assert me["isActive"] is True

    def test_super_admin_can_list_users(self):
        self.force_login(UserFactory.create(role=User.Role.SUPER_ADMIN))
        content = self.query_check(self.Query.USERS)
        assert content["data"]["users"]["totalCount"] == User.objects.count()

    def test_non_admin_roles_cannot_list_users(self):
        for role in (User.Role.HQ_USER, User.Role.PMER_USER, User.Role.REGIONAL_USER):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(self.Query.USERS, assert_errors=True)
                assert content["data"] is None

    def test_regional_admin_lists_only_regional_users_in_own_region(self):
        region, other_region = RegionFactory.create_batch(2)
        admin = UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=region)
        same_region = UserFactory.create(role=User.Role.REGIONAL_USER, region=region)
        UserFactory.create(role=User.Role.REGIONAL_USER, region=other_region)
        UserFactory.create(role=User.Role.HQ_USER)
        self.force_login(admin)
        content = self.query_check(self.Query.USERS)
        assert {r["id"] for r in content["data"]["users"]["results"]} == {str(admin.pk), str(same_region.pk)}

    def test_regional_admin_cannot_fetch_user_outside_scope(self):
        region, other_region = RegionFactory.create_batch(2)
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=region))
        for target in (
            UserFactory.create(role=User.Role.REGIONAL_USER, region=other_region),
            UserFactory.create(role=User.Role.HQ_USER),
        ):
            with self.subTest(role=target.role):
                content = self.query_check(self.Query.USER, assert_errors=True, variables={"id": str(target.pk)})
                assert content["data"] is None

    def test_me_reports_frontend_access_per_role(self):
        region = RegionFactory.create()
        expected = {
            User.Role.SUPER_ADMIN: (True, True),
            User.Role.HQ_USER: (False, True),
            User.Role.PMER_USER: (True, False),
            User.Role.REGIONAL_ADMIN: (True, True),
            User.Role.REGIONAL_USER: (False, True),
        }
        for role, (cms, portal) in expected.items():
            with self.subTest(role=role):
                user_region = region if role in User.Role.regional_roles() else None
                self.force_login(UserFactory.create(role=role, region=user_region))
                me = self.query_check(self.Query.ME)["data"]["me"]
                assert (me["canAccessCms"], me["canAccessPortal"]) == (cms, portal)
