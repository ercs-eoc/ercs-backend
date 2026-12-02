import typing
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl import load_workbook

from apps.geo.models import AdminArea, AdminAreaLevel


class Command(BaseCommand):
    help = "Import administrative areas from an Excel file."

    @typing.override
    def add_arguments(self, parser):
        parser.add_argument(
            "file_path",
            type=str,
            help="Path to the Excel file.",
        )
        parser.add_argument(
            "--country",
            type=str,
            default="Ethiopia",
            help="Country name (default: Ethiopia).",
        )

    @staticmethod
    def normalize(value):
        """Normalize Excel identifiers for parent lookups."""
        return str(value).strip().replace(" ", "_").casefold()

    @typing.override
    def handle(self, *args, **options):
        file_path = Path(options["file_path"])
        country_name = options["country"]

        if not file_path.exists():
            raise CommandError(f"File not found: {file_path}")

        workbook = load_workbook(file_path, read_only=True, data_only=True)
        worksheet = workbook.active

        if worksheet is None:
            raise CommandError("Excel file has no active worksheet.")

        rows = list(worksheet.iter_rows(values_only=True))

        if not rows:
            raise CommandError("Excel file is empty.")

        headers = [str(value).strip() if value else "" for value in rows[0]]
        data = [dict(zip(headers, row, strict=True)) for row in rows[1:] if row[0]]

        regions = [r for r in data if r["list_name"] == "regions"]
        zones = [r for r in data if r["list_name"] == "zones"]
        woredas = [r for r in data if r["list_name"] == "woredas"]

        if not regions or not zones or not woredas:
            raise CommandError("Missing administrative levels in Excel file.")

        self.stdout.write(
            f"Found {len(regions)} regions, {len(zones)} zones, {len(woredas)} woredas.",
        )

        with transaction.atomic():
            country, created = AdminArea.objects.update_or_create(
                level=AdminAreaLevel.COUNTRY,
                name=country_name,
                parent=None,
                defaults={},
            )

            self.stdout.write(
                f"Country: {country.name} ({'created' if created else 'updated'})",
            )

            region_map = {}
            zone_map = {}

            created_count = 0
            updated_count = 0

            def save_area(row, level, parent):
                nonlocal created_count, updated_count

                name = row["label"]

                area, created = AdminArea.objects.update_or_create(
                    level=level,
                    name=name,
                    parent=parent,
                    defaults={},
                )

                if created:
                    created_count += 1
                else:
                    updated_count += 1

                return area

            for row in regions:
                region = save_area(
                    row,
                    AdminAreaLevel.REGION,
                    country,
                )

                region_map[self.normalize(row["name"])] = region

            for row in zones:
                region_key = self.normalize(row["region"])
                region = region_map.get(region_key)

                if region is None:
                    raise CommandError(
                        f"Region not found for zone: {row['label']} (region: {row['region']})",
                    )

                zone = save_area(
                    row,
                    AdminAreaLevel.ZONE,
                    region,
                )

                zone_map[self.normalize(row["name"])] = zone

            for row in woredas:
                zone_key = self.normalize(row["zone"])
                zone = zone_map.get(zone_key)

                if zone is None:
                    raise CommandError(
                        f"Zone not found for woreda: {row['label']} (zone: {row['zone']})",
                    )

                save_area(
                    row,
                    AdminAreaLevel.WOREDA,
                    zone,
                )

        workbook.close()

        self.stdout.write(
            self.style.SUCCESS(
                f"Import completed successfully!\nCreated: {created_count}\nUpdated: {updated_count}",
            ),
        )
