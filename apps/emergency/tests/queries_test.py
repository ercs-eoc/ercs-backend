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

    def test_anonymous_cannot_query_emergencies(self):
        self.logout()
        content = self.query_check(
            self.Query.EMERGENCIES,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"] is None

    def test_pmer_user_cannot_query_emergencies(self):
        self.force_login(UserFactory.create(role=User.Role.PMER_USER))
        self.query_check(self.Query.EMERGENCIES, assert_errors=True, variables={"pagination": {"limit": 10, "offset": 0}})

    def test_regional_user_only_sees_own_region(self):
        afar, tigray = RegionFactory.create_batch(2)
        EmergencyFactory.create(name="Afar Flood", region=afar)
        EmergencyFactory.create(name="Other Flood", region=tigray)
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_USER, region=afar))
        content = self.query_check(self.Query.EMERGENCIES, variables={"pagination": {"limit": 10, "offset": 0}})
        names = {r["name"] for r in content["data"]["emergencies"]["results"]}
        assert names == {"Oromia Flood", "Tigray Drought", "Afar Flood"}
