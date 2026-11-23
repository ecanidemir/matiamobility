# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drawing icon on NCR batches and repair lines (business, post-install)."""

import base64

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models import product_pdf as pdf_helper

#: Minimal bytes starting with the PDF magic so mimetype detects PDF.
MIN_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


@tagged("post_install", "-at_install")
class TestNcrProductPdf(TransactionCase):
    """NCR lines flag the convention PDF and open it in a popup."""

    @classmethod
    def setUpClass(cls):
        """Create one product with a PDF and one without."""
        super().setUpClass()
        cls.with_pdf = cls.env["product.product"].create(
            {
                "name": "TEST NCR DRAW WITH",
                "default_code": "TESTNCRDRAW001",
                "is_storable": True,
            }
        )
        cls.without_pdf = cls.env["product.product"].create(
            {"name": "TEST NCR DRAW WITHOUT", "is_storable": True}
        )
        template = cls.with_pdf.product_tmpl_id
        cls.doc = (
            cls.env["product.document"]
            .sudo()
            .create(
                {
                    "name": "TESTNCRDRAW001.pdf",
                    "type": "binary",
                    "datas": base64.b64encode(MIN_PDF),
                    "res_model": "product.template",
                    "res_id": template.id,
                }
            )
        )

    def test_pick_rule_exact_and_single(self):
        """The shared helper picks exact names and single PDFs only."""
        doc_a = self.env["product.document"].new(
            {"name": "TESTNCRDRAW001.pdf"}
        )
        doc_b = self.env["product.document"].new({"name": "other.pdf"})
        picked = pdf_helper.pick_product_pdf(
            [doc_a, doc_b], "TESTNCRDRAW001"
        )
        self.assertIs(picked, doc_a)
        single = pdf_helper.pick_product_pdf([doc_b], False)
        self.assertIs(single, doc_b)
        self.assertIsNone(pdf_helper.pick_product_pdf([], "TESTNCRDRAW001"))
        self.assertIsNone(
            pdf_helper.pick_product_pdf([doc_a, doc_b], False)
        )

    def test_ncr_line_flags_pdf_and_opens_popup(self):
        """Batch lines flag the PDF and preview it in a popup."""
        line = self.env["matiamobility.ncr.line"].new(
            {"product_id": self.with_pdf.id}
        )
        self.assertTrue(line.has_product_pdf)
        action = line.action_open_product_pdf()
        self.assertEqual(
            action["res_model"], "matiamobility.ncr.pdf.preview"
        )
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["name"], self.doc.name)
        preview = self.env["matiamobility.ncr.pdf.preview"].browse(
            action["res_id"]
        )
        self.assertTrue(preview.exists())
        self.assertEqual(
            preview.attachment_id, self.doc.ir_attachment_id
        )
        self.assertIn(
            str(self.doc.ir_attachment_id.id), preview.viewer_html
        )

    def test_ncr_line_without_pdf_raises(self):
        """No PDF means no icon; direct callers get a clear error."""
        line = self.env["matiamobility.ncr.line"].new(
            {"product_id": self.without_pdf.id}
        )
        self.assertFalse(line.has_product_pdf)
        with self.assertRaises(UserError):
            line.action_open_product_pdf()

    def test_rework_line_flags_pdf(self):
        """Consumed-part rows follow the same rule."""
        line = self.env["matiamobility.ncr.rework.line"].new(
            {"product_id": self.with_pdf.id}
        )
        self.assertTrue(line.has_product_pdf)
        action = line.action_open_product_pdf()
        self.assertEqual(action["res_model"], "matiamobility.ncr.pdf.preview")
        self.assertEqual(action["target"], "new")
