# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One repaired lot per NCR, opened at return to stock.

Repairs run on the original lot through every round; only the final
return opens the single new lot (``243800`` -> ``243800A``), and a later
NCR repairing that lot steps to ``243800B``. Serials keep theirs and
only collect the NCR note on their Description.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestReworkLotClose(TransactionCase):
    """Return-time lot rotation, suffix increment, and serial notes."""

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
        internal_type = cls.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", cls.warehouse.id),
            ],
            limit=1,
        )
        if not internal_type:
            # Synthetic CI warehouses can lack an internal operation
            # type; a real configured warehouse always has one, and
            # return decisions open a transfer through it (same pattern
            # as the TestNcrLifecycle ensure blocks).
            stock = cls.warehouse.lot_stock_id
            internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "Rework Lot Internal",
                    "code": "internal",
                    "sequence_code": "RWLOT-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.internal_type = internal_type
        cls.product = cls.env["product.product"].create(
            {"name": "Rework Lot Part", "is_storable": True, "tracking": "lot"}
        )
        cls.old_lot = cls.env["stock.lot"].create(
            {
                "name": "RWLOT-1",
                "product_id": cls.product.id,
                "note": "<p>Factory note stays.</p>",
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 1.0, lot_id=cls.old_lot
        )
        cls.serial_product = cls.env["product.product"].create(
            {
                "name": "Rework Serial Part",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        cls.serial = cls.env["stock.lot"].create(
            {
                "name": "RWSER-1",
                "product_id": cls.serial_product.id,
                "note": "<p>Factory note stays.</p>",
            }
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.serial_product,
            cls.warehouse.lot_stock_id,
            1.0,
            lot_id=cls.serial,
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Rework Lot Category", "code": "rework_lot"})
        cls.tag = cls.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )

    def _draft_ncr(self, product, lot):
        """Create a draft NCR with one tracked batch line.

        :param product: product to quarantine.
        :param lot: source lot/serial of the batch.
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
                "defect_description": "Tracked batch to repair.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": product.uom_id.id,
                            "lot_id": lot.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )

    def _finish_repair(self, ncr):
        """Decide rework on the NCR and finish its repair job.

        :param ncr: submitted NCR record.
        :return: done repair job.
        """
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
        return job

    def test_finish_keeps_original_lot(self):
        """Finishing a repair does not rename anything yet."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        job = self._finish_repair(ncr)
        self.assertFalse(job.repaired_lot_id)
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
        self.assertEqual(old_onhand, 1.0)
        ncr._check_ncr_stock()

    def test_return_opens_single_repaired_lot(self):
        """The return opens XA once; the transfer pins it."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        job = self._finish_repair(ncr)
        ncr.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        new_lot = job.repaired_lot_id
        self.assertTrue(new_lot)
        self.assertEqual(new_lot.name, "%sA" % self.old_lot.name)
        ncr_loc = ncr.ncr_location_id
        self.assertEqual(
            sum(
                quant.quantity
                for quant in self.env["stock.quant"].search(
                    [
                        ("product_id", "=", self.product.id),
                        ("location_id", "=", ncr_loc.id),
                        ("lot_id", "=", self.old_lot.id),
                    ]
                )
            ),
            0.0,
        )
        self.assertEqual(
            sum(
                quant.quantity
                for quant in self.env["stock.quant"].search(
                    [
                        ("product_id", "=", self.product.id),
                        ("location_id", "=", ncr_loc.id),
                        ("lot_id", "=", new_lot.id),
                    ]
                )
            ),
            1.0,
        )
        self.assertIn(ncr.name, new_lot.note or "")
        self.assertIn("Factory note stays.", new_lot.note or "")
        self.assertLess(
            (new_lot.note or "").index("Factory note stays."),
            (new_lot.note or "").index(ncr.name),
        )
        move_lines = ncr.return_picking_id.move_ids.mapped("move_line_ids")
        self.assertTrue(move_lines)
        self.assertEqual(move_lines.mapped("lot_id").ids, [new_lot.id])
        ncr._check_ncr_stock()

    def test_two_batches_same_product_close_after_return(self):
        """Two lots of one product return and close (merged move ok)."""
        second_lot = self.env["stock.lot"].create(
            {"name": "RWLOT-2", "product_id": self.product.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.warehouse.lot_stock_id, 1.0, lot_id=second_lot
        )
        line_values = []
        for lot in (self.old_lot, second_lot):
            line_values.append(
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_qty": 1.0,
                        "uom_id": self.product.uom_id.id,
                        "lot_id": lot.id,
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            )
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Two batches to repair.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": line_values,
            }
        )
        ncr.action_submit()
        self._finish_repair(ncr)
        for job in ncr.rework_job_ids.filtered(
            lambda job: job.state == "open"
        ):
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
        ncr.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        for job in ncr.rework_job_ids:
            self.assertTrue(job.repaired_lot_id)
        picking = ncr.return_picking_id
        self.assertTrue(picking)
        for move_line in picking.move_ids.mapped("move_line_ids"):
            move_line.quantity = 1.0
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        ncr.write(
            {
                "risk_assessment": "Impact: none delivered / "
                "Likelihood: low / Rationale: test batches.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_redecide_split_carries_repaired_lots(self):
        """Split after repair: return part rotates, scrap part follows."""
        second_lot = self.env["stock.lot"].create(
            {"name": "RWLOT-2", "product_id": self.product.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.warehouse.lot_stock_id, 2.0, lot_id=second_lot
        )
        line_values = []
        for lot, qty in ((self.old_lot, 1.0), (second_lot, 2.0)):
            line_values.append(
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_qty": qty,
                        "uom_id": self.product.uom_id.id,
                        "lot_id": lot.id,
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            )
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Two batches to repair.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": line_values,
            }
        )
        ncr.action_submit()
        self._finish_repair(ncr)
        for job in ncr.rework_job_ids.filtered(
            lambda job: job.state == "open"
        ):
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
        ncr.write(
            {
                "risk_assessment": "Impact: none delivered / "
                "Likelihood: low / Rationale: test batches.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_redecide(
            "split", {"decision_note": "Split by outcome after repair."}
        )
        self.assertEqual(ncr.decision, "split")
        # A removed-part follow-up exists BEFORE the split confirm:
        # it must not make the wizard report "already split".
        followup = self.env["matiamobility.ncr"].with_context(
            ncr_migration=True
        ).create(
            {
                "parent_id": ncr.id,
                "warehouse_id": self.warehouse.id,
                "company_id": ncr.company_id.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "track_stock": False,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.serial_product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.serial_product.uom_id.id,
                            "lot_id": self.serial.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        # Link the follow-up to a consumption line BEFORE confirm:
        # realtime _execute stamps child_ncr_id together with the
        # follow-up creation, and only then is it excluded from
        # _split_child_ids at confirm time.
        pre_job = ncr.rework_job_ids.filtered(
            lambda job: job.lot_id == second_lot
        )[:1]
        pre_line = pre_job.consumption_ids[:1]
        if not pre_line:
            pre_line = (
                self.env["matiamobility.ncr.rework.line"]
                .sudo()
                .with_context(ncr_migration=True)
                .create(
                    {
                        "job_id": pre_job.id,
                        "product_id": self.serial_product.id,
                        "product_uom_qty": 1.0,
                        "uom_id": self.serial_product.uom_id.id,
                        "lot_id": self.serial.id,
                    }
                )
            )
        pre_line.sudo().with_context(ncr_migration=True).write(
            {"child_ncr_id": followup.id}
        )
        wizard = self.env["matiamobility.ncr.split.wizard"].create(
            {
                "ncr_id": ncr.id,
                "line_ids": [
                    (0, 0, {"qty_return_stock": 1.0}),
                    (
                        0,
                        0,
                        {"qty_return_stock": 1.0, "qty_scrap": 1.0},
                    ),
                ],
            }
        )
        wizard.action_confirm_split()
        self.assertTrue(ncr.child_ids)
        for job in ncr.rework_job_ids:
            self.assertTrue(
                job.repaired_lot_id, "Split must rotate repaired lots."
            )
        return_children = ncr.child_ids.filtered(
            lambda child: child.decision == "return_stock"
        )
        scrap_children = ncr.child_ids.filtered(
            lambda child: child.decision == "scrap"
        )
        self.assertEqual(len(return_children), 1)
        self.assertEqual(len(scrap_children), 1)
        return_lots = return_children.line_ids.mapped("lot_id")
        self.assertEqual(len(return_lots), 2)
        self.assertNotIn(self.old_lot, return_lots)
        self.assertNotIn(second_lot, return_lots)
        scrap_child = scrap_children[:1]
        second_job = ncr.rework_job_ids.filtered(
            lambda job: job.lot_id == second_lot
        )[:1]
        self.assertTrue(second_job.repaired_lot_id)
        self.assertEqual(
            scrap_child.line_ids.lot_id, second_job.repaired_lot_id
        )
        # The follow-up linked before the split must not poison
        # split coverage or the auto-close either.
        self.assertEqual(pre_line.child_ncr_id, followup)
        return_child = return_children[:1]
        return_child.write({"decision_note": "Return repaired units."})
        return_child.action_decide()
        picking = return_child.return_picking_id
        self.assertTrue(picking)
        for move_line in picking.move_ids.mapped("move_line_ids"):
            move_line.quantity = 1.0
        picking.button_validate()
        return_child.action_close()
        self.assertEqual(return_child.state, "closed")
        scrap_child.write({"decision_note": "Scrap the failed unit."})
        scrap_child.action_decide()
        scrap_child.line_ids.scrap_id.action_validate()
        scrap_child.action_close()
        self.assertEqual(scrap_child.state, "closed")
        # Split parents close automatically with their last child.
        self.assertEqual(ncr.state, "closed")
        self.assertEqual(ncr.linked_count, 2)
        wizard = self.env["matiamobility.ncr.linked.wizard"].browse(
            ncr.action_open_linked_records()["res_id"]
        )
        self.assertEqual(wizard.line_ids.mapped("kind"), ["job", "job"])
        opened = wizard.line_ids[:1].action_open_record()
        self.assertEqual(opened["res_model"], "matiamobility.ncr.rework")

    def test_redecide_split_rejected_for_single_unit(self):
        """A one-unit repair NCR cannot dead-end into split."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        self._finish_repair(ncr)
        with self.assertRaises(UserError):
            ncr.action_redecide(
                "split", {"decision_note": "Split it."}
            )

    def test_cancelled_job_blocks_pass_mirror(self):
        """A cancelled sibling job keeps the round verdict empty."""
        second_lot = self.env["stock.lot"].create(
            {"name": "RWLOT-CXL", "product_id": self.product.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.warehouse.lot_stock_id, 1.0, lot_id=second_lot
        )
        line_values = []
        for lot in (self.old_lot, second_lot):
            line_values.append(
                (
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "product_uom_qty": 1.0,
                        "uom_id": self.product.uom_id.id,
                        "lot_id": lot.id,
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            )
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Two batches to repair.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "line_ids": line_values,
            }
        )
        ncr.action_submit()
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
        jobs = ncr.rework_job_ids
        self.assertEqual(len(jobs), 2)
        jobs[1].action_cancel()
        jobs[0].write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        jobs[0].action_start()
        jobs[0].action_finish()
        self.assertEqual(jobs[0].state, "done")
        self.assertFalse(ncr.rework_verdict)
        # The empty verdict must not dead-end into redecide: the
        # cancelled sibling waives the verification quartet.
        ncr._check_redecide_requirements(
            "return_stock", {"decision_note": "Return the good batch."}
        )

    def test_linked_wizard_lists_the_scrap_order(self):
        """The linked-records wizard lists and opens the scrap order."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        scrap = ncr.line_ids.scrap_id
        self.assertTrue(scrap)
        self.assertEqual(ncr.linked_count, 1)
        action = ncr.action_open_linked_records()
        self.assertEqual(
            action["res_model"], "matiamobility.ncr.linked.wizard"
        )
        wizard = self.env["matiamobility.ncr.linked.wizard"].browse(
            action["res_id"]
        )
        self.assertEqual(wizard.line_ids.mapped("kind"), ["scrap"])
        self.assertEqual(
            wizard.line_ids.record_name, self.product.display_name
        )
        opened = wizard.line_ids.action_open_record()
        self.assertEqual(opened["res_model"], "stock.scrap")
        self.assertEqual(opened["res_id"], scrap.id)

    def test_second_ncr_steps_suffix_forward(self):
        """Repairing XA in a new NCR opens XB, not XAA."""
        first = self._draft_ncr(self.product, self.old_lot)
        first.action_submit()
        self._finish_repair(first)
        first.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        repaired_a = first.rework_job_ids[:1].repaired_lot_id
        self.assertTrue(repaired_a)
        # The first NCR's confirmed return transfer reserves its repaired
        # lot in the shared NCR location, so top the shelf up: the second
        # NCR's return rotation needs free stock, not just stock on hand.
        self.env["stock.quant"]._update_available_quantity(
            self.product, first.ncr_location_id, 1.0, lot_id=repaired_a
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, self.warehouse.lot_stock_id, 1.0, lot_id=repaired_a
        )
        second = self._draft_ncr(self.product, repaired_a)
        second.action_submit()
        self._finish_repair(second)
        second.action_redecide(
            "return_stock", {"decision_note": "Repaired again."}
        )
        repaired_b = second.rework_job_ids[:1].repaired_lot_id
        self.assertTrue(repaired_b)
        self.assertEqual(repaired_b.name, "%sB" % self.old_lot.name)

    def test_serial_keeps_number_collects_note(self):
        """A repaired serial keeps its number; the NCR note is appended."""
        ncr = self._draft_ncr(self.serial_product, self.serial)
        ncr.action_submit()
        job = self._finish_repair(ncr)
        ncr.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        self.assertFalse(job.repaired_lot_id)
        self.assertEqual(
            self.env["stock.lot"].search_count(
                [("product_id", "=", self.serial_product.id)]
            ),
            1,
        )
        self.serial.invalidate_recordset()
        self.assertIn("Factory note stays.", self.serial.note or "")
        self.assertIn(ncr.name, self.serial.note or "")
        move_lines = ncr.return_picking_id.move_ids.mapped("move_line_ids")
        self.assertEqual(move_lines.mapped("lot_id").ids, [self.serial.id])

    def test_redecide_wizard_warns_relabel(self):
        """The re-decide confirm warns to change the physical labels."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        self._finish_repair(ncr)
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id, default_mode="redecide")
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "return_stock",
                    "decision_note": "Repaired, return to stock.",
                }
            )
        )
        result = wizard.action_confirm_decision()
        self.assertEqual(result.get("type"), "ir.actions.client")
        self.assertEqual(result.get("tag"), "display_notification")
        params = result.get("params", {})
        self.assertIn(self.old_lot.name, params.get("message", ""))
        new_lot = ncr.rework_job_ids[:1].repaired_lot_id
        self.assertIn(new_lot.name, params.get("message", ""))
        self.assertEqual(params.get("next", {}).get("res_id"), ncr.id)

    def test_plain_decide_wizard_returns_form(self):
        """Without repair the decide confirm opens the form silently."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "return_stock",
                    "decision_note": "Use as is.",
                }
            )
        )
        result = wizard.action_submit_decision()
        self.assertEqual(result.get("type"), "ir.actions.act_window")
        self.assertEqual(result.get("res_id"), ncr.id)

    def test_stamped_job_rejects_forged_rewrite(self):
        """A stamped repaired lot cannot be rewritten afterwards."""
        ncr = self._draft_ncr(self.product, self.old_lot)
        ncr.action_submit()
        self._finish_repair(ncr)
        ncr.action_redecide(
            "return_stock", {"decision_note": "Repaired, return to stock."}
        )
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job.repaired_lot_id)
        foreign = self.env["stock.lot"].create(
            {"name": "RWLOT-FOREIGN", "product_id": self.product.id}
        )
        with self.assertRaises(UserError):
            job.write({"repaired_lot_id": foreign.id})
        self.assertNotEqual(job.repaired_lot_id.id, foreign.id)

    def test_plain_return_still_pins_original_lot(self):
        """Without repair the return keeps pinning the batch lot."""
        ncr = self._draft_ncr(self.product, self.old_lot)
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
        self.assertTrue(move_lines)
        self.assertEqual(move_lines.mapped("lot_id").ids, [self.old_lot.id])
