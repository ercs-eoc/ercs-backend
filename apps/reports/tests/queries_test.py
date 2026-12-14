import typing

from apps.geo.factories import RegionFactory
from apps.reports.factories import DocumentExtractionFactory, FileReportFactory, ReportFactory
from apps.reports.models import DocumentExtraction, Report
from apps.users.factories import UserFactory
from apps.users.models import User
from main.tests import TestCase


class TestReportQueries(TestCase):
    class Query:
        REPORTS = """
            query Reports($pagination: OffsetPaginationInput, $filters: ReportFilter) {
                reports(pagination: $pagination, filters: $filters) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        title
                        contentType
                        visibility
                        iframeUrl
                        thematicAreaId
                        disasterType
                        owner
                        uploadedById
                        publishedAt
                        createdAt
                    }
                }
            }
        """

        REPORT = """
            query Report($id: ID!) {
                report(id: $id) {
                    id
                    title
                    visibility
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create()
        cls.public_report = ReportFactory.create(
            title="Public Report",
            visibility=Report.Visibility.PUBLIC,
            uploaded_by=cls.user,
        )
        cls.private_report = ReportFactory.create(
            title="Private Report",
            visibility=Report.Visibility.PRIVATE,
            uploaded_by=cls.user,
        )

    def _titles(self) -> set[str]:
        content = self.query_check(self.Query.REPORTS, variables={"pagination": {"limit": 50, "offset": 0}})
        return {r["title"] for r in content["data"]["reports"]["results"]}

    def test_anonymous_and_pmer_user_see_only_public_reports(self):
        with self.subTest(role="anonymous"):
            self.logout()
            assert self._titles() == {"Public Report"}
        with self.subTest(role=User.Role.PMER_USER):
            self.force_login(UserFactory.create(role=User.Role.PMER_USER))
            assert self._titles() == {"Public Report"}

    def test_pmer_user_sees_public_reports_from_all_regions_but_no_private(self):
        afar, tigray = RegionFactory.create_batch(2)
        for region, name in ((afar, "Afar"), (tigray, "Tigray")):
            for visibility in Report.Visibility:
                ReportFactory.create(
                    title=f"{name} {visibility.label}",
                    region=region,
                    visibility=visibility,
                    uploaded_by=self.user,
                )
        self.force_login(UserFactory.create(role=User.Role.PMER_USER))
        # National scope: public reports of every region (and national ones); private never.
        assert self._titles() == {"Public Report", "Afar Public", "Tigray Public"}

    def test_pmer_user_cannot_fetch_private_report(self):
        self.force_login(UserFactory.create(role=User.Role.PMER_USER))
        content = self.query_check(
            self.Query.REPORT,
            variables={"id": self.gID(self.private_report.pk)},
            assert_errors=True,
        )
        assert content["data"] is None

    def test_regional_user_sees_only_own_region_reports(self):
        afar, tigray = RegionFactory.create_batch(2)
        for region, name in ((afar, "Afar"), (tigray, "Tigray")):
            for visibility in Report.Visibility:
                ReportFactory.create(
                    title=f"{name} {visibility.label}",
                    region=region,
                    visibility=visibility,
                    uploaded_by=self.user,
                )
        self.force_login(UserFactory.create(role=User.Role.REGIONAL_USER, region=afar))
        # Own region only (public + private); national and other-region reports are hidden.
        assert self._titles() == {"Afar Public", "Afar Private"}

    def test_authenticated_sees_all_reports(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORTS,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["reports"]["totalCount"] == 2

    def test_anonymous_cannot_fetch_private_report(self):
        content = self.query_check(
            self.Query.REPORT,
            variables={"id": self.gID(self.private_report.pk)},
            assert_errors=True,
        )
        assert "errors" in content

    def test_authenticated_can_fetch_private_report(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT,
            variables={"id": self.gID(self.private_report.pk)},
        )
        assert content["data"]["report"]["title"] == "Private Report"

    def test_filter_by_visibility(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORTS,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"visibility": Report.Visibility.PUBLIC.name},
            },
        )
        results = content["data"]["reports"]["results"]
        assert len(results) == 1
        assert results[0]["title"] == "Public Report"


class TestReportHasSummary(TestCase):
    QUERY = """
        query Reports($pagination: OffsetPaginationInput) {
            reports(pagination: $pagination) {
                results { id hasSummary }
            }
        }
    """

    def test_has_summary(self):
        success = FileReportFactory.create()
        DocumentExtractionFactory.create(report=success, status=DocumentExtraction.Status.SUCCESS)
        pending = FileReportFactory.create()
        DocumentExtractionFactory.create(report=pending, status=DocumentExtraction.Status.PENDING)
        failed = FileReportFactory.create()
        DocumentExtractionFactory.create(report=failed, status=DocumentExtraction.Status.FAILURE)
        # A successful chunk of another type is not a document summary
        other_chunk = FileReportFactory.create()
        DocumentExtractionFactory.create(
            report=other_chunk,
            chunk_type=DocumentExtraction.ExtractionType.EXTRACTED_CONTENT,
            status=DocumentExtraction.Status.SUCCESS,
        )
        no_summary = FileReportFactory.create()
        content = self.query_check(self.QUERY, variables={"pagination": {"limit": 50, "offset": 0}})
        has_summary = {r["id"]: r["hasSummary"] for r in content["data"]["reports"]["results"]}
        assert has_summary == {
            self.gID(success.pk): True,
            self.gID(pending.pk): False,
            self.gID(failed.pk): False,
            self.gID(other_chunk.pk): False,
            self.gID(no_summary.pk): False,
        }


class TestReportSummaryQuery(TestCase):
    class Query:
        REPORT_SUMMARIES = """
            query ReportSummaries($pagination: OffsetPaginationInput, $filters: ReportSummaryFilter) {
                reportSummaries(pagination: $pagination, filters: $filters) {
                    totalCount
                    pageInfo { offset limit }
                    results {
                        id
                        text
                        pageNumber
                        chunkType
                        status
                    }
                }
            }
        """

        REPORT_SUMMARY = """
            query ReportSummary($id: ID!) {
                reportSummary(id: $id) {
                    id
                    text
                    pageNumber
                    chunkType
                    status
                }
            }
        """

    @typing.override
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = UserFactory.create()
        cls.extraction_summary = DocumentExtractionFactory.create(
            chunk_type=DocumentExtraction.ExtractionType.DOCUMENT_SUMMARY,
            status=DocumentExtraction.Status.SUCCESS,
        )
        cls.extraction_content = DocumentExtractionFactory.create(
            chunk_type=DocumentExtraction.ExtractionType.EXTRACTED_CONTENT,
            status=DocumentExtraction.Status.PENDING,
        )

    def test_summaries_follow_report_visibility(self):
        DocumentExtractionFactory.create(report__visibility=Report.Visibility.PRIVATE)
        cases = {"anonymous": None, User.Role.PMER_USER: UserFactory.create(role=User.Role.PMER_USER)}
        for label, user in cases.items():
            with self.subTest(role=label):
                if user is None:
                    self.logout()
                else:
                    self.force_login(user)
                content = self.query_check(
                    self.Query.REPORT_SUMMARIES,
                    variables={"pagination": {"limit": 10, "offset": 0}},
                )
                assert content["data"]["reportSummaries"]["totalCount"] == 2
        self.force_login(self.user)
        content = self.query_check(self.Query.REPORT_SUMMARIES, variables={"pagination": {"limit": 10, "offset": 0}})
        assert content["data"]["reportSummaries"]["totalCount"] == 3

    def test_authenticated_returns_all(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARIES,
            variables={"pagination": {"limit": 10, "offset": 0}},
        )
        assert content["data"]["reportSummaries"]["totalCount"] == 2

    def test_filter_by_chunk_type(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARIES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"chunkType": DocumentExtraction.ExtractionType.DOCUMENT_SUMMARY.name},
            },
        )
        results = content["data"]["reportSummaries"]["results"]
        assert len(results) == 1
        assert results[0]["chunkType"] == DocumentExtraction.ExtractionType.DOCUMENT_SUMMARY.name

    def test_filter_by_status(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARIES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"status": DocumentExtraction.Status.SUCCESS.name},
            },
        )
        results = content["data"]["reportSummaries"]["results"]
        assert len(results) == 1
        assert results[0]["status"] == DocumentExtraction.Status.SUCCESS.name

    def test_filter_by_id(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARIES,
            variables={
                "pagination": {"limit": 10, "offset": 0},
                "filters": {"id": self.gID(self.extraction_summary.pk)},
            },
        )
        results = content["data"]["reportSummaries"]["results"]
        assert len(results) == 1
        assert results[0]["id"] == self.gID(self.extraction_summary.pk)

    def test_pagination(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARIES,
            variables={"pagination": {"limit": 1, "offset": 0}},
        )
        data = content["data"]["reportSummaries"]
        assert data["totalCount"] == 2
        assert len(data["results"]) == 1
        assert data["pageInfo"]["limit"] == 1

    def test_single_report_summary(self):
        self.force_login(self.user)
        content = self.query_check(
            self.Query.REPORT_SUMMARY,
            variables={"id": self.gID(self.extraction_summary.pk)},
        )
        result = content["data"]["reportSummary"]
        assert result["id"] == self.gID(self.extraction_summary.pk)
        assert result["chunkType"] == DocumentExtraction.ExtractionType.DOCUMENT_SUMMARY.name
        assert result["status"] == DocumentExtraction.Status.SUCCESS.name
