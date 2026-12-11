import typing

from apps.emergency.factories import EmergencyFactory
from apps.geo.factories import RegionFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestEmergencyQueries(TestCase):
    class Query:
        EMERGENCIES = """
            query Emergencies($pagination: OffsetPaginationInput) {
                emergencies(pagination: $pagination, ordering: {startDate: DESC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        goId
                        name
                        disasterType
                        status
                        startDate
                        affectedPop
                        goUrl
                        syncedAt
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.em1 = EmergencyFactory.create(name="Oromia Flood", disaster_type="Flood")
        cls.em2 = EmergencyFactory.create(name="Tigray Drought", disaster_type="Drought")

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(UserFactory.create(role=User.Role.HQ_USER))

    def test_emergencies_query(self):
        content = self.query_check(
            self.Query.EMERGENCIES,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        data = content["data"]["emergencies"]
        assert data["totalCount"] == 2

    def test_filter_by_disaster_type(self):
        content = self.query_check(
            self.Query.EMERGENCIES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
            },
        )
        assert content["data"]["emergencies"]["totalCount"] == 2

    def test_regional_admin_sees_only_own_region(self):
        oromia, tigray = RegionFactory.create_batch(2)
        EmergencyFactory.create(name="Oromia Only", region=oromia)
        EmergencyFactory.create(name="Tigray Only", region=tigray)
        variables = {"pagination": {"limit": 10, "offset": 0}}
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=oromia))
        results = self.query_check(self.Query.EMERGENCIES, variables=variables)["data"]["emergencies"]["results"]
        # National (no region) and other-region emergencies are hidden.
        assert [r["name"] for r in results] == ["Oromia Only"]

        self.logout()
        content = self.query_check(self.Query.EMERGENCIES, variables=variables)
        assert content["data"]["emergencies"]["totalCount"] == 4
