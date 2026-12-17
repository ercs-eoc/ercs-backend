import typing

from apps.geo.factories import RegionFactory
from apps.teams.factories import TeamFactory, TeamMemberFactory
from apps.teams.models import TeamMember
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

        TEAM_MEMBERS = """
            query TeamMembers($filters: TeamMemberFilter) {
                teamMembers(filters: $filters) {
                    totalCount
                    results { id name sex }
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
        region = RegionFactory.create()
        cls.male_member = TeamMemberFactory.create(
            team=cls.team1,
            name="Abebe",
            position="Volunteer",
            region=region,
            sex=TeamMember.Sex.MALE,
        )
        cls.female_member = TeamMemberFactory.create(
            team=cls.team1,
            name="Hana",
            position="Volunteer",
            region=region,
            sex=TeamMember.Sex.FEMALE,
        )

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
        # HQ / Regional / PMER Users can use the Portal but see "All except Teams & Gallery".
        for role in (User.Role.HQ_USER, User.Role.REGIONAL_USER, User.Role.PMER_USER):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(
                    self.Query.TEAMS,
                    assert_errors=True,
                    variables={"pagination": {"limit": 10, "offset": 0}},
                )
                assert content["data"] is None

    def test_team_members_filter_by_sex(self):
        # NOTE: Super admin, so that members are not scoped to the user's region
        self.force_login(UserFactory.create(role=User.Role.SUPER_ADMIN))
        content = self.query_check(
            self.Query.TEAM_MEMBERS,
            variables={"filters": {"teamId": str(self.team1.pk), "sex": "FEMALE"}},
        )
        results = content["data"]["teamMembers"]["results"]
        assert [item["id"] for item in results] == [str(self.female_member.pk)]
        assert results[0]["sex"] == "FEMALE"
