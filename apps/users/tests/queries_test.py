import typing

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
                }
            }
        """

        USERS = """
            query Users {
                users(pagination: {limit: 10, offset: 0}) {
                    totalCount
                }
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

    def test_non_super_admin_cannot_list_users(self):
        for role in (User.Role.HQ_USER, User.Role.PMER_USER, User.Role.REGIONAL_ADMIN, User.Role.REGIONAL_USER):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(self.Query.USERS, assert_errors=True)
                assert content["data"] is None
