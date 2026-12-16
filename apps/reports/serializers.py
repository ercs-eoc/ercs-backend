import datetime
import typing
import zoneinfo

from django.core.files import File
from django.core.validators import FileExtensionValidator
from django.utils import timezone
from rest_framework import serializers

from utils.region_scope import RegionScopedSerializerMixin
from utils.validators import validate_image_size, validate_report_file_size, validate_unique_name_iexact

from .models import Link, Report, ReportContentType, ReportVisibility, ThematicArea

ALLOWED_FILE_EXTENSIONS: list[str] = ["pdf", "doc", "docx", "xlsx", "xlsm", "png", "jpg", "csv"]

validate_file_extension = FileExtensionValidator(
    allowed_extensions=ALLOWED_FILE_EXTENSIONS,
    message="Unsupported file type. Allowed file types are: %(allowed_extensions)s.",
)

# Published dates are entered by ERCS staff, so "today" is the Ethiopian calendar day
ETHIOPIA_TZ = zoneinfo.ZoneInfo("Africa/Addis_Ababa")


class LinkSerializer(serializers.ModelSerializer):
    class Meta:
        model = Link
        fields = ["title", "description", "url", "link_type"]


class ThematicAreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ThematicArea
        fields = ["name"]

    def validate_name(self, value: str) -> str:
        return validate_unique_name_iexact(self, value, "category")


class ReportSerializer(RegionScopedSerializerMixin, serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = [
            "title",
            "description",
            "cover_image",
            "content_type",
            "file",
            "iframe_url",
            "visibility",
            "report_type",
            "thematic_area",
            "region",
            "disaster_type",
            "owner",
            "uploaded_by",
            "published_at",
        ]
        extra_kwargs = {
            "uploaded_by": {"required": False},
        }

    def validate_cover_image(self, value: File) -> File:
        return validate_image_size(value)

    def validate_file(self, value: File) -> File:
        validate_report_file_size(value)
        validate_file_extension(value)
        return value

    def validate_visibility(self, value: int) -> int:
        if self.instance and self.instance.visibility == ReportVisibility.PRIVATE and value == ReportVisibility.PUBLIC:
            raise serializers.ValidationError("Cannot change visibility from PRIVATE to PUBLIC.")
        return value

    def validate_owner(self, value: str | None) -> str | None:
        if self.instance and self.instance.owner and value != self.instance.owner:
            raise serializers.ValidationError("Owner can't be changed after creation.")
        return value

    def validate_published_at(self, value: datetime.datetime | None) -> datetime.datetime | None:
        # Leave existing (legacy) future-dated rows editable as long as the date isn't touched
        if value is None or (self.instance and self.instance.published_at == value):
            return value
        if timezone.localdate(value, ETHIOPIA_TZ) > timezone.localdate(timezone=ETHIOPIA_TZ):
            raise serializers.ValidationError("Published date cannot be in the future.")
        return value

    @typing.override
    def validate(self, attrs: dict) -> dict:
        content_type = attrs.get("content_type", getattr(self.instance, "content_type", None))
        file = attrs.get("file", getattr(self.instance, "file", None))
        iframe_url = attrs.get("iframe_url", getattr(self.instance, "iframe_url", None))
        report_type = attrs.get("report_type", getattr(self.instance, "report_type", Report.ReportType.REPORT))
        thematic_area = attrs.get("thematic_area", getattr(self.instance, "thematic_area", None))

        if report_type == Report.ReportType.REPORT and not thematic_area:
            raise serializers.ValidationError(
                {"thematic_area": "A thematic area is required when report type is REPORT."},
            )

        if content_type == ReportContentType.FILE and not file:
            raise serializers.ValidationError({"file": "A file is required when content_type is FILE."})
        if content_type == ReportContentType.IFRAME and not iframe_url:
            raise serializers.ValidationError({"iframe_url": "An iframe URL is required when content_type is IFRAME."})
        return attrs

    @typing.override
    def create(self, validated_data: dict) -> Report:
        request = self.context.get("request")
        if request and hasattr(request, "user") and request.user.is_authenticated:
            validated_data.setdefault("uploaded_by", request.user)
            if not (validated_data.get("owner") or "").strip():
                validated_data["owner"] = request.user.full_name or request.user.email
        return super().create(validated_data)
