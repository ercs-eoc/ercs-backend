import re
import xml.etree.ElementTree as ET
import zipfile

from django.conf import settings
from django.test import SimpleTestCase

TEMPLATE_PATH = settings.BASE_DIR / "static/files/create-team-member-template.xlsx"
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


class TestCreateTeamMemberTemplate(SimpleTestCase):
    """Sanity checks for the static bulk-import template served by `createTeamMemberTemplate`.

    NOTE: The region list on the `Lists` sheet is maintained by hand; it must match the
    REGION-level AdminArea names in the DB.
    """

    @classmethod
    def _read(cls, archive: zipfile.ZipFile, name: str) -> ET.Element:
        # Trusted: the template is a file committed to this repo
        return ET.fromstring(archive.read(name))  # noqa: S314

    @classmethod
    def _column_values(cls, sheet: ET.Element, strings: list[str], column: str) -> list[str]:
        values = []
        for cell in sheet.iterfind(".//m:sheetData/m:row/m:c", NS):
            if re.fullmatch(rf"{column}\d+", cell.attrib["r"]):
                value = cell.find("m:v", NS)
                assert value is not None
                assert value.text is not None
                values.append(strings[int(value.text)])
        return values

    def test_template(self):
        with zipfile.ZipFile(TEMPLATE_PATH) as archive:
            strings = [
                "".join(t.text or "" for t in si.iterfind(".//m:t", NS))
                for si in self._read(archive, "xl/sharedStrings.xml").iterfind("m:si", NS)
            ]
            workbook = self._read(archive, "xl/workbook.xml")
            data_sheet = self._read(archive, "xl/worksheets/sheet1.xml")
            lists_sheet = self._read(archive, "xl/worksheets/sheet2.xml")

        sheet_names = [sheet.attrib["name"] for sheet in workbook.iterfind(".//m:sheets/m:sheet", NS)]
        assert sheet_names == ["Data", "Lists"]

        # Header order (woreda must stay)
        header_row = data_sheet.find(".//m:sheetData/m:row[@r='1']", NS)
        assert header_row is not None
        headers = [strings[int(c.findtext("m:v", namespaces=NS) or "")] for c in header_row.iterfind("m:c", NS)]
        assert headers == [
            "name",
            "email",
            "phone_number",
            "sex",
            "position",
            "region",
            "woreda",
            "training",
            "field_of_study",
        ]

        # Region list: sorted, unique and fully covered by the `Regions` named range
        regions = self._column_values(lists_sheet, strings, "A")[1:]
        assert regions
        assert regions == sorted(regions)
        assert len(regions) == len(set(regions))
        defined_names = {dn.attrib["name"]: dn.text for dn in workbook.iterfind(".//m:definedNames/m:definedName", NS)}
        assert defined_names["Regions"] == f"Lists!$A$2:$A${len(regions) + 1}"

        # Data validations
        validations = {
            dv.attrib["sqref"]: (dv.findtext("m:formula1", namespaces=NS), dv.attrib.get("error", ""))
            for dv in data_sheet.iterfind(".//m:dataValidations/m:dataValidation", NS)
        }
        assert set(validations) == {"D2:D1001", "F2:F1001"}
        sex_formula, sex_error = validations["D2:D1001"]
        assert sex_formula == '"MALE,FEMALE,OTHER"'
        for value in ("MALE", "FEMALE", "OTHER"):
            assert value in sex_error
        assert validations["F2:F1001"][0] == "Regions"
        assert lists_sheet.find(".//m:dataValidations", NS) is None
