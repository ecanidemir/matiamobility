# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Quarantine-aware submit: NCR-held stock needs no source pull.

Setup/migration records hold their batches in the NCR location via manual
counts with no segregation move on file. Submit must accept that proof and
keep quarantine instead of demanding the source shelf.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestNcrQuarantineSubmit(TransactionCase):
    """Submit skips source pull when the NCR location covers the line."""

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
                {"name": "Quarantine Warehouse", "code": "QUAR"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Quarantine Part", "is_storable": True}
        )
        # The line create guard checks real availability at the origin
        # location, so the draft can only be built when the source shelf
        # covers it (same pattern as TestNcrLifecycle/TestReworkAutoSource).
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Quarantine Category", "code": "quarantine"})

    def _draft_ncr(self, qty):
        """Create a draft NCR with one batch line.

        :param qty: batch quantity.
        :return: draft NCR record.
        """
        return self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Quarantined batch.",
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
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )

    def test_covered_line_submits_without_source_stock(self):
        """NCR-held quantity submits; quarantine is kept, source untouched."""
        ncr = self._draft_ncr(2.0)
        ncr_loc = ncr.ncr_location_id
        self.assertTrue(ncr_loc)
        self.env["stock.quant"]._update_available_quantity(
            self.product, ncr_loc, 2.0
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        self.assertTrue(ncr.segregated)
        self.assertFalse(ncr.line_ids.mapped("segregate_move_id"))

    def test_uncovered_line_still_blocked(self):
        """No NCR stock and no source stock still raises the source error."""
        ncr = self._draft_ncr(2.0)
        # The fixture holds source stock so the draft can be created;
        # remove the quants to simulate the truly uncovered batch
        # (zeroing is rejected by core: quantity and reserved cannot
        # both be empty).
        self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.warehouse.lot_stock_id.id),
            ]
        ).unlink()
        with self.assertRaises(UserError):
            ncr.action_submit()
        self.assertEqual(ncr.state, "draft")
