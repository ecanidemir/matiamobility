# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Repair rotates the lot; closing must follow the repaired lot.

Finishing a repair job moves the batch from ``OLD`` to ``OLDA`` inside
the NCR location. The close gate used to look for the original lot only
and blocked with "NCR location holds only 0.0", and the return transfer
pinned the gone lot so the warehouse could never fulfill it.
"""

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestReworkLotClose(TransactionCase):
    """Close gate and execution docs accept the repaired lot."""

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
                {"name": "Rework Lot Warehouse", "code": "RWLOT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Rework Lot Part", "is_storable": True, "tracking": "lot"}
        )
        cls.old_lot = cls.env["stock.lot"].create(
            {"name": "RWLOT-1", "product_id": cls.product.id}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 1.0, lot_id=cls.old_lot
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Rework Lot Category", "code": "rework_lot"})
        cls.tag = cls.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )

    def _draft_ncr(self):
        """Create a draft NCR with one lot-tracked batch line.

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
                "defect_description": "Lot-tracked batch to repair.",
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
                            "lot_id": self.old_lot.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )

    def _decided_rework_ncr(self):
        """Submit, decide rework, and finish the repair job (lot rotates).

        :return: decided NCR with a done repair job.
        """
        ncr = self._draft_ncr()
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "risk_assessment": "Low risk left.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "containment_actions": [(6, 0, self.tag.ids)],
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job, "Deciding rework must open a repair job.")
        job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        self.assertTrue(
            job.repaired_lot_id, "Finishing must rotate the repaired lot."
        )
        self.assertNotEqual(job.repaired_lot_id.id, self.old_lot.id)
        return ncr

    def test_rotated_line_passes_stock_gate(self):
        """The close gate counts the repaired lot next to the old one."""
        ncr = self._decided_rework_ncr()
        line = ncr.line_ids[:1]
        ncr_loc = ncr.ncr_location_id
        old_onhand = sum(
            quant.quantity
            for quant in self.env["stock.quant"].search(
                [
                    ("product_id", "=", self.product.id),
                    ("location_id", "=", ncr_loc.id),
                    ("lot_id", "=", self.old_lot.id),
                ]
            )
        )
        self.assertEqual(old_onhand, 0.0)
        # The reported failure: the old lot is gone from the NCR
        # location, the repaired lot holds the batch instead.
        ncr._check_ncr_stock()

    def test_return_after_repair_leaves_lot_open(self):
        """A return recorded after repair does not pin the gone lot."""
        ncr = self._decided_rework_ncr()
        ncr.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        self.assertTrue(ncr.return_picking_id)
        move_lines = ncr.return_picking_id.move_ids.mapped("move_line_ids")
        self.assertTrue(move_lines, "The return must carry move lines.")
        self.assertFalse(
            move_lines.mapped("lot_id"),
            "The repaired lot is picked by the warehouse, not pinned.",
        )

    def test_plain_return_still_pins_original_lot(self):
        """Without repair the return keeps pinning the batch lot."""
        ncr = self._draft_ncr()
        ncr.action_submit()
        ncr.write(
            {
                "decision": "return_stock",
                "decision_note": "Use as is.",
                "containment_actions": [(6, 0, self.tag.ids)],
            }
        )
        ncr.action_decide()
        move_lines = ncr.return_picking_id.move_ids.mapped("move_line_ids")
        self.assertTrue(move_lines, "The return must carry move lines.")
        self.assertEqual(
            move_lines.mapped("lot_id").ids, [self.old_lot.id]
        )
