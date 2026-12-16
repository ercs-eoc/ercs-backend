# apps/dashboards/tests/test_queries.py
import typing

from apps.dashboards.factories import CapacityAndResourceFactory, ExternalDashboardFactory
from apps.dashboards.models import ExternalDashboard
from apps.geo.factories import RegionFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestExternalDashboardQueries(TestCase):
    class Query:
        DASHBOARDS = """
            query ExternalDashboards($pagination: OffsetPaginationInput, $filters: ExternalDashboardFilter) {
                externalDashboards(pagination: $pagination, filters: $filters, ordering: {page: ASC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        title
                        url
                        page
                        isActive
                        showOnHome
                        order
                        createdAt
                        capacityAndResourceId
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create()
        cls.project_mapping_db = ExternalDashboardFactory.create(page=ExternalDashboard.Page.PROJECT_MAPPING, order=0)
        cls.ops_db = ExternalDashboardFactory.create(page=ExternalDashboard.Page.EMERGENCY_ALERTS, order=0)
        cls.inactive = ExternalDashboardFactory.create(is_active=False, page=ExternalDashboard.Page.EMERGENCY_ALERTS)

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(self.user)

    def test_all_dashboards(self):
        content = self.query_check(
            self.Query.DASHBOARDS,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["externalDashboards"]["totalCount"] == 3

    def test_filter_active(self):
        content = self.query_check(
            self.Query.DASHBOARDS,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"isActive": True},
            },
        )
        assert content["data"]["externalDashboards"]["totalCount"] == 2

    def test_filter_by_page(self):
        content = self.query_check(
            self.Query.DASHBOARDS,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"page": ExternalDashboard.Page.PROJECT_MAPPING.name},
            },
        )
        results = content["data"]["externalDashboards"]["results"]
        assert len(results) == 1
        assert results[0]["page"] == ExternalDashboard.Page.PROJECT_MAPPING.name


class TestCapacityAndResourceQueries(TestCase):
    class Query:
        CAPACITY_AND_RESOURCES = """
            query CapacityAndResources($pagination: OffsetPaginationInput, $filters: CapacityAndResourceFilter) {
                capacityAndResources(pagination: $pagination, filters: $filters, ordering: {order: ASC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        title
                        description
                        isActive
                        order
                        createdAt
                        dashboards {
                                id
                                title
                                url
                                page
                            }
                        }
                    }
                }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create()

        cls.capacity_1 = CapacityAndResourceFactory.create(order=0, is_active=True)
        cls.capacity_2 = CapacityAndResourceFactory.create(order=1, is_active=True)
        cls.capacity_inactive = CapacityAndResourceFactory.create(order=2, is_active=False)

        cls.dashboard_1 = ExternalDashboardFactory.create(
            page=ExternalDashboard.Page.CAPACITY_RESOURCES,
            capacity_and_resource=cls.capacity_1,
            order=0,
        )
        cls.dashboard_2 = ExternalDashboardFactory.create(
            page=ExternalDashboard.Page.CAPACITY_RESOURCES,
            capacity_and_resource=cls.capacity_2,
            order=1,
        )
        # dashboard_1 also appears under capacity_inactive
        ExternalDashboardFactory.create(
            page=ExternalDashboard.Page.CAPACITY_RESOURCES,
            capacity_and_resource=cls.capacity_inactive,
            order=2,
        )

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(self.user)

    def test_all_capacity_and_resources(self):
        content = self.query_check(
            self.Query.CAPACITY_AND_RESOURCES,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["capacityAndResources"]["totalCount"] == 3

    def test_filter_active(self):
        content = self.query_check(
            self.Query.CAPACITY_AND_RESOURCES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"isActive": True},
            },
        )
        assert content["data"]["capacityAndResources"]["totalCount"] == 2

    def test_dashboards_nested_in_capacity(self):
        content = self.query_check(
            self.Query.CAPACITY_AND_RESOURCES,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        results = content["data"]["capacityAndResources"]["results"]
        capacity_1_result = next(r for r in results if r["id"] == str(self.capacity_1.pk))
        assert len(capacity_1_result["dashboards"]) == 1
        assert capacity_1_result["dashboards"][0]["id"] == str(self.dashboard_1.pk)

    def test_search(self):
        content = self.query_check(
            self.Query.CAPACITY_AND_RESOURCES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"search": self.capacity_1.title},
            },
        )
        results = content["data"]["capacityAndResources"]["results"]
        assert len(results) == 1
        assert results[0]["title"] == self.capacity_1.title

    def test_pagination(self):
        content = self.query_check(
            self.Query.CAPACITY_AND_RESOURCES,
            variables={"pagination": {"limit": 2, "offset": 0}},
        )
        assert len(content["data"]["capacityAndResources"]["results"]) == 2
        assert content["data"]["capacityAndResources"]["totalCount"] == 3


class TestCapacityAndResourceRegionScope(TestCase):
    """Entries are visible to every admin; the dashboards inside them are region-scoped."""

    class Query:
        CAPACITY_AND_RESOURCES = """
            query CapacityAndResources {
                capacityAndResources(pagination: {limit: 50}, ordering: {order: ASC}) {
                    totalCount
                    results {
                        id
                        dashboardsCount
                        dashboards { id }
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.own_region, cls.other_region = RegionFactory.create_batch(2)
        cls.regional_admin = UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=cls.own_region)
        cls.super_admin = UserFactory.create(role=User.Role.SUPER_ADMIN)

        cls.national = CapacityAndResourceFactory.create(region=None, order=1)
        cls.own_entry = CapacityAndResourceFactory.create(region=cls.own_region, order=2)
        cls.other_entry = CapacityAndResourceFactory.create(region=cls.other_region, order=3)

        cls.own_dashboard = ExternalDashboardFactory.create(
            page=ExternalDashboard.Page.CAPACITY_RESOURCES,
            capacity_and_resource=cls.national,
            region=cls.own_region,
        )
        for region in (cls.other_region, None):
            ExternalDashboardFactory.create(
                page=ExternalDashboard.Page.CAPACITY_RESOURCES,
                capacity_and_resource=cls.national,
                region=region,
            )

    def _results(self) -> dict[str, dict]:
        content = self.query_check(self.Query.CAPACITY_AND_RESOURCES)
        return {item["id"]: item for item in content["data"]["capacityAndResources"]["results"]}

    def test_regional_admin_sees_all_entries(self):
        self.force_login(self.regional_admin)
        results = self._results()
        assert set(results) == {str(self.national.pk), str(self.own_entry.pk), str(self.other_entry.pk)}

    def test_regional_admin_dashboards_scoped_to_own_region(self):
        self.force_login(self.regional_admin)
        national = self._results()[str(self.national.pk)]
        assert national["dashboardsCount"] == 1
        assert [item["id"] for item in national["dashboards"]] == [str(self.own_dashboard.pk)]

    def test_super_admin_sees_all_dashboards(self):
        self.force_login(self.super_admin)
        national = self._results()[str(self.national.pk)]
        assert national["dashboardsCount"] == 3
        assert len(national["dashboards"]) == 3
