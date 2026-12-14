import typing

from apps.gallery.factories import GalleryAlbumFactory, GalleryImageFactory
from apps.users.factories import UserFactory
from apps.users.models import User, UserRole
from main.tests import TestCase


class TestGalleryQueries(TestCase):
    class Query:
        ALBUMS = """
            query GalleryAlbums($pagination: OffsetPaginationInput) {
                galleryAlbums(pagination: $pagination, ordering: {createdAt: DESC}) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        title
                        description
                        createdBy { id email fullName }
                        createdAt
                    }
                }
            }
        """

        ALBUM = """
            query GalleryAlbum($id: ID!) {
                galleryAlbum(id: $id) { id title imagesCount coverImage { id } }
            }
        """

        IMAGES = """
            query GalleryImages($pagination: OffsetPaginationInput) {
                galleryImages(pagination: $pagination) {
                    totalCount
                    results { id albumId caption }
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create(role=User.Role.REGIONAL_ADMIN)
        cls.album1 = GalleryAlbumFactory.create(title="Field Trip", created_by=cls.user)
        cls.album2 = GalleryAlbumFactory.create(title="Training Day", created_by=cls.user)

    def test_albums_require_auth(self):
        self.logout()
        content = self.query_check(
            self.Query.ALBUMS,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert "errors" in content

    def test_albums_authenticated(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.ALBUMS,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["galleryAlbums"]["totalCount"] == 2

    def test_albums_allowed_for_every_role(self):
        # Gallery has no region or public/private split: every signed-in role sees every album.
        for role in UserRole.portal_roles():
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                content = self.query_check(
                    self.Query.ALBUMS,
                    variables={"pagination": {"limit": 10, "offset": 0}},
                )
                assert content["data"]["galleryAlbums"]["totalCount"] == 2

    def test_album_and_images_allowed_for_every_role(self):
        GalleryImageFactory.create(album=self.album1)
        for role in UserRole.portal_roles():
            with self.subTest(role=role):
                self.force_login(UserFactory.create(role=role))
                album = self.query_check(self.Query.ALBUM, variables={"id": str(self.album1.pk)})
                assert album["data"]["galleryAlbum"]["id"] == str(self.album1.pk)
                assert album["data"]["galleryAlbum"]["imagesCount"] == 1
                images = self.query_check(self.Query.IMAGES, variables={"pagination": {"limit": 10, "offset": 0}})
                assert images["data"]["galleryImages"]["totalCount"] == 1

    def test_album_and_images_require_auth(self):
        self.logout()
        content = self.query_check(self.Query.ALBUM, assert_errors=True, variables={"id": str(self.album1.pk)})
        assert content["data"] is None
        content = self.query_check(
            self.Query.IMAGES,
            assert_errors=True,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"] is None
