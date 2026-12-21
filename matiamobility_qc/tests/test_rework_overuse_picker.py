# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""BOM overuse confirmation and stock picker for repair jobs.

Finishing with a changed quantity above the BOM quantity for the
repaired amount must open the confirmation wizard (state unchanged)
and only finish after the explicit confirm. Without overuse the
finish runs directly. The stock picker lists free quants of the
component and writes the picked source/lot (or clears both).
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestReworkOverusePicker(TransactionCase):
    """Overuse gate at finish + pick-stock wizard on consumed lines."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Overuse Test Warehouse", "code": "NCRX"}
            )
        cls.component = cls.env["product.product"].create(
            {"name": "Overuse Component", "is_storable": True}
        )
        cls.repaired = cls.env["product.product"].create(
            {"name": "Overuse Repaired", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.repaired, cls.warehouse.lot_stock_id, 5.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.warehouse.lot_stock_id, 10.0
        )
        cls.bom = cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.repaired.product_tmpl_id.id,
                "product_qty": 1.0,
                "product_uom_id": cls.repaired.uom_id.id,
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.component.id,
                            "product_qty": 2.0,
                            "product_uom_id": cls.component.uom_id.id,
                        },
                    )
                ],
            }
        )
        cls.bom_line = cls.bom.bom_line_ids.filtered(
            lambda line: line.product_id.id == cls.component.id
        )[:1]
        # Full lifecycle flow (submit -> decide rework): finishing a
        # job mirrors verification onto the NCR, which the write guard
        # only allows from the decided/rework state.
        ncr = cls.env["matiamobility.ncr"].with_context(
            ncr_migration=True
        ).create(
            {
                "warehouse_id": cls.warehouse.id,
                "company_id": cls.env.company.id,
                "source_location_id": cls.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "reporter_id": cls.env.user.id,
                "report_date": fields.Date.today(),
                "track_stock": False,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.repaired.id,
                            "product_uom_qty": 1.0,
                            "uom_id": cls.repaired.uom_id.id,
                            "origin_location_id": cls.warehouse.lot_stock_id.id,
                        },
                    )
                ],
            }
        )
        ncr.action_submit()
        tag = cls.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "risk_assessment": "Low risk left.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "containment_actions": [(6, 0, tag.ids)],
            }
        )
        ncr.action_decide()
        cls.job = ncr.rework_job_ids[:1].with_context(ncr_migration=False)
        assert cls.job, "Deciding rework must open a repair job."

    def _make_line(self, qty):
        """Create one consumed-part line on the class job.

        :param qty: changed quantity for the line.
        :return: ``matiamobility.ncr.rework.line`` record.
        """
        return self.env["matiamobility.ncr.rework.line"].create(
            {
                "job_id": self.job.id,
                "bom_line_id": self.bom_line.id,
                "product_id": self.component.id,
                "product_uom_qty": qty,
                "uom_id": self.component.uom_id.id,
                "removed_mode": "scrap" if qty else False,
            }
        )

    def _start_filled(self):
        """Start the job with all finish-mandatory fields filled.

        :return: the job, in progress.
        """
        self.job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Replaced the component.",
                "verify_note": "Criterion: fit / Measured: ok / Result: pass",
                "verify_verdict": "pass",
            }
        )
        self.job.action_start()
        return self.job

    def test_finish_with_exactly_enough_stock(self):
        """Finish consumes the last free units without double-counting."""
        self.env["stock.quant"]._update_available_quantity(
            self.component, self.warehouse.lot_stock_id, -8.0
        )
        line = self._make_line(2.0)
        line.write(
            {"source_location_id": self.warehouse.lot_stock_id.id}
        )
        self._start_filled()
        self.job.action_finish()
        self.assertEqual(self.job.state, "done")
        self.assertEqual(line.move_id.state, "done")
        self.assertEqual(
            line.move_id.move_line_ids.mapped("quantity"), [2.0]
        )
        self.assertEqual(
            self.env["stock.quant"]._get_available_quantity(
                self.component, self.warehouse.lot_stock_id
            ),
            0.0,
        )

    def test_overuse_expected_quantity(self):
        """Expected quantity scales the BOM row by the repaired amount."""
        line = self._make_line(3.0)
        overuse = self.job._overuse_lines()
        self.assertEqual(len(overuse), 1)
        self.assertEqual(overuse[0][0].id, line.id)
        self.assertEqual(overuse[0][1], 2.0)

    def test_overuse_aggregates_sibling_lines(self):
        """Two lines on one BOM row overuse only in total."""
        self._make_line(1.5)
        self._make_line(1.5)
        overuse = self.job._overuse_lines()
        self.assertEqual(len(overuse), 2)
        action = self.job._overuse_wizard_action(overuse)
        wizard = self.env["matiamobility.ncr.rework.overuse.wizard"].browse(
            action["res_id"]
        )
        self.assertIn("entered 3", wizard.message)

    def test_overuse_finish_opens_wizard_then_confirms(self):
        """Overuse blocks finish until the wizard confirms it."""
        self._make_line(3.0)
        self._start_filled()
        result = self.job.action_finish()
        self.assertIsInstance(result, dict)
        self.assertEqual(
            result.get("res_model"),
            "matiamobility.ncr.rework.overuse.wizard",
        )
        self.assertEqual(self.job.state, "in_progress")
        wizard = self.env["matiamobility.ncr.rework.overuse.wizard"].browse(
            result["res_id"]
        )
        self.assertIn(self.component.name, wizard.message)
        wizard.action_confirm()
        self.assertEqual(self.job.state, "done")

    def test_no_overuse_finish_runs_directly(self):
        """Changed quantity within the BOM finishes without a wizard."""
        self._make_line(2.0)
        self._start_filled()
        result = self.job.action_finish()
        self.assertTrue(result)
        self.assertEqual(self.job.state, "done")

    def test_all_zero_finish_asks_then_confirms(self):
        """All-zero quantities ask before finishing without material."""
        self._make_line(0.0)
        self._start_filled()
        result = self.job.action_finish()
        self.assertIsInstance(result, dict)
        self.assertEqual(
            result.get("res_model"),
            "matiamobility.ncr.rework.nomaterial.wizard",
        )
        self.assertEqual(self.job.state, "in_progress")
        wizard = self.env[
            "matiamobility.ncr.rework.nomaterial.wizard"
        ].browse(result["res_id"])
        self.assertIn("No part was changed", wizard.message)
        wizard.action_confirm()
        self.assertEqual(self.job.state, "done")

    def test_picker_confirm_and_clear(self):
        """Picking writes source and lot; clearing empties both."""
        line = self._make_line(1.0)
        action = line.action_open_stock_picker()
        self.assertEqual(
            action.get("res_model"), "matiamobility.ncr.rework.pick.wizard"
        )
        wizard = self.env["matiamobility.ncr.rework.pick.wizard"].browse(
            action["res_id"]
        )
        rows = wizard.line_ids.filtered(
            lambda row: row.location_id.id == self.warehouse.lot_stock_id.id
        )
        self.assertTrue(rows, "The stock shelf must be offered.")
        self.assertGreaterEqual(rows[0].free_qty, 1.0)
        rows[0].selected = True
        wizard.action_confirm()
        line.invalidate_recordset()
        self.assertEqual(
            line.source_location_id.id, self.warehouse.lot_stock_id.id
        )
        self.assertFalse(line.lot_id)
        self.assertEqual(
            line.selected_source, self.warehouse.lot_stock_id.complete_name
        )
        wizard2 = self.env["matiamobility.ncr.rework.pick.wizard"].create(
            {"line_id": line.id}
        )
        preselected = wizard2.line_ids.filtered("selected")
        self.assertEqual(len(preselected), 1, "Current pick must preselect.")
        self.assertEqual(
            preselected.location_id.id, self.warehouse.lot_stock_id.id
        )
        wizard2.action_clear()
        line.invalidate_recordset()
        self.assertFalse(line.source_location_id)
        self.assertFalse(line.lot_id)

    def test_form_arch_surfaces(self):
        """Form arch: picker surfaces present, drill-down buttons gone.

        The consumption list keeps Pick Stock with the combined
        Selected Source display, no Drawing/Forecast buttons (product
        name click opens the product instead, see
        ncr_rework_product_open.js), and the finish-mandatory job
        fields carry the visual required class (red marking forced
        by ncr_rework_required.scss) without blocking required
        expressions, so Pick Stock stays usable while they are
        still empty and entered quantities save normally first.
        """
        view = self.env["ir.ui.view"].search(
            [("name", "=", "matiamobility.ncr.rework.form")], limit=1
        )
        self.assertTrue(view, "Repair job form view must exist.")
        arch = view.arch_db
        self.assertIn("action_open_stock_picker", arch)
        self.assertIn(
            'invisible="not job_is_open or not product_uom_qty '
            'or x_other_operator"',
            arch,
        )
        self.assertNotIn("action_open_product_forecast", arch)
        list_view = self.env["ir.ui.view"].search(
            [("name", "=", "matiamobility.ncr.rework.list")], limit=1
        )
        self.assertTrue(list_view, "Repair job list view must exist.")
        self.assertNotIn("action_open_product_pdf", list_view.arch_db)
        self.assertIn('name="selected_source" readonly="1"', arch)
        self.assertIn('name="uom_id" readonly="1" width="70px"', arch)
        self.assertIn('name="action_open_stock_picker"', arch)
        self.assertIn('width="115px" invisible="not job_is_open', arch)
        self.assertIn('name="removed_mode" placeholder="Please Select"', arch)
        self.assertNotIn("decoration-danger", arch)
        self.assertNotIn('name="source_location_id" readonly="1"', arch)
        self.assertNotIn('name="lot_id" readonly="1"', arch)
        self.assertNotIn("required=\"state ==", arch)
        self.assertNotIn('required="product_uom_qty', arch)
        self.assertGreaterEqual(arch.count("o_required_modifier"), 5)

    def test_zero_quantity_clears_source_and_decision(self):
        """Zeroing the changed quantity drops source, lot and decision."""
        line = self._make_line(2.0)
        self.assertIn("Auto", line.selected_source)
        line.write(
            {"source_location_id": self.warehouse.lot_stock_id.id}
        )
        self.assertTrue(line.source_location_id)
        self.assertTrue(line.selected_source)
        line.write({"product_uom_qty": 0.0})
        self.assertFalse(line.source_location_id)
        self.assertFalse(line.lot_id)
        self.assertFalse(line.removed_mode)
        self.assertFalse(line.removed_product_id)
        self.assertFalse(line.selected_source)
        created = self.env["matiamobility.ncr.rework.line"].create(
            {
                "job_id": self.job.id,
                "bom_line_id": self.bom_line.id,
                "product_id": self.component.id,
                "product_uom_qty": 0.0,
                "uom_id": self.component.uom_id.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "removed_mode": "scrap",
            }
        )
        self.assertFalse(created.source_location_id)
        self.assertFalse(created.removed_mode)
        onchange_line = self._make_line(2.0)
        onchange_line.write(
            {"source_location_id": self.warehouse.lot_stock_id.id}
        )
        onchange_line.product_uom_qty = 0.0
        onchange_line._onchange_product_uom_qty()
        self.assertFalse(onchange_line.source_location_id)
        self.assertFalse(onchange_line.removed_mode)
        self.assertFalse(onchange_line.selected_source)

    def test_execution_stamps_cannot_be_hand_written(self):
        """move_id / child_ncr_id stamps are system-written only."""
        line = self._make_line(2.0)
        with self.assertRaises(UserError):
            line.write({"move_id": 1})
        with self.assertRaises(UserError):
            line.write({"child_ncr_id": 1})

    def test_finish_rejects_foreign_done_move_stamp(self):
        """A hand-stamped foreign done move does not satisfy finish."""
        line = self._make_line(2.0)
        dest = self.job._production_location()
        foreign = self.env["stock.move"].create(
            {
                "product_id": self.component.id,
                "product_uom_qty": 1.0,
                "quantity": 1.0,
                "product_uom": self.component.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": dest.id,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.component.id,
                            "product_uom_id": self.component.uom_id.id,
                            "quantity": 1.0,
                            "location_id": self.warehouse.lot_stock_id.id,
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        foreign._action_done()
        self.env.cr.execute(
            "UPDATE matiamobility_ncr_rework_line SET move_id = %s "
            "WHERE id = %s",
            (foreign.id, line.id),
        )
        line.invalidate_recordset(["move_id"])
        self._start_filled()
        with self.assertRaises(UserError):
            self.job._check_finish_ready({"state": "done"})

    def test_part_followup_created_once_per_line(self):
        """The removed-part follow-up binds its line exactly once."""
        line = self._make_line(1.0)
        line.sudo().with_context(ncr_migration=True).write(
            {
                "removed_mode": "ncr",
                "removed_product_id": self.component.id,
                "removed_product_uom_qty": 1.0,
                "removed_uom_id": self.component.uom_id.id,
            }
        )
        self._start_filled()
        job = self.job.with_context(ncr_migration=False)
        child = job._open_part_ncr(line)
        self.env.cr.execute(
            "SELECT child_ncr_id FROM matiamobility_ncr_rework_line "
            "WHERE id = %s",
            (line.id,),
        )
        self.assertEqual(self.env.cr.fetchone()[0], child.id)
        with self.assertRaises(UserError):
            job._open_part_ncr(line)

    def test_picked_source_outside_warehouse_scope_rejected(self):
        """A hand-written source outside the spare scope fails finish."""
        outside = self.env["stock.location"].create(
            {
                "name": "Outside Scope",
                "usage": "internal",
                "location_id": self.warehouse.view_location_id.id,
            }
        )
        line = self._make_line(1.0)
        line.write({"source_location_id": outside.id})
        with self.assertRaises(UserError):
            self.job._check_consumption_stock()

    def test_unassigned_open_job_lines_editable_by_any_reporter(self):
        """Self-claim: lines of an unassigned open job can be edited."""
        self.assertFalse(self.job.operator_id)
        line = self._make_line(1.0)
        line.write({"product_uom_qty": 2.0})
        self.assertEqual(line.product_uom_qty, 2.0)

    def test_job_unlink_blocked_except_cancelled(self):
        """Open/done jobs cannot be deleted; cancelled can."""
        with self.assertRaises(Exception):
            self.job.unlink()
        self.job.action_cancel()
        self.job.unlink()
        self.assertFalse(self.job.exists())

    def test_picked_siblings_share_one_shelf_pool(self):
        """Two picked lines draw on one free-stock pool at finish."""
        self.env["stock.quant"]._update_available_quantity(
            self.component, self.warehouse.lot_stock_id, -8.0
        )
        for _index in (1, 2):
            line = self._make_line(2.0)
            line.write(
                {"source_location_id": self.warehouse.lot_stock_id.id}
            )
        with self.assertRaises(UserError):
            self.job._check_consumption_stock()

    def test_stale_overuse_confirmation_rejected(self):
        """Quantities changed after opening void the confirmation."""
        line = self._make_line(3.0)
        self._start_filled()
        result = self.job.action_finish()
        wizard = self.env["matiamobility.ncr.rework.overuse.wizard"].browse(
            result["res_id"]
        )
        line.write({"product_uom_qty": 4.0})
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(self.job.state, "in_progress")

    def test_removed_lot_comes_from_line_not_job(self):
        """Derived removed lot is the consumed lot, never the job lot."""
        lot = self.env["stock.lot"].create(
            {"name": "COMP-LOT-1", "product_id": self.component.id}
        )
        line = self._make_line(1.0)
        line.write({"lot_id": lot.id})
        line._derive_removed_part()
        self.assertEqual(line.removed_lot_id, lot)
        self.assertEqual(line.removed_lot_id.product_id, self.component)

    def test_forged_overuse_flag_does_not_finish(self):
        """The bare context flag no longer confirms overuse."""
        self._make_line(3.0)
        self._start_filled()
        result = self.job.with_context(
            ncr_overuse_confirmed=True
        ).action_finish()
        self.assertEqual(
            result.get("res_model"),
            "matiamobility.ncr.rework.overuse.wizard",
        )
        self.assertEqual(self.job.state, "in_progress")

    def test_open_job_scope_locked(self):
        """Scope fields cannot change even before starting."""
        with self.assertRaises(UserError):
            self.job.write({"product_uom_qty": 99.0})

    def test_pick_stock_blocked_on_cancelled_job(self):
        """The picker refuses to open from a cancelled job."""
        line = self._make_line(1.0)
        self.job.action_cancel()
        with self.assertRaises(UserError):
            line.action_open_stock_picker()

    def test_operator_without_reporter_rights_rejected(self):
        """Assigning a group-less user as technician is rejected."""
        outsider = self.env["res.users"].create(
            {"name": "No Rights Tech", "login": "no_rights_tech"}
        )
        with self.assertRaises(UserError):
            self.job.write({"operator_id": outsider.id})

    def test_picker_without_selection_raises(self):
        """Confirming the picker with no row selected is an error."""
        line = self._make_line(1.0)
        wizard = self.env["matiamobility.ncr.rework.pick.wizard"].create(
            {"line_id": line.id}
        )
        self.assertFalse(wizard.line_ids.filtered("selected"))
        with self.assertRaises(UserError):
            wizard.action_confirm()
