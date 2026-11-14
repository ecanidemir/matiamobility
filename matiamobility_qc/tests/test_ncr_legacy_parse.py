# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Unit tests for the legacy NCR note parser (no database needed).

Fixtures use verbatim section-1 cell contents from the migrated records.
Run locally without Odoo::

    python -m unittest matiamobility_qc.tests.test_ncr_legacy_parse
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from ncr_legacy_parse import extract_definition  # noqa: E402


def _table(header, cell):
    """Wrap a header + section-1 cell in the legacy two-row table shape."""
    return (
        "<table><tbody>"
        "<tr><td><strong>%s</strong></td></tr>"
        "<tr><td>%s</td></tr>"
        "</tbody></table>" % (header, cell)
    )


TR_HEADER = "1) Uygunsuzluğun Tanımı ve Düzeltme Önerisi"
EN_HEADER = "1) NC Description and Correction Proposal"


class TestExtractDefinition(unittest.TestCase):
    """Section-1 definition extraction with signature stripping."""

    def test_tr_trailing_signature(self):
        """Reporter name + date at the end is removed, typos kept verbatim."""
        note = _table(
            TR_HEADER,
            "&nbsp;Parça üerindeki diş açılan delikler kaçık ve toleransın "
            "dışıda, Hurda , Firmaya iade&nbsp; Şaban Dim 08 Ocak 2025",
        )
        self.assertEqual(
            extract_definition(note),
            "Parça üerindeki diş açılan delikler kaçık ve toleransın "
            "dışıda, Hurda , Firmaya iade",
        )

    def test_tr_leading_signature(self):
        """Signature first, separator dash dropped, content kept."""
        note = _table(
            TR_HEADER,
            "&nbsp;\n\n<span>&nbsp;ŞABAN DİM 19 HAZİRAN 2023 - Montaj "
            "esnasında ilgili kabuk çizilmiştir.&nbsp;- Kabuk yeniden "
            "boyanabilir.</span>",
        )
        self.assertEqual(
            extract_definition(note),
            "Montaj esnasında ilgili kabuk çizilmiştir. "
            "- Kabuk yeniden boyanabilir.",
        )

    def test_tr_multiline_signature_last_line(self):
        """Signature on its own line is dropped, other lines joined."""
        note = _table(
            TR_HEADER,
            "M3K1PB04 Stok kodlu parçalardan 4 adedinde küçük kataforez "
            "(boya) hataları mevcut şartlı kabul olarak stoğa alındı."
            "<br>ŞABAN DİM 21 ŞUBAT 2024&nbsp;",
        )
        self.assertEqual(
            extract_definition(note),
            "M3K1PB04 Stok kodlu parçalardan 4 adedinde küçük kataforez "
            "(boya) hataları mevcut şartlı kabul olarak stoğa alındı.",
        )

    def test_tr_dotted_numeric_date(self):
        """Dotted ``DD.MM.YYYY`` signature date is recognized."""
        note = _table(
            TR_HEADER,
            "M3U2LN22: 3mm olması gereken ölçü 2,5mm"
            "<br>M3L2LN21: 0,5mm olması gereken ölçü 0,7mm"
            "<br>ŞABAN DİM 21.03.2024",
        )
        self.assertEqual(
            extract_definition(note),
            "M3U2LN22: 3mm olması gereken ölçü 2,5mm"
            "<br/>M3L2LN21: 0,5mm olması gereken ölçü 0,7mm",
        )

    def test_tr_bare_trailing_date(self):
        """Trailing month-name date without a reporter name is stripped."""
        note = _table(TR_HEADER, "Hatalı giriş iptal edildi. 26 Kasım 2024")
        self.assertEqual(
            extract_definition(note), "Hatalı giriş iptal edildi."
        )

    def test_tr_name_variants(self):
        """Name typo, bare first name, and lowercase month all strip."""
        for cell, expected in (
            (
                "Boya hatası mevcut. Şabann Dim 30 Ekim 2024",
                "Boya hatası mevcut.",
            ),
            (
                "Parçalar hurdaya ayrılabilir. Şaban 29 Ağustos 2024",
                "Parçalar hurdaya ayrılabilir.",
            ),
            (
                "Argeye kaldırılabilir. Şaban Dim 24 temmuz 2024",
                "Argeye kaldırılabilir.",
            ),
        ):
            with self.subTest(cell=cell):
                self.assertEqual(
                    extract_definition(_table(TR_HEADER, cell)), expected
                )

    def test_tr_parenthesis_name_kept(self):
        """A name without a date (e.g. ``(Aydın)``) is content, not a signature."""
        note = _table(
            TR_HEADER,
            "Çap 6,2 delikte eksen kaçması olmuş. Hurda (Aydın) "
            "Şaban Dim 18 NİSAN 2024",
        )
        self.assertEqual(
            extract_definition(note),
            "Çap 6,2 delikte eksen kaçması olmuş. Hurda (Aydın)",
        )

    def test_en_trailing_signature(self):
        note = _table(
            EN_HEADER,
            "Horn isn't working. Matia U.S. will try to repair in house. "
            "Kenneth Jacobs 04/17/2024",
        )
        self.assertEqual(
            extract_definition(note),
            "Horn isn't working. Matia U.S. will try to repair in house.",
        )

    def test_en_mid_text_signature(self):
        """Signature in the middle is removed, surrounding content joined."""
        note = _table(
            EN_HEADER,
            "&nbsp;During Incoming Inspection, Charger was found to not "
            "charge the device.&nbsp; &nbsp; &nbsp;To be scrapped.&nbsp; "
            "&nbsp; &nbsp;Kenneth Jacobs&nbsp; &nbsp; &nbsp;10/30/2024&nbsp; "
            "&nbsp; &nbsp;Soneil Charger&nbsp; &nbsp; &nbsp;Serial number "
            "244000",
        )
        self.assertEqual(
            extract_definition(note),
            "During Incoming Inspection, Charger was found to not charge "
            "the device. To be scrapped. Soneil Charger Serial number 244000",
        )

    def test_en_split_name_date(self):
        """Name and date separated by wide spacing still match."""
        note = _table(
            EN_HEADER,
            "&nbsp;Main Label too bent to apply to Tek.&nbsp; &nbsp; "
            "To be scrapped.&nbsp; &nbsp; Sydnee Warner&nbsp; &nbsp; "
            "05/12/2026",
        )
        self.assertEqual(
            extract_definition(note),
            "Main Label too bent to apply to Tek. To be scrapped.",
        )

    def test_no_signature_kept_whole(self):
        """Texts without a signature pass through unchanged."""
        for header, cell in (
            (TR_HEADER, "HATALI NCR GİRİŞİ İPTAL EDİLECEK"),
            (
                EN_HEADER,
                "Legacy NCR # 22120703 - transferring in Odoo to reflect "
                "NCR Status of part(s)",
            ),
        ):
            with self.subTest(cell=cell):
                self.assertEqual(
                    extract_definition(_table(header, cell)), cell
                )

    def test_unparseable_returns_none(self):
        """Non-tables, wrong headers, and empty cells are left untouched."""
        self.assertIsNone(extract_definition(""))
        self.assertIsNone(extract_definition(None))
        self.assertIsNone(extract_definition("<p>plain text</p>"))
        self.assertIsNone(
            extract_definition(_table("2) Karar", "some decision")))
        self.assertIsNone(extract_definition(_table(TR_HEADER, "&nbsp;")))
        self.assertIsNone(
            extract_definition("<table><tbody><tr><td>only row</td></tr>"
                               "</tbody></table>")
        )


if __name__ == "__main__":
    unittest.main()
