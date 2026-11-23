# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Archived requirement categories stay on old NCRs, hide from selection.

``Off-Drawing`` is archived (``active=False``), never deleted: the model
blocks deletion of used tags (``_unlink_if_used``), and the NCR form
filters selection with ``[('active', '=', True)]``. These tests pin both
halves without touching stock.
"""

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestRequirementCategoryArchive(TransactionCase):
    """Selection hides archived tags; old NCRs keep them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Category = cls.env["matiamobility.ncr.requirement.category"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Archive Test Warehouse", "code": "ARCHT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Archive Test Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.active_cat = cls.Category.create(
            {"name": "Archive Active Cat", "code": "archive_active"}
        )
        cls.archived_cat = cls.Category.create(
            {
                "name": "Archive Off Cat",
                "code": "archive_off",
                "active": False,
            }
        )

    def test_archived_hidden_from_selection(self):
        """The selection domain offers active tags only."""
        visible = self.Category.search([("active", "=", True)])
        self.assertIn(self.active_cat, visible)
        self.assertNotIn(self.archived_cat, visible)

    def test_archived_stays_on_old_ncr(self):
        """A tag archived after use keeps its link; reads hide it by default.

        The link is written while the tag is active (the only path the
        ``[('active', '=', True)]`` selection domain allows), then the tag
        is archived. The relation row survives: a direct read with
        ``active_test=False`` still finds it, while the default read hides
        it exactly like the selection does.
        """
        tag = self.Category.create(
            {"name": "Archive Legacy Cat", "code": "archive_legacy"}
        )
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "requirement_category_ids": [(6, 0, tag.ids)],
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        self.assertIn(tag, ncr.requirement_category_ids)
        tag.write({"active": False})
        ncr.invalidate_recordset()
        self.assertNotIn(tag, ncr.requirement_category_ids)
        kept = ncr.with_context(
            active_test=False
        ).requirement_category_ids
        self.assertIn(tag, kept)
        self.assertTrue(kept.mapped("display_name"))
