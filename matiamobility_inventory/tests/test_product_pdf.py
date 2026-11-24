# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drawing icon: line flag + modal popup action (business, post-install)."""

import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

#: Minimal bytes starting with the PDF magic so mimetype detects PDF.
MIN_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"


@tagged("post_install", "-at_install")
class TestProductPdfLines(TransactionCase):
    """Transfer lines flag the convention PDF and open it in a popup."""

    @classmethod
    def setUpClass(cls):
        """Create one product with a PDF and one without."""
        super().setUpClass()
        cls.with_pdf = cls.env["product.product"].create(
            {
                "name": "TEST DRAW WITH",
                "default_code": "TESTDRAW001",
                "is_storable": True,
            }
        )
        cls.without_pdf = cls.env["product.product"].create(
            {"name": "TEST DRAW WITHOUT", "is_storable": True}
        )
        template = cls.with_pdf.product_tmpl_id
        cls.doc = (
            cls.env["product.document"]
            .sudo()
            .create(
                {
                    "name": "TESTDRAW001.pdf",
                    "type": "binary",
                    "datas": base64.b64encode(MIN_PDF),
                    "res_model": "product.template",
                    "res_id": template.id,
                }
            )
        )

    def test_move_flags_pdf_and_opens_popup(self):
        """A move of the PDF product flags true and previews the PDF."""
        move = self.env["stock.move"].new(
            {"product_id": self.with_pdf.id}
        )
        self.assertTrue(move.has_product_pdf)
        action = move.action_open_product_pdf()
        self.assertEqual(
            action["res_model"], "matiamobility.product.pdf.preview"
        )
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["name"], self.doc.name)
        preview = self.env["matiamobility.product.pdf.preview"].browse(
            action["res_id"]
        )
        self.assertTrue(preview.exists())
        self.assertEqual(
            preview.attachment_id, self.doc.ir_attachment_id
        )
        self.assertIn(
            str(self.doc.ir_attachment_id.id), preview.viewer_html
        )

    def test_move_without_pdf_hides_icon_and_raises(self):
        """No PDF means no icon; direct RPC callers get a clear error."""
        move = self.env["stock.move"].new(
            {"product_id": self.without_pdf.id}
        )
        self.assertFalse(move.has_product_pdf)
        with self.assertRaises(UserError):
            move.action_open_product_pdf()

    def test_move_line_flags_pdf(self):
        """Detailed operation lines follow the same rule."""
        line = self.env["stock.move.line"].new(
            {"product_id": self.with_pdf.id}
        )
        self.assertTrue(line.has_product_pdf)
        line_none = self.env["stock.move.line"].new(
            {"product_id": self.without_pdf.id}
        )
        self.assertFalse(line_none.has_product_pdf)


@tagged("post_install", "-at_install")
class TestProductDocumentArchiveDelete(TransactionCase):
    """Archived product PDFs are admin-deletable but not writable."""

    @classmethod
    def setUpClass(cls):
        """Create a product with two same-name PDFs to force archiving."""
        super().setUpClass()
        cls.product = cls.env["product.product"].create(
            {
                "name": "TEST ARCH DELETE",
                "default_code": "TESTARCHDEL",
                "is_storable": True,
            }
        )
        cls.template = cls.product.product_tmpl_id
        docs = (
            cls.env["product.document"]
            .sudo()
            .create(
                [
                    {
                        "name": "TESTARCHDEL.pdf",
                        "type": "binary",
                        "datas": base64.b64encode(MIN_PDF),
                        "res_model": "product.template",
                        "res_id": cls.template.id,
                    },
                    {
                        "name": "TESTARCHDEL.pdf",
                        "type": "binary",
                        "datas": base64.b64encode(MIN_PDF),
                        "res_model": "product.template",
                        "res_id": cls.template.id,
                    },
                ]
            )
        )
        actives = docs.filtered("active")
        archived = docs.filtered(lambda doc: not doc.active)
        assert len(actives) == 1, "one row must stay current"
        assert len(archived) == 1, "older same-name row must archive"
        cls.archived = archived
        cls.non_admin = cls.env["res.users"].create(
            {
                "name": "Archive Delete Outsider",
                "login": "archive_delete_outsider",
                "group_ids": [
                    (
                        4,
                        cls.env.ref("base.group_user").id,
                    )
                ],
            }
        )

    def test_admin_can_delete_archived(self):
        """Administrators can unlink an archived product PDF."""
        archived_id = self.archived.id
        self.archived.sudo().unlink()
        self.assertFalse(
            self.env["product.document"].sudo().browse(archived_id).exists()
        )

    def test_admin_cannot_write_archived(self):
        """Administrators still cannot edit or restore archived rows."""
        with self.assertRaises(UserError):
            self.archived.sudo().write({"name": "TESTARCHDEL-renamed.pdf"})

    def test_non_admin_cannot_delete_archived(self):
        """Non-admin callers get AccessError on archived product PDFs."""
        with self.assertRaises(AccessError):
            self.archived.with_user(self.non_admin).unlink()
