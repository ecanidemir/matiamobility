# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR back-to-draft: submitted -> draft by system administrator only.

Wrongly opened records re-enter the editable draft phase for correction.
Segregated stock stays in the NCR location; the submit stamps are
cleared while every entered field stays.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestNcrBackToDraft(TransactionCase):
    """Back-to-draft guards and effects."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        sysadmin_group = cls.env.ref("base.group_system")
        cls.env.user.write(
            {"group_ids": [(4, sysadmin_group.id), (4, cls.manager_group.id)]}
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Back Draft Warehouse", "code": "BCKDRFT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Back Draft Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Back Draft Category", "code": "back_draft"})
        cls.manager_only = cls.env["res.users"].create(
            {
                "name": "Back Draft Manager Only",
                "login": "qc_back_draft_manager",
                "group_ids": [
                    (4, cls.manager_group.id),
                    (4, cls.env.ref("stock.group_stock_user").id),
                ],
            }
        )
        cls.reporter_only = cls.env["res.users"].create(
            {
                "name": "Back Draft Reporter",
                "login": "qc_back_draft_reporter",
                "group_ids": [
                    (4, cls.env.ref("matiamobility_qc.group_ncr_user").id)
                ],
            }
        )

    def _submitted_ncr(self, qty=1.0):
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Wrong batch picked.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": qty,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": self.warehouse.lot_stock_id.id,
                        },
                    )
                ],
            }
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        self.assertTrue(ncr.segregated)
        return ncr

    def test_admin_back_to_draft_clears_stamps_keeps_stock(self):
        """Sysadmin returns the record: draft, unstamped, stock stays."""
        ncr = self._submitted_ncr()
        ncr.action_back_to_draft()
        self.assertEqual(ncr.state, "draft")
        self.assertFalse(ncr.submitted_by)
        self.assertFalse(ncr.submit_date)
        self.assertTrue(ncr.segregated)
        self.assertEqual(ncr.defect_description, "Wrong batch picked.")
        # The draft is editable again by the reporter path.
        ncr.write({"defect_description": "Corrected description."})
        self.assertEqual(ncr.defect_description, "Corrected description.")
        # Batch correction also works: the segregated unit at the NCR
        # location credits the draft ceiling (origin holds 4 left).
        ncr.line_ids.write({"product_uom_qty": 5.0})
        self.assertEqual(ncr.line_ids.product_uom_qty, 5.0)
        ncr.action_submit()
        self.assertTrue(ncr.segregated)

    def test_qty_reduction_returns_excess_and_cancel_closes(self):
        """Back-to-draft quantity cut returns the excess to source."""
        ncr = self._submitted_ncr(qty=3.0)
        ncr.action_back_to_draft()
        quant_model = self.env["stock.quant"]
        ncr_loc = ncr.ncr_location_id
        shelf = self.warehouse.lot_stock_id
        # 5 on hand originally: 3 segregated, 2 left on the shelf.
        self.assertEqual(
            quant_model._get_available_quantity(self.product, shelf), 2.0
        )
        ncr.line_ids.write({"product_uom_qty": 2.0})
        self.assertEqual(
            quant_model._get_available_quantity(self.product, shelf), 3.0
        )
        self.assertEqual(
            quant_model._get_available_quantity(self.product, ncr_loc), 2.0
        )
        ncr.action_submit()
        ncr.with_user(self.manager_only).action_cancel()
        self.assertEqual(ncr.state, "cancelled")
        self.assertEqual(
            quant_model._get_available_quantity(self.product, shelf), 5.0
        )
        self.assertEqual(
            quant_model._get_available_quantity(self.product, ncr_loc), 0.0
        )

    def test_partial_gap_reduction_not_blocked(self):
        """Unstamped partial-gap line: reduction keeps pool credit."""
        quant_model = self.env["stock.quant"]
        shelf = self.warehouse.lot_stock_id
        quant_model._update_available_quantity(self.product, shelf, 10.0)
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": shelf.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Partial gap batch.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 15.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": shelf.id,
                        },
                    )
                ],
            }
        )
        # Six units already quarantined (moved from the origin shelf
        # after the draft was created at the full 15-unit ceiling):
        # submit segregates only the 9-unit gap and leaves the line
        # unstamped, with the origin shelf empty afterwards.
        quant_model._update_available_quantity(
            self.product, shelf, -6.0
        )
        quant_model._update_available_quantity(
            self.product, ncr.ncr_location_id, 6.0
        )
        ncr.action_submit()
        self.assertTrue(ncr.segregated)
        self.assertFalse(ncr.line_ids.segregate_move_id)
        ncr.action_back_to_draft()
        ncr.line_ids.write({"product_uom_qty": 10.0})
        self.assertEqual(ncr.line_ids.product_uom_qty, 10.0)
        ncr.action_submit()
        ncr.with_user(self.manager_only).action_cancel()
        self.assertEqual(ncr.state, "cancelled")

    def test_manager_can_back_to_draft(self):
        """NCR managers may return a wrongly submitted record."""
        ncr = self._submitted_ncr()
        ncr.with_user(self.manager_only).action_back_to_draft()
        self.assertEqual(ncr.state, "draft")
        self.assertFalse(ncr.submitted_by)

    def test_reporter_cannot_back_to_draft(self):
        """Reporters cannot return a submitted record."""
        ncr = self._submitted_ncr()
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter_only).action_back_to_draft()
        self.assertEqual(ncr.state, "submitted")

    def test_forged_write_without_button_is_rejected(self):
        """Direct state write without the button context fails."""
        ncr = self._submitted_ncr()
        with self.assertRaises(UserError):
            ncr.write(
                {
                    "state": "draft",
                    "submitted_by": False,
                    "submit_date": False,
                }
            )
        self.assertEqual(ncr.state, "submitted")

    def test_non_submitted_back_to_draft_is_blocked(self):
        """Draft and decided records cannot use the return button."""
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Still draft.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": self.warehouse.lot_stock_id.id,
                        },
                    )
                ],
            }
        )
        self.assertEqual(ncr.state, "draft")
        with self.assertRaises(UserError):
            ncr.action_back_to_draft()
