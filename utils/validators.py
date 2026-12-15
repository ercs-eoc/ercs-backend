from django.core.files import File
from rest_framework import serializers

MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB
MAX_REPORT_FILE_SIZE = 5 * 1024 * 1024  # 5 MB


def validate_image_size[F: File | None](value: F) -> F:
    if value is not None and value.size > MAX_IMAGE_SIZE:
        raise serializers.ValidationError("Image size must not exceed 2 MB.")
    return value


def validate_report_file_size[F: File | None](value: F) -> F:
    if value is not None and value.size > MAX_REPORT_FILE_SIZE:
        raise serializers.ValidationError("File size must not exceed 5 MB.")
    return value


def validate_unique_name_iexact(serializer: serializers.ModelSerializer, value: str, label: str) -> str:
    """Reject `value` if another row of the serializer's model has the same name ignoring case."""
    queryset = serializer.Meta.model.objects.filter(name__iexact=value)  # type: ignore[reportAttributeAccessIssue]
    if serializer.instance is not None:
        queryset = queryset.exclude(pk=serializer.instance.pk)
    if queryset.exists():
        raise serializers.ValidationError(f"A {label} with this name already exists.")
    return value
