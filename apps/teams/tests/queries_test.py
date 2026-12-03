import typing

from apps.teams.factories import TeamFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestTeamQueries(TestCase):
    class Query:
        TEAMS = """
            query Teams($pagination: OffsetPaginationInput) {
                teams(pagination: $pagination, ordering: {name: ASC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        name
                        description
                        createdAt
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create(role=User.Role.REGIONAL_ADMIN)
        cls.team1 = TeamFactory.create(name="Alpha BDRT")
        cls.team2 = TeamFactory.create(name="Beta CBHFA")

    def test_teams_require_auth(self):
        self.logout()
        content = self.query_check(
            self.Query.TEAMS,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert "errors" in content

    def test_teams_query_authenticated(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.TEAMS,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["teams"]["totalCount"] == 2

    def test_teams_allowed_for_admin_roles(self):
        for role in (User.Role.SUPER_ADMIN, User.Role.REGIONAL_ADMIN):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                self.query_check(self.Query.TEAMS, variables={"pagination": {"limit": 10, "offset": 0}})

    def test_teams_denied_for_non_admin_roles(self):
        # Matrix: HQ User / Regional User see "All except Teams & Gallery"; PMER User is CMS PMER only.
        for role in (User.Role.HQ_USER, User.Role.REGIONAL_USER, User.Role.PMER_USER):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(
                    self.Query.TEAMS,
                    assert_errors=True,
                    variables={"pagination": {"limit": 10, "offset": 0}},
                )
                assert content["data"] is None
