import typing

from apps.geo.factories import RegionFactory
from apps.teams.factories import TeamFactory, TeamMemberFactory
from apps.teams.models import Team, TeamMember
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestTeamMutations(TestCase):
    class Mutation:
        CREATE_TEAM = """
            mutation CreateTeam($data: TeamCreateInput!) {
                createTeam(data: $data) {
                    ... on TeamTypeMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            name
                        }
                    }
                }
            }
        """

        UPDATE_TEAM = """
            mutation UpdateTeam($id: ID!, $data: TeamUpdateInput!) {
                updateTeam(id: $id, data: $data) {
                    ... on TeamTypeMutationResponseType{


                    ok
                    errors
                    result {
                        id
                        name
                    }
                }
            }
        }
        """

        DELETE_TEAM = """
            mutation DeleteTeam($id: ID!) {
                deleteTeam(id: $id) {
                    ok
                    errors
                }
            }
        """

        DELETE_TEAM_MEMBER = """
            mutation DeleteTeamMember($id: ID!) {
                deleteTeamMember(id: $id) {
                    ok
                    errors
                }
            }
        """

        CREATE_TEAM_MEMBER = """
            mutation CreateTeamMember($data: TeamMemberCreateInput!) {
                createTeamMember(data: $data) {
                    ... on TeamMemberTypeMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            name
                            sex
                        }
                    }
                }
            }
        """

        UPDATE_TEAM_MEMBER = """
            mutation UpdateTeamMember($id: ID!, $data: TeamMemberUpdateInput!) {
                updateTeamMember(id: $id, data: $data) {
                    ... on TeamMemberTypeMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            name
                            sex
                        }
                    }
                }
            }
        """

        BULK_CREATE_TEAM_MEMBERS = """
            mutation BulkCreateTeamMembers($data: TeamMemberBulkCreateInput!) {
                bulkCreateTeamMembers(data: $data) {
                    ... on TeamMemberTypeListMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            teamId
                            name
                            position
                            email
                            phoneNumber
                            sex
                            region
                            woreda
                            training
                            fieldOfStudy
                            order
                        }
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = UserFactory.create(is_staff=True, role=User.Role.SUPER_ADMIN)
        cls.viewer = UserFactory.create(role=User.Role.HQ_USER)

    def test_create_team(self):
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.CREATE_TEAM,
            variables={"data": {"name": "Rapid Response"}},
        )
        resp = content["data"]["createTeam"]
        assert resp["ok"] is True
        assert resp["result"]["name"] == "Rapid Response"

    def test_viewer_cannot_create_team(self):
        self.force_login(self.viewer)
        content = self.query_check(
            self.Mutation.CREATE_TEAM,
            variables={"data": {"name": "Blocked"}},
        )
        self.assert_permission_denied(content, "createTeam")

    def test_update_team(self):
        self.force_login(self.staff)
        # First create
        create_content = self.query_check(
            self.Mutation.CREATE_TEAM,
            variables={"data": {"name": "Old Name"}},
        )
        team_id = create_content["data"]["createTeam"]["result"]["id"]

        # Then update
        content = self.query_check(
            self.Mutation.UPDATE_TEAM,
            variables={"id": team_id, "data": {"name": "New Name"}},
        )
        resp = content["data"]["updateTeam"]
        assert resp["ok"] is True
        assert resp["result"]["name"] == "New Name"

    def test_bulk_create_team_members_all_fields(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        members = [
            {
                "team": self.gID(team.pk),
                "name": f"Member {i}",
                "position": "Volunteer",
                "email": f"member{i}@example.com",
                "phoneNumber": f"+25190000000{i}",
                "sex": self.genum(TeamMember.Sex.FEMALE),
                "region": self.gID(region.pk),
                "training": "First Aid",
                "fieldOfStudy": "Public Health",
                "order": i,
            }
            for i in range(3)
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is True
        assert resp["errors"] is None
        assert len(resp["result"]) == 3
        assert TeamMember.objects.count() == 3
        first = resp["result"][0]
        assert first["name"] == "Member 0"
        assert first["teamId"] == self.gID(team.pk)
        assert first["region"] == self.gID(region.pk)
        assert first["sex"] == self.genum(TeamMember.Sex.FEMALE)

    def test_bulk_create_team_members_minimal_required_fields(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        members = [
            {
                "team": self.gID(team.pk),
                "name": "Only Required",
                "position": "Lead",
                "email": "row1@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": self.gID(region.pk),
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is True
        assert len(resp["result"]) == 1
        assert TeamMember.objects.count() == 1
        assert resp["result"][0]["region"] == self.gID(region.pk)
        assert resp["result"][0]["sex"] == self.genum(TeamMember.Sex.MALE)

    def test_bulk_create_team_members_without_region_fails(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        members = [
            # region is required in the schema -> request must fail at validation
            {
                "team": self.gID(team.pk),
                "name": "No Region",
                "position": "Lead",
                "email": "row@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            assert_errors=True,
            variables={"data": {"members": members}},
        )
        assert "errors" in content
        assert TeamMember.objects.count() == 0

    def test_bulk_create_team_members_without_sex_fails(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        members = [
            # sex is required in the schema -> request must fail at validation
            {
                "team": self.gID(team.pk),
                "name": "No Sex",
                "position": "Lead",
                "email": "row@example.com",
                "region": self.gID(region.pk),
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            assert_errors=True,
            variables={"data": {"members": members}},
        )
        assert "errors" in content
        assert TeamMember.objects.count() == 0

    def test_create_team_member(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        content = self.query_check(
            self.Mutation.CREATE_TEAM_MEMBER,
            variables={
                "data": {
                    "team": self.gID(team.pk),
                    "name": "Created",
                    "position": "Lead",
                    "email": "row2@example.com",
                    "sex": self.genum(TeamMember.Sex.FEMALE),
                    "region": self.gID(region.pk),
                },
            },
        )
        resp = content["data"]["createTeamMember"]
        assert resp["ok"] is True, resp
        assert resp["result"]["sex"] == self.genum(TeamMember.Sex.FEMALE)

    def test_create_team_member_without_sex_fails(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        content = self.query_check(
            self.Mutation.CREATE_TEAM_MEMBER,
            assert_errors=True,
            variables={
                "data": {
                    "team": self.gID(team.pk),
                    "name": "No Sex",
                    "position": "Lead",
                    "email": "row@example.com",
                    "region": self.gID(region.pk),
                },
            },
        )
        assert "errors" in content
        assert TeamMember.objects.count() == 0

    def test_update_team_member_without_sex_keeps_sex(self):
        self.force_login(self.staff)
        member = TeamMemberFactory.create(
            name="Before",
            sex=TeamMember.Sex.FEMALE,
        )
        content = self.query_check(
            self.Mutation.UPDATE_TEAM_MEMBER,
            variables={"id": str(member.pk), "data": {"name": "After"}},
        )
        resp = content["data"]["updateTeamMember"]
        assert resp["ok"] is True, resp
        assert resp["result"]["name"] == "After"
        assert resp["result"]["sex"] == self.genum(TeamMember.Sex.FEMALE)

    def test_update_team_member_with_null_sex_fails(self):
        self.force_login(self.staff)
        member = TeamMemberFactory.create(
            name="Member",
            sex=TeamMember.Sex.FEMALE,
        )
        content = self.query_check(
            self.Mutation.UPDATE_TEAM_MEMBER,
            variables={"id": str(member.pk), "data": {"sex": None}},
        )
        resp = content["data"]["updateTeamMember"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        member.refresh_from_db()
        assert member.sex == TeamMember.Sex.FEMALE

    def test_bulk_create_with_invalid_region_fails(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        members = [
            {
                "team": self.gID(team.pk),
                "name": "Bad Region",
                "position": "Lead",
                "email": "row3@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": "00000000-0000-0000-0000-000000000000",
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        assert TeamMember.objects.count() == 0

    def test_bulk_create_empty_list(self):
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": []}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is True
        assert resp["result"] == []
        assert TeamMember.objects.count() == 0

    def test_bulk_create_is_atomic_when_a_row_is_invalid(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        region = RegionFactory.create()
        members = [
            {
                "team": self.gID(team.pk),
                "name": "Valid",
                "position": "Lead",
                "email": "row4@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": self.gID(region.pk),
            },
            # schema-valid but serializer-invalid (bad email) -> whole batch must fail
            {
                "team": self.gID(team.pk),
                "name": "Invalid",
                "position": "Lead",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": self.gID(region.pk),
                "email": "not-an-email",
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        assert resp["result"] is None
        # atomicity: the valid row must NOT have been persisted
        assert TeamMember.objects.count() == 0

    def test_bulk_create_with_invalid_team_fails(self):
        self.force_login(self.staff)
        region = RegionFactory.create()
        members = [
            {
                "team": "00000000-0000-0000-0000-000000000000",
                "name": "Orphan",
                "position": "Lead",
                "email": "row5@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": self.gID(region.pk),
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        assert TeamMember.objects.count() == 0

    def test_viewer_cannot_bulk_create_team_members(self):
        self.force_login(self.viewer)
        team = TeamFactory.create()
        region = RegionFactory.create()
        members = [
            {
                "team": self.gID(team.pk),
                "name": "Blocked",
                "position": "Lead",
                "email": "row6@example.com",
                "sex": self.genum(TeamMember.Sex.MALE),
                "region": self.gID(region.pk),
            },
        ]
        content = self.query_check(
            self.Mutation.BULK_CREATE_TEAM_MEMBERS,
            variables={"data": {"members": members}},
        )
        self.assert_permission_denied(content, "bulkCreateTeamMembers")
        assert TeamMember.objects.count() == 0

    def test_staff_can_delete_team(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": str(team.pk)},
        )
        resp = content["data"]["deleteTeam"]
        assert resp["ok"] is True, resp
        assert not Team.objects.filter(pk=team.pk).exists()

    def test_regional_admin_cannot_create_update_delete_team(self):
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN))
        content = self.query_check(
            self.Mutation.CREATE_TEAM,
            variables={"data": {"name": "Blocked"}},
        )
        self.assert_permission_denied(content, "createTeam")
        assert not Team.objects.filter(name="Blocked").exists()

        team = TeamFactory.create(name="Kept")
        content = self.query_check(
            self.Mutation.UPDATE_TEAM,
            variables={"id": str(team.pk), "data": {"name": "Renamed"}},
        )
        self.assert_permission_denied(content, "updateTeam")
        assert Team.objects.get(pk=team.pk).name == "Kept"

        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": str(team.pk)},
        )
        self.assert_permission_denied(content, "deleteTeam")
        assert Team.objects.filter(pk=team.pk).exists()

    def test_viewer_cannot_delete_team(self):
        self.force_login(self.viewer)
        team = TeamFactory.create()
        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": str(team.pk)},
        )
        self.assert_permission_denied(content, "deleteTeam")
        assert Team.objects.filter(pk=team.pk).exists()

    def test_deleting_missing_team_is_reported_on_the_payload(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        team_id = str(team.pk)
        team.delete()
        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": team_id},
        )
        resp = content["data"]["deleteTeam"]
        assert resp["ok"] is False, resp
        assert resp["errors"][0]["messages"] == "This Team no longer exists. It may already have been deleted."

    def test_staff_can_delete_team_member(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        member = TeamMemberFactory.create(
            team=team,
            name="Gone",
        )
        content = self.query_check(
            self.Mutation.DELETE_TEAM_MEMBER,
            variables={"id": str(member.pk)},
        )
        resp = content["data"]["deleteTeamMember"]
        assert resp["ok"] is True, resp
        assert not TeamMember.objects.filter(pk=member.pk).exists()

    def test_viewer_cannot_delete_team_member(self):
        self.force_login(self.viewer)
        team = TeamFactory.create()
        member = TeamMemberFactory.create(
            team=team,
            name="Stays",
        )
        content = self.query_check(
            self.Mutation.DELETE_TEAM_MEMBER,
            variables={"id": str(member.pk)},
        )
        self.assert_permission_denied(content, "deleteTeamMember")
        assert TeamMember.objects.filter(pk=member.pk).exists()

    def test_deleting_team_cascades_to_members(self):
        self.force_login(self.staff)
        team = TeamFactory.create()
        TeamMemberFactory.create(
            team=team,
            name="Member",
        )
        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": str(team.pk)},
        )
        resp = content["data"]["deleteTeam"]
        assert resp["ok"] is True, resp
        assert not TeamMember.objects.filter(team_id=team.pk).exists()

    def test_deleting_with_a_malformed_id_is_reported_on_the_payload(self):
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.DELETE_TEAM,
            variables={"id": ""},
        )
        resp = content["data"]["deleteTeam"]
        assert resp["ok"] is False, resp
        assert resp["errors"][0]["messages"] == "This Team no longer exists. It may already have been deleted."


class TestTeamMemberRegionScope(TestCase):
    M = TestTeamMutations.Mutation

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.own_region, cls.other_region = RegionFactory.create_batch(2)
        cls.team = TeamFactory.create()

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=self.own_region))

    def _bulk_create(self, region):  # type: ignore[reportMissingParameterType]
        member = {
            "team": self.gID(self.team.pk),
            "name": "M",
            "position": "Volunteer",
            "email": "row7@example.com",
            "sex": self.genum(TeamMember.Sex.MALE),
            "region": self.gID(region.pk),
        }
        content = self.query_check(self.M.BULK_CREATE_TEAM_MEMBERS, variables={"data": {"members": [member]}})
        return content["data"]["bulkCreateTeamMembers"]

    def test_bulk_create_in_own_region(self):
        assert self._bulk_create(self.own_region)["ok"] is True

    def test_cannot_bulk_create_in_other_region(self):
        assert self._bulk_create(self.other_region)["ok"] is False
        assert not TeamMember.objects.filter(region=self.other_region).exists()

    def test_cannot_delete_other_region_member(self):
        member = TeamMemberFactory.create(
            team=self.team,
            name="X",
            region=self.other_region,
        )
        content = self.query_check(self.M.DELETE_TEAM_MEMBER, variables={"id": str(member.pk)})
        assert content["data"]["deleteTeamMember"]["ok"] is False
        assert TeamMember.objects.filter(pk=member.pk).exists()

    def test_bulk_create_cannot_update_other_region_member(self):
        member = TeamMemberFactory.create(
            team=self.team,
            name="Original",
            email="x@example.com",
            region=self.other_region,
        )
        row = {
            "team": self.gID(self.team.pk),
            "name": "Hijacked",
            "position": "P",
            "email": "X@example.com",
            "sex": self.genum(TeamMember.Sex.MALE),
            "region": self.gID(self.own_region.pk),
        }
        content = self.query_check(self.M.BULK_CREATE_TEAM_MEMBERS, variables={"data": {"members": [row]}})
        resp = content["data"]["bulkCreateTeamMembers"]
        assert resp["ok"] is False
        assert resp["errors"][0]["messages"] == "You can only manage records in your own region."
        member.refresh_from_db()
        assert member.name == "Original"
        assert member.region == self.other_region


class TestTeamMemberDuplicateEmail(TestCase):
    M = TestTeamMutations.Mutation

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = UserFactory.create(is_staff=True, role=User.Role.SUPER_ADMIN)
        cls.region = RegionFactory.create()
        cls.team, cls.other_team = TeamFactory.create_batch(2)

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(self.staff)
        self.member = TeamMemberFactory.create(
            team=self.team,
            name="Existing",
            email="existing@example.com",
            phone_number="+251900000000",
            sex=TeamMember.Sex.FEMALE,
            region=self.region,
            order=5,
        )

    def _row(self, **kwargs: typing.Any) -> dict[str, typing.Any]:
        return {
            "team": self.gID(self.team.pk),
            "name": "Row",
            "position": "Volunteer",
            "email": "row@example.com",
            "sex": self.genum(TeamMember.Sex.FEMALE),
            "region": self.gID(self.region.pk),
            **kwargs,
        }

    def _bulk_create(self, *rows: dict[str, typing.Any]) -> dict[str, typing.Any]:
        content = self.query_check(self.M.BULK_CREATE_TEAM_MEMBERS, variables={"data": {"members": list(rows)}})
        return content["data"]["bulkCreateTeamMembers"]

    def test_bulk_create_updates_existing_and_creates_new(self):
        resp = self._bulk_create(
            self._row(name="Updated", email="Existing@Example.com"),
            self._row(name="New", email="new@example.com"),
        )
        assert resp["ok"] is True, resp
        assert TeamMember.objects.count() == 2
        assert resp["result"][0]["id"] == self.gID(self.member.pk)
        self.member.refresh_from_db()
        assert self.member.name == "Updated"
        assert self.member.position == "Volunteer"
        # Fields left out of the row keep their value
        assert self.member.phone_number == "+251900000000"
        assert self.member.order == 5

    def test_bulk_create_same_email_twice_keeps_last_row(self):
        resp = self._bulk_create(
            self._row(name="First", email="twice@example.com"),
            self._row(name="Last", email="twice@example.com"),
        )
        assert resp["ok"] is True, resp
        assert TeamMember.objects.get(email="twice@example.com").name == "Last"

    def test_bulk_create_same_email_in_other_team_moves_member(self):
        resp = self._bulk_create(self._row(team=self.gID(self.other_team.pk), email=self.member.email))
        assert resp["ok"] is True, resp
        self.member.refresh_from_db()
        assert self.member.team == self.other_team
        assert TeamMember.objects.count() == 1

    def test_email_is_required(self):
        row = self._row()
        del row["email"]
        for mutation, data in (
            (self.M.CREATE_TEAM_MEMBER, row),
            (self.M.BULK_CREATE_TEAM_MEMBERS, {"members": [row]}),
        ):
            content = self.query_check(mutation, assert_errors=True, variables={"data": data})
            assert "errors" in content

        resp = self._bulk_create(self._row(email=""))
        assert resp["ok"] is False
        assert resp["errors"][0]["field"] == "email"
        for email in ("", None):
            content = self.query_check(
                self.M.UPDATE_TEAM_MEMBER,
                variables={"id": str(self.member.pk), "data": {"email": email}},
            )
            assert content["data"]["updateTeamMember"]["ok"] is False
        assert TeamMember.objects.count() == 1

    def test_create_with_duplicate_email_fails(self):
        content = self.query_check(
            self.M.CREATE_TEAM_MEMBER,
            variables={"data": self._row(team=self.gID(self.other_team.pk), email="EXISTING@example.com")},
        )
        resp = content["data"]["createTeamMember"]
        assert resp["ok"] is False
        assert resp["errors"][0]["field"] == "email"
        assert TeamMember.objects.count() == 1

    def test_update_email(self):
        other = TeamMemberFactory.create(
            team=self.team,
            name="Other",
            region=self.region,
        )
        for pk, email, ok in (
            (other.pk, self.member.email, False),
            (other.pk, "other@example.com", True),
            # Re-sending a member's own email is not a duplicate
            (self.member.pk, self.member.email, True),
        ):
            content = self.query_check(self.M.UPDATE_TEAM_MEMBER, variables={"id": str(pk), "data": {"email": email}})
            assert content["data"]["updateTeamMember"]["ok"] is ok, content
