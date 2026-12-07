import typing

from django.core.files import File
from rest_framework import serializers

from apps.reports.models import Report, ReportVisibility
from utils.region_scope import RegionScopedSerializerMixin, region_write_error
from utils.validators import validate_image_size

from .models import NewsPost, NewsPostReport


class NewsPostSerializer(RegionScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = NewsPost
        fields = [
            "title",
            "description",
            "cover_image",
            "content",
            "author",
            "region",
            "is_published",
        ]
        extra_kwargs = {
            "author": {"required": False},
        }

    def validate_cover_image(self, value: File) -> File:
        return validate_image_size(value)

    @typing.override
    def create(self, validated_data: dict) -> NewsPost:
        request = self.context.get("request")
        if request and hasattr(request, "user") and request.user.is_authenticated:
            validated_data.setdefault("author", request.user)
        return super().create(validated_data)


class NewsPostReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsPostReport
        fields = ["newspost", "report", "order"]

    def validate_newspost(self, newspost: NewsPost) -> NewsPost:
        request = self.context.get("request")
        if error := region_write_error(getattr(request, "user", None), newspost):
            raise serializers.ValidationError(error)
        return newspost

    def validate_report(self, report: Report) -> Report:
        if report.visibility != ReportVisibility.PUBLIC:
            raise serializers.ValidationError(
                "Only PUBLIC reports can be linked to a news post.",
            )
        return report
