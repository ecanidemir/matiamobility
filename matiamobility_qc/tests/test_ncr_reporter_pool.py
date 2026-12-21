# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Reporter pool: unclaimed drafts, submit-time claim, submit-day date.

Drafts open without a reporter (the pool owns them); whoever submits
claims the draft (reporter and report date stamp together). A claimed
draft stays its reporter's, and only a manager reassigns by hand.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestNcrReporterPool(TransactionCase):
    """Pool drafts, claim on submit, and the reassignment guards."""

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
                {"name": "Pool Warehouse", "code": "POOLWH"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Pool Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Pool Category", "code": "pool"})
        reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        # Submit segregates stock in the caller's environment, so the
        # reporters need inventory rights too (CI names Inventory/User
        # as sufficient for stock.move create). Production guards stay
        # untouched: only the test callers are authorized.
        stock_group = cls.env.ref("stock.group_stock_user")
        cls.reporter_a = cls.env["res.users"].create(
            {
                "name": "Pool Reporter A",
                "login": "qc_pool_reporter_a",
                "group_ids": [(4, reporter_group.id), (4, stock_group.id)],
            }
        )
        cls.reporter_b = cls.env["res.users"].create(
            {
                "name": "Pool Reporter B",
                "login": "qc_pool_reporter_b",
                "group_ids": [(4, reporter_group.id), (4, stock_group.id)],
            }
        )

    def _draft_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "report_date": False,
            "defect_description": "Pool batch.",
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
        values.update(overrides)
        return values

    def test_draft_opens_without_reporter(self):
        """A draft needs no reporter: the pool owns it."""
        ncr = self.env["matiamobility.ncr"].create(self._draft_values())
        self.assertEqual(ncr.state, "draft")
        self.assertFalse(ncr.reporter_id)
        self.assertFalse(ncr.report_date)

    def test_pool_draft_is_fillable_by_any_reporter(self):
        """Any reporter may work an unclaimed draft."""
        ncr = self.env["matiamobility.ncr"].create(self._draft_values())
        ncr.with_user(self.reporter_b).write(
            {"defect_description": "Picked up by B."}
        )
        self.assertEqual(ncr.defect_description, "Picked up by B.")

    def test_submit_claims_reporter_and_date(self):
        """Submitting claims the draft: reporter and date stamp together."""
        ncr = self.env["matiamobility.ncr"].create(self._draft_values())
        ncr.with_user(self.reporter_b).action_submit()
        self.assertEqual(ncr.state, "submitted")
        self.assertEqual(ncr.reporter_id, self.reporter_b)
        self.assertEqual(ncr.report_date, fields.Date.context_today(ncr))

    def test_claimed_draft_rejects_strangers(self):
        """A claimed draft stays its reporter's; strangers cannot submit."""
        ncr = self.env["matiamobility.ncr"].create(
            self._draft_values(reporter_id=self.reporter_a.id)
        )
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter_b).write(
                {"defect_description": "Stranger edit."}
            )
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter_b).action_submit()
        self.assertEqual(ncr.reporter_id, self.reporter_a)
        self.assertEqual(ncr.state, "draft")

    def test_plain_reassign_is_blocked_for_reporters(self):
        """Only a manager reassigns by hand; submit never overwrites."""
        ncr = self.env["matiamobility.ncr"].create(
            self._draft_values(reporter_id=self.reporter_a.id)
        )
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter_b).write(
                {"reporter_id": self.reporter_b.id}
            )
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter_b).action_submit()
        self.assertEqual(ncr.reporter_id, self.reporter_a)
        self.assertEqual(ncr.state, "draft")
