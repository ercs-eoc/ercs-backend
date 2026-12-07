import typing

from apps.geo.factories import AdminAreaFactory, RegionFactory
from apps.geo.models import AdminAreaLevel
from apps.users.factories import UserFactory
from apps.users.models import OTHER_REGION_USER_MESSAGE, User
from main.tests import TestCase


class TestUserMutations(TestCase):
    class Mutation:
        CREATE_USER = """
            mutation CreateUser($data: UserCreateInput!) {
                createUser(data: $data) {
                    ... on UserTypeMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            email
                            fullName
                            role
                            isActive
                        }
                    }
                }
            }
        """

        UPDATE_USER = """
            mutation UpdateUser($id: ID!, $data: UserUpdateInput!) {
                updateUser(id: $id, data: $data) {
                    ... on UserTypeMutationResponseType {
                        ok
                        errors
                        result {
                            id
                            email
                            fullName
                            role
                            isActive
                        }
                    }
                }
            }
        """

        DELETE_USER = """
            mutation DeleteUser($id: ID!) {
                deleteUser(id: $id) {
                    ok
                    errors
                }
            }
        """

        RESET_USER_PASSWORD = """
            mutation ResetUserPassword($id: ID!, $newPassword: String!) {
                resetUserPassword(id: $id, newPassword: $newPassword) {
                    ... on UserTypeMutationResponseType {
                        ok
                        errors
                    }
                }
            }
        """

        UPDATE_MY_PASSWORD = """
            mutation UpdateMyPassword($data: PasswordUpdateInput!) {
                updateMyPassword(data: $data) {
                    ... on UserTypeMutationResponseType {
                        ok
                        errors
                    }
                }
            }
        """

        LOGIN = """
            mutation Login($email: String!, $password: String!) {
                login(email: $email, password: $password) {
                    id
                    email
                    role
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.super_admin = UserFactory.create(role=User.Role.SUPER_ADMIN)
        cls.region = RegionFactory.create()
        cls.other_region = RegionFactory.create()
        cls.staff = UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=cls.region)
        cls.viewer = UserFactory.create(role=User.Role.HQ_USER)

    def assert_refused(self, content: dict[str, typing.Any], operation: str, message: str) -> None:
        assert "errors" not in content, content
        resp = content["data"][operation]
        assert resp["ok"] is False, content
        assert message in str(resp["errors"]), content

    # ------------------------------------------------------------------
    # login
    # ------------------------------------------------------------------

    def test_login_valid_credentials(self):
        user = UserFactory.create(role=User.Role.REGIONAL_ADMIN, password="correcthorsebattery")
        content = self.query_check(
            self.Mutation.LOGIN,
            variables={"email": user.email, "password": "correcthorsebattery"},
        )
        result = content["data"]["login"]
        assert result["email"] == user.email
        assert result["role"] == User.Role.REGIONAL_ADMIN.name

    def test_login_invalid_credentials(self):
        self.query_check(
            self.Mutation.LOGIN,
            assert_errors=True,
            variables={"email": "nobody@ercs.org", "password": "wrongpassword"},
        )

    # ------------------------------------------------------------------
    # createUser
    # ------------------------------------------------------------------

    def test_super_admin_can_create_user(self):
        self.force_login(self.super_admin)
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "newstaff@ercs.org",
                    "fullName": "New Staff",
                    "password": "securepassword123",
                    "role": User.Role.HQ_USER.name,
                },
            },
        )
        resp = content["data"]["createUser"]
        assert resp["ok"] is True
        assert resp["errors"] is None
        assert resp["result"]["email"] == "newstaff@ercs.org"
        assert resp["result"]["fullName"] == "New Staff"
        assert resp["result"]["role"] == User.Role.HQ_USER.name
        assert resp["result"]["isActive"] is True
        assert User.objects.filter(email="newstaff@ercs.org").exists()

    def test_national_role_cannot_be_assigned_with_region(self):
        region = AdminAreaFactory.create(level=AdminAreaLevel.REGION)
        self.force_login(self.super_admin)
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "regionalhq@ercs.org",
                    "fullName": "Regional HQ",
                    "password": "securepassword123",
                    "role": User.Role.SUPER_ADMIN.name,
                    "region": self.gID(region.pk),
                },
            },
        )
        resp = content["data"]["createUser"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        assert not User.objects.filter(email="regionalhq@ercs.org").exists()

    def test_regional_role_requires_region(self):
        self.force_login(self.super_admin)
        for role in (User.Role.REGIONAL_ADMIN, User.Role.REGIONAL_USER):
            with self.subTest(role=role):
                email = f"noregion-{role.value}@ercs.org"
                content = self.query_check(
                    self.Mutation.CREATE_USER,
                    variables={
                        "data": {
                            "email": email,
                            "fullName": "No Region",
                            "password": "securepassword123",
                            "role": role.name,
                        },
                    },
                )
                resp = content["data"]["createUser"]
                assert resp["ok"] is False
                assert not User.objects.filter(email=email).exists()

    def test_region_must_be_region_level(self):
        zone = AdminAreaFactory.create(level=AdminAreaLevel.ZONE)
        self.force_login(self.super_admin)
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "zone@ercs.org",
                    "fullName": "Zone User",
                    "password": "securepassword123",
                    "role": User.Role.REGIONAL_USER.name,
                    "region": self.gID(zone.pk),
                },
            },
        )
        resp = content["data"]["createUser"]
        assert resp["ok"] is False
        assert "not a region" in str(resp["errors"])
        assert not User.objects.filter(email="zone@ercs.org").exists()

    def test_super_admin_can_create_regional_user_with_region(self):
        region = AdminAreaFactory.create(level=AdminAreaLevel.REGION)
        self.force_login(self.super_admin)
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "regional@ercs.org",
                    "fullName": "Regional",
                    "password": "securepassword123",
                    "role": User.Role.REGIONAL_USER.name,
                    "region": self.gID(region.pk),
                },
            },
        )
        resp = content["data"]["createUser"]
        assert resp["ok"] is True, resp
        assert User.objects.get(email="regional@ercs.org").region.id == region.pk

    def test_non_admin_roles_cannot_create_user(self):
        for role in (User.Role.HQ_USER, User.Role.PMER_USER, User.Role.REGIONAL_USER):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(
                    self.Mutation.CREATE_USER,
                    variables={
                        "data": {
                            "email": f"blocked-{role.value}@ercs.org",
                            "fullName": "Blocked",
                            "password": "password123",
                            "role": User.Role.HQ_USER.name,
                        },
                    },
                )
                self.assert_permission_denied(content, "createUser")

    def test_regional_admin_cannot_create_national_user(self):
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "blocked@ercs.org",
                    "fullName": "Blocked",
                    "password": "password123",
                    "role": User.Role.HQ_USER.name,
                },
            },
        )
        self.assert_refused(content, "createUser", OTHER_REGION_USER_MESSAGE)

    def test_unauthenticated_cannot_create_user(self):
        self.logout()
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "anon@ercs.org",
                    "fullName": "Anon",
                    "password": "password123",
                    "role": User.Role.HQ_USER.name,
                },
            },
        )
        self.assert_permission_denied(content, "createUser")

    # ------------------------------------------------------------------
    # updateUser
    # ------------------------------------------------------------------

    def test_super_admin_can_update_user(self):
        self.force_login(self.super_admin)
        target = UserFactory.create(role=User.Role.HQ_USER, is_active=True)
        content = self.query_check(
            self.Mutation.UPDATE_USER,
            variables={
                "id": self.gID(target.pk),
                "data": {"fullName": "Updated Name", "isActive": False},
            },
        )
        resp = content["data"]["updateUser"]
        assert resp["ok"] is True
        assert resp["result"]["fullName"] == "Updated Name"
        assert resp["result"]["isActive"] is False

    def test_regional_admin_cannot_update_national_user(self):
        self.force_login(self.staff)
        target = UserFactory.create(role=User.Role.HQ_USER)
        content = self.query_check(
            self.Mutation.UPDATE_USER,
            variables={"id": self.gID(target.pk), "data": {"fullName": "Hacked"}},
        )
        self.assert_refused(content, "updateUser", OTHER_REGION_USER_MESSAGE)

    # ------------------------------------------------------------------
    # deleteUser
    # ------------------------------------------------------------------

    def test_super_admin_can_delete_user(self):
        self.force_login(self.super_admin)
        target = UserFactory.create()
        content = self.query_check(
            self.Mutation.DELETE_USER,
            variables={"id": self.gID(target.pk)},
        )
        resp = content["data"]["deleteUser"]
        assert resp["ok"] is True

        target.refresh_from_db()
        assert target.is_active is False

    def test_super_admin_cannot_delete_self(self):
        self.force_login(self.super_admin)
        content = self.query_check(
            self.Mutation.DELETE_USER,
            variables={"id": self.gID(self.super_admin.pk)},
        )
        resp = content["data"]["deleteUser"]
        assert resp["ok"] is False
        assert resp["errors"] is not None

        self.super_admin.refresh_from_db()
        assert self.super_admin.is_active is True

    def test_regional_admin_cannot_delete_national_user(self):
        self.force_login(self.staff)
        target = UserFactory.create()
        content = self.query_check(
            self.Mutation.DELETE_USER,
            variables={"id": self.gID(target.pk)},
        )
        self.assert_refused(content, "deleteUser", OTHER_REGION_USER_MESSAGE)

    # ------------------------------------------------------------------
    # resetUserPassword
    # ------------------------------------------------------------------

    def test_super_admin_can_reset_password(self):
        self.force_login(self.super_admin)
        target = UserFactory.create(password="oldpassword")
        content = self.query_check(
            self.Mutation.RESET_USER_PASSWORD,
            variables={"id": self.gID(target.pk), "newPassword": "brandnewpassword"},
        )
        resp = content["data"]["resetUserPassword"]
        assert resp["ok"] is True
        target.refresh_from_db()
        assert target.check_password("brandnewpassword")

    def test_regional_admin_cannot_reset_password_national_user(self):
        self.force_login(self.staff)
        target = UserFactory.create(password="oldpassword")
        content = self.query_check(
            self.Mutation.RESET_USER_PASSWORD,
            variables={"id": self.gID(target.pk), "newPassword": "newpassword"},
        )
        self.assert_refused(content, "resetUserPassword", OTHER_REGION_USER_MESSAGE)

    # ------------------------------------------------------------------
    # updateMyPassword
    # ------------------------------------------------------------------

    def test_user_can_update_own_password(self):
        user = UserFactory.create(password="currentpassword")
        self.force_login(user)
        content = self.query_check(
            self.Mutation.UPDATE_MY_PASSWORD,
            variables={
                "data": {
                    "currentPassword": "currentpassword",
                    "newPassword": "updatedpassword",
                },
            },
        )
        resp = content["data"]["updateMyPassword"]
        assert resp["ok"] is True
        assert resp["errors"] is None
        user.refresh_from_db()
        assert user.check_password("updatedpassword")

    def test_wrong_current_password_is_rejected(self):
        user = UserFactory.create(password="realpassword")
        self.force_login(user)
        content = self.query_check(
            self.Mutation.UPDATE_MY_PASSWORD,
            variables={
                "data": {
                    "currentPassword": "wrongpassword",
                    "newPassword": "newpassword",
                },
            },
        )
        resp = content["data"]["updateMyPassword"]
        assert resp["ok"] is False
        assert resp["errors"] is not None
        user.refresh_from_db()
        assert user.check_password("realpassword")

    def test_unauthenticated_cannot_update_password(self):
        self.logout()
        content = self.query_check(
            self.Mutation.UPDATE_MY_PASSWORD,
            variables={
                "data": {
                    "currentPassword": "any",
                    "newPassword": "any",
                },
            },
        )
        self.assert_permission_denied(content, "updateMyPassword")

    def test_deleting_missing_user_is_reported_on_the_payload(self):
        self.force_login(self.super_admin)
        target = UserFactory.create()
        target_id = self.gID(target.pk)
        target.delete()
        content = self.query_check(
            self.Mutation.DELETE_USER,
            variables={"id": target_id},
        )
        resp = content["data"]["deleteUser"]
        assert resp["ok"] is False, resp
        assert resp["errors"][0]["messages"] == "This User no longer exists. It may already have been deleted."

    # ------------------------------------------------------------------
    # Regional Admin user management (own region, regional roles only)
    # ------------------------------------------------------------------

    def _create_as_staff(self, email: str, **data: typing.Any) -> dict[str, typing.Any]:
        self.force_login(self.staff)
        return self.query_check(
            self.Mutation.CREATE_USER,
            variables={"data": {"email": email, "fullName": "Regional", "password": "securepassword123", **data}},
        )

    def test_regional_admin_creates_user_in_own_region_by_default(self):
        for role in User.Role.regional_roles():
            with self.subTest(role=role):
                email = f"own-{role.value}@ercs.org"
                content = self._create_as_staff(email, role=role.name)
                assert content["data"]["createUser"]["ok"] is True, content
                assert User.objects.get(email=email).region_id == self.region.pk

    def test_regional_admin_cannot_create_user_in_other_region(self):
        content = self._create_as_staff(
            "other@ercs.org",
            role=User.Role.REGIONAL_USER.name,
            region=self.gID(self.other_region.pk),
        )
        self.assert_refused(content, "createUser", OTHER_REGION_USER_MESSAGE)
        assert not User.objects.filter(email="other@ercs.org").exists()

    def test_regional_admin_cannot_assign_national_role(self):
        for role in User.Role.national_roles():
            with self.subTest(role=role):
                email = f"national-{role.value}@ercs.org"
                content = self._create_as_staff(email, role=role.name)
                self.assert_refused(content, "createUser", OTHER_REGION_USER_MESSAGE)
                assert not User.objects.filter(email=email).exists()

    def test_regional_admin_can_update_user_in_own_region(self):
        target = UserFactory.create(role=User.Role.REGIONAL_USER, region=self.region)
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.UPDATE_USER,
            variables={"id": self.gID(target.pk), "data": {"fullName": "Renamed"}},
        )
        assert content["data"]["updateUser"]["ok"] is True, content
        target.refresh_from_db()
        assert target.full_name == "Renamed"

    def test_regional_admin_cannot_move_user_to_other_region_or_national_role(self):
        target = UserFactory.create(role=User.Role.REGIONAL_USER, region=self.region)
        self.force_login(self.staff)
        for data in (
            {"region": self.gID(self.other_region.pk)},
            {"role": User.Role.HQ_USER.name, "region": None},
        ):
            with self.subTest(data=data):
                content = self.query_check(self.Mutation.UPDATE_USER, variables={"id": self.gID(target.pk), "data": data})
                self.assert_refused(content, "updateUser", OTHER_REGION_USER_MESSAGE)
        target.refresh_from_db()
        assert (target.role, target.region_id) == (User.Role.REGIONAL_USER, self.region.pk)

    def test_regional_admin_cannot_manage_user_in_other_region(self):
        target = UserFactory.create(role=User.Role.REGIONAL_USER, region=self.other_region, password="oldpassword")
        self.force_login(self.staff)
        cases = (
            (self.Mutation.UPDATE_USER, "updateUser", {"data": {"fullName": "Hacked"}}),
            (self.Mutation.RESET_USER_PASSWORD, "resetUserPassword", {"newPassword": "newpassword123"}),
            (self.Mutation.DELETE_USER, "deleteUser", {}),
        )
        for query, operation, variables in cases:
            with self.subTest(operation=operation):
                content = self.query_check(query, variables={"id": self.gID(target.pk), **variables})
                self.assert_refused(content, operation, OTHER_REGION_USER_MESSAGE)
        target.refresh_from_db()
        assert target.full_name != "Hacked"
        assert target.is_active is True
        assert target.check_password("oldpassword")

    def test_regional_admin_can_delete_and_reset_password_in_own_region(self):
        target = UserFactory.create(role=User.Role.REGIONAL_USER, region=self.region, password="oldpassword")
        self.force_login(self.staff)
        content = self.query_check(
            self.Mutation.RESET_USER_PASSWORD,
            variables={"id": self.gID(target.pk), "newPassword": "brandnewpassword"},
        )
        assert content["data"]["resetUserPassword"]["ok"] is True, content
        content = self.query_check(self.Mutation.DELETE_USER, variables={"id": self.gID(target.pk)})
        assert content["data"]["deleteUser"]["ok"] is True, content
        target.refresh_from_db()
        assert target.check_password("brandnewpassword")
        assert target.is_active is False

    def test_regional_admin_cannot_delete_self(self):
        self.force_login(self.staff)
        content = self.query_check(self.Mutation.DELETE_USER, variables={"id": self.gID(self.staff.pk)})
        self.assert_refused(content, "deleteUser", "You cannot deactivate your own account.")
        self.staff.refresh_from_db()
        assert self.staff.is_active is True

    def test_regional_admin_without_region_is_refused(self):
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN))
        content = self.query_check(
            self.Mutation.CREATE_USER,
            variables={
                "data": {
                    "email": "noregion@ercs.org",
                    "fullName": "No Region",
                    "password": "securepassword123",
                    "role": User.Role.REGIONAL_USER.name,
                },
            },
        )
        self.assert_refused(content, "createUser", "no region assigned")
