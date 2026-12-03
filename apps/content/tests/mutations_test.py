import typing

from apps.content.factories import NewsPostFactory, NewsPostReportFactory
from apps.content.models import NewsPost, NewsPostReport
from apps.geo.factories import RegionFactory
from apps.reports.factories import ReportFactory
from apps.reports.models import Report
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestNewsPostMutations(TestCase):
    class Mutation:
        CREATE_NEWS_POST = """
            mutation CreateNewsPost($data: NewsPostCreateInput!) {
                createNewsPost(data: $data) {
                    ... on NewsPostTypeMutationResponseType{
                    ok
                    errors
                    result {
                        id
                        title
                        isPublished
                        publishedAt
                    }
                }
            }
        }
        """

        DELETE_NEWS_POST = """
            mutation DeleteNewsPost($id: ID!) {
                deleteNewsPost(id: $id) {
                    ok
                    errors
                }
            }
        """

        DELETE_NEWS_POST_REPORT = """
            mutation DeleteNewsPostReport($newspost: ID!, $report: ID!) {
                deleteNewsPostReport(newspost: $newspost, report: $report) {
                    ok
                    errors
                }
            }
        """

        CREATE_NEWS_POST_REPORT = """
            mutation CreateNewsPostReport($data: NewsPostReportInput!) {
                createNewsPostReport(data: $data) {
                    ... on NewsPostReportTypeMutationResponseType{
                        errors
                        ok
                    result {
                        id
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
        cls.staff_user = UserFactory.create(role=User.Role.SUPER_ADMIN)
        cls.viewer = UserFactory.create(role=User.Role.HQ_USER)
        cls.public_report = ReportFactory.create(visibility=Report.Visibility.PUBLIC)
        cls.private_report = ReportFactory.create(visibility=Report.Visibility.PRIVATE)

    def test_create_news_post(self):
        self.force_login(self.staff_user)
        content = self.query_check(
            self.Mutation.CREATE_NEWS_POST,
            variables={"data": {"title": "Breaking News", "content": "**Important** update."}},
        )
        resp = content["data"]["createNewsPost"]
        assert resp["ok"] is True
        assert resp["result"]["title"] == "Breaking News"
        assert resp["result"]["isPublished"] is False
        assert resp["result"]["publishedAt"] is None

    def test_create_and_publish_news_post(self):
        self.force_login(self.staff_user)
        content = self.query_check(
            self.Mutation.CREATE_NEWS_POST,
            variables={"data": {"title": "Live Now", "content": "Content.", "isPublished": True}},
        )
        resp = content["data"]["createNewsPost"]
        assert resp["ok"] is True
        post = NewsPost.objects.get(pk=resp["result"]["id"])
        assert post.published_at is not None

    def test_viewer_cannot_create_post(self):
        self.force_login(self.viewer)
        content = self.query_check(
            self.Mutation.CREATE_NEWS_POST,
            variables={"data": {"title": "Blocked", "content": "content"}},
        )
        self.assert_permission_denied(content, "createNewsPost")

    def test_cannot_link_private_report(self):
        self.force_login(self.staff_user)
        newspost = NewsPostFactory.create(author=self.staff_user)
        content = self.query_check(
            self.Mutation.CREATE_NEWS_POST_REPORT,
            variables={"data": {"newspost": str(newspost.pk), "report": str(self.private_report.pk), "order": 0}},
        )
        resp = content["data"]["createNewsPostReport"]
        assert resp["ok"] is False
        assert resp["errors"] is not None

    def test_staff_can_delete_news_post(self):
        self.force_login(self.staff_user)
        newspost = NewsPostFactory.create(author=self.staff_user)
        NewsPostReportFactory.create(newspost=newspost, report=self.public_report)
        content = self.query_check(
            self.Mutation.DELETE_NEWS_POST,
            variables={"id": str(newspost.pk)},
        )
        resp = content["data"]["deleteNewsPost"]
        assert resp["ok"] is True, resp
        assert not NewsPost.objects.filter(pk=newspost.pk).exists()
        assert not NewsPostReport.objects.filter(newspost_id=newspost.pk).exists()

    def test_viewer_cannot_delete_news_post(self):
        self.force_login(self.viewer)
        newspost = NewsPostFactory.create(author=self.staff_user)
        content = self.query_check(
            self.Mutation.DELETE_NEWS_POST,
            variables={"id": str(newspost.pk)},
        )
        self.assert_permission_denied(content, "deleteNewsPost")
        assert NewsPost.objects.filter(pk=newspost.pk).exists()

    def test_unlink_report_from_news_post(self):
        self.force_login(self.staff_user)
        newspost = NewsPostFactory.create(author=self.staff_user)
        NewsPostReportFactory.create(newspost=newspost, report=self.public_report)
        content = self.query_check(
            self.Mutation.DELETE_NEWS_POST_REPORT,
            variables={"newspost": str(newspost.pk), "report": str(self.public_report.pk)},
        )
        resp = content["data"]["deleteNewsPostReport"]
        assert resp["ok"] is True, resp
        assert not NewsPostReport.objects.filter(newspost_id=newspost.pk).exists()

    def test_unlinking_missing_report_is_reported_on_the_payload(self):
        self.force_login(self.staff_user)
        newspost = NewsPostFactory.create(author=self.staff_user)
        content = self.query_check(
            self.Mutation.DELETE_NEWS_POST_REPORT,
            variables={"newspost": str(newspost.pk), "report": str(self.public_report.pk)},
        )
        resp = content["data"]["deleteNewsPostReport"]
        assert resp["ok"] is False, resp
        assert resp["errors"][0]["messages"] == ("This News Post Report no longer exists. It may already have been deleted.")


class TestNewsPostRegionScope(TestCase):
    """Regional Admin may only write news posts in their own region."""

    CREATE = TestNewsPostMutations.Mutation.CREATE_NEWS_POST
    DELETE = TestNewsPostMutations.Mutation.DELETE_NEWS_POST
    LINK = TestNewsPostMutations.Mutation.CREATE_NEWS_POST_REPORT
    UNLINK = TestNewsPostMutations.Mutation.DELETE_NEWS_POST_REPORT
    UPDATE = """
        mutation UpdateNewsPost($id: ID!, $data: NewsPostUpdateInput!) {
            updateNewsPost(id: $id, data: $data) {
                ... on NewsPostTypeMutationResponseType { ok errors result { id title } }
            }
        }
    """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.own_region, cls.other_region = RegionFactory.create_batch(2)
        cls.regional_admin = UserFactory.create(role=User.Role.REGIONAL_ADMIN, region=cls.own_region)
        cls.public_report = ReportFactory.create(visibility=Report.Visibility.PUBLIC)

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(self.regional_admin)

    def test_create_defaults_to_own_region(self):
        content = self.query_check(self.CREATE, variables={"data": {"title": "Mine", "content": "c"}})
        resp = content["data"]["createNewsPost"]
        assert resp["ok"] is True, resp
        assert NewsPost.objects.get(pk=resp["result"]["id"]).region.id == self.own_region.pk

    def test_create_in_own_region(self):
        content = self.query_check(
            self.CREATE,
            variables={"data": {"title": "Mine", "content": "c", "region": str(self.own_region.pk)}},
        )
        assert content["data"]["createNewsPost"]["ok"] is True

    def test_cannot_create_in_other_region(self):
        content = self.query_check(
            self.CREATE,
            variables={"data": {"title": "Theirs", "content": "c", "region": str(self.other_region.pk)}},
        )
        assert content["data"]["createNewsPost"]["ok"] is False
        assert not NewsPost.objects.filter(title="Theirs").exists()

    def test_update_own_region_post(self):
        post = NewsPostFactory.create(region=self.own_region)
        content = self.query_check(self.UPDATE, variables={"id": str(post.pk), "data": {"title": "Edited"}})
        assert content["data"]["updateNewsPost"]["ok"] is True

    def test_cannot_update_other_region_or_national_post(self):
        for region in (self.other_region, None):
            with self.subTest(region=region):
                post = NewsPostFactory.create(title="Untouched", region=region)
                content = self.query_check(self.UPDATE, variables={"id": str(post.pk), "data": {"title": "Hacked"}})
                assert content["data"]["updateNewsPost"]["ok"] is False
                post.refresh_from_db()
                assert post.title == "Untouched"

    def test_cannot_move_own_post_to_other_region(self):
        post = NewsPostFactory.create(region=self.own_region)
        content = self.query_check(
            self.UPDATE,
            variables={"id": str(post.pk), "data": {"region": str(self.other_region.pk)}},
        )
        assert content["data"]["updateNewsPost"]["ok"] is False
        post.refresh_from_db()
        assert post.region.id == self.own_region.pk

    def test_delete_own_region_post(self):
        post = NewsPostFactory.create(region=self.own_region)
        content = self.query_check(self.DELETE, variables={"id": str(post.pk)})
        assert content["data"]["deleteNewsPost"]["ok"] is True
        assert not NewsPost.objects.filter(pk=post.pk).exists()

    def test_cannot_delete_other_region_or_national_post(self):
        for region in (self.other_region, None):
            with self.subTest(region=region):
                post = NewsPostFactory.create(region=region)
                content = self.query_check(self.DELETE, variables={"id": str(post.pk)})
                resp = content["data"]["deleteNewsPost"]
                assert resp["ok"] is False
                assert "own region" in resp["errors"][0]["messages"]
                assert NewsPost.objects.filter(pk=post.pk).exists()

    def test_cannot_link_or_unlink_reports_on_other_region_post(self):
        post = NewsPostFactory.create(region=self.other_region)
        content = self.query_check(
            self.LINK,
            variables={"data": {"newspost": str(post.pk), "report": str(self.public_report.pk), "order": 0}},
        )
        assert content["data"]["createNewsPostReport"]["ok"] is False

        NewsPostReportFactory.create(newspost=post, report=self.public_report)
        content = self.query_check(
            self.UNLINK,
            variables={"newspost": str(post.pk), "report": str(self.public_report.pk)},
        )
        assert content["data"]["deleteNewsPostReport"]["ok"] is False
        assert NewsPostReport.objects.filter(newspost=post).exists()

    def test_regional_admin_without_region_cannot_write(self):
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_ADMIN))
        content = self.query_check(self.CREATE, variables={"data": {"title": "Nope", "content": "c"}})
        resp = content["data"]["createNewsPost"]
        assert resp["ok"] is False
        assert "no region assigned" in str(resp["errors"])

    def test_super_admin_can_write_any_region(self):
        self.force_login(UserFactory.create(role=User.Role.SUPER_ADMIN))
        post = NewsPostFactory.create(region=self.other_region)
        content = self.query_check(self.UPDATE, variables={"id": str(post.pk), "data": {"title": "Edited"}})
        assert content["data"]["updateNewsPost"]["ok"] is True
        content = self.query_check(self.DELETE, variables={"id": str(post.pk)})
        assert content["data"]["deleteNewsPost"]["ok"] is True
