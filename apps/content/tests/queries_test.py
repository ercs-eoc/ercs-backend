import typing

from apps.content.factories import NewsPostFactory
from apps.geo.factories import RegionFactory
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestNewsPostQueries(TestCase):
    class Query:
        NEWS_POSTS = """
            query NewsPosts($pagination: OffsetPaginationInput, $filters: NewsPostFilter) {
                newsPosts(pagination: $pagination, filters: $filters, ordering: {createdAt: DESC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        title
                        description
                        isPublished
                        publishedAt
                        authorId
                        createdAt
                    }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create()
        cls.draft = NewsPostFactory.create(title="Draft Post", is_published=False, author=cls.user)
        cls.published = NewsPostFactory.create(title="Published Post", is_published=True, author=cls.user)

    @typing.override
    def setUp(self):
        super().setUp()
        self.force_login(self.user)

    def test_news_posts_query(self):
        content = self.query_check(
            self.Query.NEWS_POSTS,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["newsPosts"]["totalCount"] == 2

    def test_filter_published(self):
        content = self.query_check(
            self.Query.NEWS_POSTS,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"isPublished": True},
            },
        )
        results = content["data"]["newsPosts"]["results"]
        assert len(results) == 1
        assert results[0]["title"] == "Published Post"
        assert results[0]["publishedAt"] is not None

    def test_anonymous_cannot_query_news_posts(self):
        self.logout()
        content = self.query_check(
            self.Query.NEWS_POSTS,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"] is None

    def test_pmer_user_cannot_query_news_posts(self):
        self.force_login(UserFactory.create(role=User.Role.PMER_USER))
        content = self.query_check(
            self.Query.NEWS_POSTS,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"] is None

    def test_regional_user_sees_own_region_and_national_posts(self):
        afar, tigray = RegionFactory.create_batch(2)
        NewsPostFactory.create(title="Afar Post", region=afar, author=self.user)
        NewsPostFactory.create(title="Tigray Post", region=tigray, author=self.user)
        for role in (User.Role.REGIONAL_USER, User.Role.REGIONAL_ADMIN):
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role, region=afar))
                content = self.query_check(self.Query.NEWS_POSTS, variables={"pagination": {"limit": 10, "offset": 0}})
                titles = {r["title"] for r in content["data"]["newsPosts"]["results"]}
                assert titles == {"Draft Post", "Published Post", "Afar Post"}

    def test_hq_user_sees_all_regions(self):
        NewsPostFactory.create(title="Afar Post", region=RegionFactory.create(), author=self.user)
        content = self.query_check(self.Query.NEWS_POSTS, variables={"pagination": {"limit": 10, "offset": 0}})
        assert content["data"]["newsPosts"]["totalCount"] == 3
