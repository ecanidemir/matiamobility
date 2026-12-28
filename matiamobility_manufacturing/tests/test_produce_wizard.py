# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Controlled produce tests (TransactionCase, rollback).

Policy: no business-data counts; only module presence, validator behavior
and wizard entry guards.
"""

from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged

from ..models.mrp_production import _tekrmd_model_letter
from ..wizards.produce_wizard import _validate_tekrmd_serial, _validate_ywwnn


@tagged("post_install", "matiamobility_manufacturing")
class TestProduceWizard(TransactionCase):
    """Wizard entry and serial/lot format gates."""

    def test_00_module_installed(self):
        """Module must be installed."""
        mod = self.env["ir.module.module"].search(
            [("name", "=", "matiamobility_manufacturing")], limit=1
        )
        self.assertTrue(mod, "module record missing")
        self.assertEqual(mod.state, "installed")

    def test_01_tekrmd_valid(self):
        """A well-formed TEKRMD serial passes."""
        _validate_tekrmd_serial(self.env, "26J16B01")

    def test_02_tekrmd_invalid(self):
        """Bad month/model/day/length fail."""
        for bad in ("26M16B01", "26J16Z01", "26J32B01", "26J16B1", "264001"):
            with self.assertRaises(ValidationError, msg=bad):
                _validate_tekrmd_serial(self.env, bad)

    def test_03_ywwnn_valid(self):
        """A well-formed YYWWNN lot passes."""
        _validate_ywwnn(self.env, "264001")

    def test_04_ywwnn_invalid(self):
        """Bad week/length/letters fail."""
        for bad in ("265401", "26401", "2640011", "26J16B01"):
            with self.assertRaises(ValidationError, msg=bad):
                _validate_ywwnn(self.env, bad)

    def test_08_tekrmd_model_letter(self):
        """TEKRMD01 -> A ... TEKRMD08 -> H, anything else False."""
        self.assertEqual(_tekrmd_model_letter("TEKRMD01"), "A")
        self.assertEqual(_tekrmd_model_letter("TEKRMD08"), "H")
        self.assertFalse(_tekrmd_model_letter("TEKRMD09"))
        self.assertFalse(_tekrmd_model_letter("TEKRMD00"))
        self.assertFalse(_tekrmd_model_letter("M2C2HN06"))
        self.assertFalse(_tekrmd_model_letter(False))

    def test_09_name_create_blocked(self):
        """MO-form quick-create rejects bad names; plain create stays free."""
        prod = self.env["product.product"].create(
            {
                "name": "TEST TEKRMD02",
                "default_code": "TEKRMD02",
                "tracking": "serial",
                "is_storable": True,
            }
        )
        guarded = self.env["stock.lot"].with_context(
            matia_validate_format=True, default_product_id=prod.id
        )
        with self.assertRaises(ValidationError):
            guarded.name_create("BOZUK")
        self.assertFalse(
            self.env["stock.lot"].search(
                [("name", "=", "BOZUK"), ("product_id", "=", prod.id)]
            )
        )
        # Odoo 19 name_create needs the product (required field): pass it as
        # a default, without the MO-form flag, so the format stays free.
        lot_id, _ignore = (
            self.env["stock.lot"]
            .with_context(default_product_id=prod.id)
            .name_create("BOZUK")
        )
        self.assertTrue(lot_id)

    def test_10_clear_deletes_only_generated(self):
        """Clear deletes only button-generated lots; old lots are kept."""
        # Serial tracking: Odoo 19 allows several producing lots there, while
        # a lot-tracked order rejects more than one ("You cannot set more
        # than 1 lot"), so the old-vs-generated pair only fits serials.
        finished = self.env["product.product"].create(
            {"name": "TEST CLR FG", "tracking": "serial", "is_storable": True}
        )
        comp = self.env["product.product"].create(
            {"name": "TEST CLR COMP", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
            }
        )
        old = self.env["stock.lot"].create(
            {"name": "264201", "product_id": finished.id}
        )
        mo.action_generate_serial()
        generated = mo.matia_generated_lot_ids
        self.assertEqual(len(generated), 1)
        # A pre-existing lot joins the list (serials allow several).
        mo.write({"lot_producing_ids": [(4, old.id)]})
        self.assertIn(old, mo.lot_producing_ids)
        mo.action_clear_lot_producing_ids()
        # Clear unlinks both but deletes only the generated one.
        self.assertFalse(mo.lot_producing_ids)
        self.assertFalse(mo.matia_generated_lot_ids)
        self.assertFalse(generated.exists())
        self.assertTrue(old.exists())

    def test_12_single_wo_duration(self):
        """Single-WO order closes with the plain duration field (no table)."""
        comp = self.env["product.product"].create(
            {"name": "TEST WO COMP", "is_storable": True}
        )
        finished = self.env["product.product"].create(
            {"name": "TEST WO FG", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 2.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        wc = self.env["mrp.workcenter"].search([], limit=1)
        if not wc:
            wc = self.env["mrp.workcenter"].create({"name": "TEST WC"})
        self.env["mrp.routing.workcenter"].create(
            {
                "name": "OP10",
                "workcenter_id": wc.id,
                "bom_id": bom.id,
                "time_mode": "manual",
                "time_cycle_manual": 10.0,
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 2.0,
                "bom_id": bom.id,
            }
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 2.0
        )
        mo.action_confirm()
        # A configured warehouse may reserve manually (reservation_method
        # 'manual'), so reserve explicitly before opening the wizard.
        mo.action_assign()
        open_wos = mo.workorder_ids.filtered(
            lambda w: w.state not in ("done", "cancel")
        )
        self.assertEqual(len(open_wos), 1)
        wiz = (
            self.env["matiamobility.manufacturing.produce.wizard"]
            .with_context(default_mo_id=mo.id)
            .create({"qty_producing": 2.0})
        )
        self.assertEqual(wiz.open_wo_count, 1)
        self.assertTrue(wiz.sole_wo_id)
        wiz.sole_duration = 10.0
        res = wiz.action_confirm()
        if isinstance(res, dict) and res.get("res_model") == "mrp.production.backorder":
            backorder = self.env["mrp.production.backorder"].with_context(
                **res.get("context", {})
            ).create({})
            backorder.action_backorder()
        self.assertEqual(mo.state, "done")
        self.assertEqual(open_wos.state, "done")
        self.assertEqual(open_wos.duration, 10.0)

    def _make_tracked_mo(self, tracking, line_qty=1.0):
        """Create a confirmed MO whose component is tracked.

        @param tracking: component tracking ('lot' or 'serial').
        @param line_qty: BOM line quantity per finished unit.
        @return: (mo, comp) - the confirmed order and its component.
        """
        comp = self.env["product.product"].create(
            {
                "name": "TEST %s COMP" % tracking.upper(),
                "tracking": tracking,
                "is_storable": True,
            }
        )
        finished = self.env["product.product"].create(
            {"name": "TEST %s FG" % tracking.upper(), "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": line_qty})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
            }
        )
        mo.action_confirm()
        return mo, comp

    def _produce_wizard(self, mo, **vals):
        """Open the produce wizard for one order.

        @param mo: manufacturing order.
        @param vals: extra wizard values (e.g. manual_duration).
        @return: wizard record.
        """
        return (
            self.env["matiamobility.manufacturing.produce.wizard"]
            .with_context(default_mo_id=mo.id)
            .create(vals)
        )

    def _close_backorder(self, res):
        """Run the standard backorder wizard when the close chains it.

        @param res: action returned by wizard action_confirm.
        @return: None.
        """
        if isinstance(res, dict) and res.get("res_model") == "mrp.production.backorder":
            backorder = (
                self.env["mrp.production.backorder"]
                .with_context(**res.get("context", {}))
                .create({})
            )
            backorder.action_backorder()

    def test_13_inline_lot_pick(self):
        """Row-level lot field writes the move lines."""
        mo, comp = self._make_tracked_mo("lot", line_qty=2.0)
        lot = self.env["stock.lot"].create(
            {"name": "265101", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 2.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id})
        self.assertTrue(move.move_line_ids)
        self.assertFalse(
            move.move_line_ids.filtered(
                lambda ml: ml.product_uom_id.compare(ml.quantity, 0.0) > 0
                and not ml.lot_id
            )
        )
        # No work orders: the wizard asks for the total time.
        wiz = self._produce_wizard(mo, manual_duration=5.0)
        # The inline lot field prefills the consumed line from the move.
        self.assertEqual(wiz.consumed_line_ids.lot_id, lot)
        self._close_backorder(wiz.action_confirm())
        self.assertEqual(mo.state, "done")

    def test_14_inline_serial_pick(self):
        """Row-level serial tags split into one line per unit."""
        mo, comp = self._make_tracked_mo("serial", line_qty=2.0)
        lots = self.env["stock.lot"]
        for name in ("265102", "265103"):
            lot = self.env["stock.lot"].create(
                {"name": name, "product_id": comp.id}
            )
            self.env["stock.quant"]._update_available_quantity(
                comp, mo.location_src_id, 1.0, lot_id=lot
            )
            lots |= lot
        mo.action_assign()
        move = mo.move_raw_ids
        self.assertEqual(len(move.move_line_ids), 2)
        wiz = self._produce_wizard(mo, manual_duration=5.0)
        # One reserved serial removed: the run is short and blocks.
        spare_line = move.move_line_ids.sorted(lambda ml: ml.lot_id.name)[1]
        spare_qty = spare_line.quantity
        spare_line.quantity = 0.0
        with self.assertRaises(ValidationError):
            wiz.action_confirm()
        spare_line.quantity = spare_qty
        self._close_backorder(wiz.action_confirm())
        self.assertEqual(mo.state, "done")
        lotted = move.move_line_ids.filtered(lambda ml: ml.lot_id)
        self.assertEqual(sorted(lotted.mapped("lot_id.name")), sorted(lots.mapped("name")))

    def test_15_picked_lot_shortage(self):
        """A picked lot with less than the line need blocks with detail."""
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot_a = self.env["stock.lot"].create(
            {"name": "265104", "product_id": comp.id}
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265105", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot_a
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot_b
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot_a.id})
        # Force more on the first line than the picked lot holds.
        move.move_line_ids[0].write({"quantity": 4.0})
        # The shelf shrinks below the picked quantity (write-time guard
        # already blocks over-reserving; the wizard check stays a second
        # layer and is exercised directly).
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, -2.0, lot_id=lot_a
        )
        wiz = self._produce_wizard(mo, manual_duration=5.0)
        with self.assertRaisesRegex(
            ValidationError, "holds .* but .* is needed"
        ):
            wiz._check_form_lot_stock(mo)

    def _make_mo(self):
        """Create and confirm a simple order (no tracking, no work orders).

        @return: confirmed ``mrp.production``.
        """
        comp = self.env["product.product"].create(
            {"name": "TEST MFG COMP", "is_storable": True}
        )
        finished = self.env["product.product"].create(
            {"name": "TEST MFG FG", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 2.0,
                "bom_id": bom.id,
            }
        )
        mo.action_confirm()
        return mo

    def test_05_wizard_opens(self):
        """Produce on a ready order opens our wizard, not the standard close."""
        mo = self._make_mo()
        self.env["stock.quant"]._update_available_quantity(
            mo.move_raw_ids.product_id, mo.location_src_id, 2.0
        )
        # The produce path only opens once every component is reserved.
        mo.action_assign()
        self.assertIn(mo.state, ("confirmed", "progress", "to_close"))
        action = mo.button_mark_done()
        self.assertEqual(
            action.get("res_model"),
            "matiamobility.manufacturing.produce.wizard",
        )

    def test_11_precheck_blocks_without_stock(self):
        """No stock means no duration window (availability guard first)."""
        mo = self._make_mo()
        with self.assertRaises(ValidationError):
            mo.button_mark_done()

    def test_06_multi_guard(self):
        """Empty returns True; multi-select falls back to standard flow."""
        mo = self._make_mo()
        empty = self.env["mrp.production"].browse([])
        self.assertTrue(empty.button_mark_done())
        mo2 = self._make_mo()
        for order in (mo, mo2):
            self.env["stock.quant"]._update_available_quantity(
                order.move_raw_ids.product_id, order.location_src_id, 2.0
            )
            order.action_assign()
        res = (mo + mo2).button_mark_done()
        self.assertTrue(res is True or isinstance(res, dict))

    def test_07_partial_reservation_trim(self):
        """Partial produce keeps the still-reserved serials, drops the rest."""
        comp = self.env["product.product"].create(
            {"name": "TEST TRIM COMP", "tracking": "serial", "is_storable": True}
        )
        finished = self.env["product.product"].create(
            {"name": "TEST TRIM FG", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 5.0,
                "bom_id": bom.id,
            }
        )
        names = ["26520%d" % i for i in range(1, 6)]
        for name in names:
            lot = self.env["stock.lot"].create(
                {"name": name, "product_id": comp.id}
            )
            self.env["stock.quant"]._update_available_quantity(
                comp, mo.location_src_id, 1.0, lot_id=lot
            )
        mo.action_confirm()
        # A configured warehouse may reserve manually: assign explicitly so
        # the test does not depend on the picking type's reservation method.
        mo.action_assign()
        self.assertEqual(len(mo.move_raw_ids.move_line_ids), 5)
        wiz = (
            self.env["matiamobility.manufacturing.produce.wizard"]
            .with_context(default_mo_id=mo.id)
            .create({"qty_producing": 3.0, "manual_duration": 5.0})
        )
        line = wiz.consumed_line_ids
        self.assertEqual(len(line.lot_ids), 5)
        res = wiz.action_confirm()
        if isinstance(res, dict) and res.get("res_model") == "mrp.production.backorder":
            backorder = self.env["mrp.production.backorder"].with_context(
                **res.get("context", {})
            ).create({})
            backorder.action_backorder()
        self.assertEqual(mo.state, "done")
        used = sorted(mo.move_raw_ids.mapped("lot_ids.name"))
        self.assertEqual(used, sorted(names[:3]))

    def test_16_consume_increase_blocked(self):
        """Raising demand beyond on-hand stock is blocked; lowering passes."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, mo.location_src_id, 2.0
        )
        mo.action_confirm()
        with self.assertRaises(ValidationError):
            move.write({"product_uom_qty": 3.0})
        move.write({"product_uom_qty": 1.0})

    def test_17_zero_quantity_clears_picked(self):
        """Setting quantity to zero clears picked/manual (no hidden reserve)."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, mo.location_src_id, 2.0
        )
        mo.action_confirm()
        # ``at_confirm`` already reserved the shelf; drop that reservation so
        # the write below reserves fresh lines, then mark them picked the way
        # the Consumed column does. Core leaves plain ORM lines unpicked.
        move._do_unreserve()
        move.write({"quantity": 1.0})
        move.move_line_ids.write({"picked": True})
        self.assertTrue(move.picked)
        move.write({"quantity": 0.0})
        self.assertFalse(move.picked)
        self.assertFalse(move.manual_consumption)

    def test_18_create_zero_quantity_unpicked(self):
        """Zero-quantity MO lines are created unpicked."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        new_move = self.env["stock.move"].create(
            {
                "product_id": move.product_id.id,
                "product_uom_qty": 1.0,
                "quantity": 0.0,
                "product_uom": move.product_uom.id,
                "location_id": mo.location_src_id.id,
                "location_dest_id": mo.production_location_id.id,
                "raw_material_production_id": mo.id,
            }
        )
        self.assertFalse(new_move.picked)

    def test_19_quarantine_stock_not_available(self):
        """Stock in a sibling (quarantine) location must not read available."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        quarantine = self.env["stock.location"].create(
            {
                "name": "TEST QUARANTINE",
                "location_id": mo.location_src_id.location_id.id,
                "usage": "internal",
            }
        )
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, quarantine, 5.0
        )
        mo.action_confirm()
        self.assertEqual(mo.components_availability_state, "unavailable")
        # Prove the test is meaningful: core forecast DOES see the sibling
        # stock, while the line forecast is capped at what the move's own
        # source location can give (nothing, here).
        self.assertGreaterEqual(
            self.env["stock.quant"]._get_available_quantity(
                move.product_id, mo.location_src_id.location_id
            ),
            move.product_uom_qty,
        )
        self.assertEqual(move.forecast_availability, 0.0)

    def test_20_stocked_mo_stays_available(self):
        """A fully stocked order keeps the core available verdict."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, mo.location_src_id, 2.0
        )
        mo.action_confirm()
        mo.action_assign()
        # Non-stored availability is cached per transaction; the shelf was
        # stocked after the first compute of this record.
        mo.invalidate_recordset(["components_availability_state"])
        self.assertEqual(mo.components_availability_state, "available")

    def test_21_line_forecast_ignores_quarantine(self):
        """Line forecast is capped at free stock on the move location."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        quarantine = self.env["stock.location"].create(
            {
                "name": "TEST QUARANTINE 2",
                "location_id": mo.location_src_id.location_id.id,
                "usage": "internal",
            }
        )
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, quarantine, 5.0
        )
        mo.action_confirm()
        move.invalidate_recordset(["forecast_availability"])
        self.assertEqual(move.forecast_availability, 0.0)

    def test_22_producing_flow_quantity_allowed(self):
        """Producing-derived consumption saves without stock; inflation beyond it stays blocked."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        mo.action_confirm()
        # No stock anywhere: typing consumption with no producing qty stays blocked.
        with self.assertRaises(ValidationError):
            move.write({"quantity": 1.0})
        # Real form save: qty_producing + component lines in ONE write (core
        # _change_producing shape). Parent-first ordering makes the new
        # producing qty visible to the line guard in the same transaction.
        mo.write(
            {
                "qty_producing": 1.0,
                "move_raw_ids": [(1, move.id, {"quantity": 1.0})],
            }
        )
        self.assertEqual(move.quantity, 1.0)
        # Manual inflation beyond the producing-derived amount stays blocked,
        # in a single write too.
        with self.assertRaises(ValidationError):
            mo.write(
                {
                    "qty_producing": 1.0,
                    "move_raw_ids": [(1, move.id, {"quantity": 2.0})],
                }
            )

    def test_23_run_scaled_print_numbers(self):
        """Print math follows Quantity Producing and shelf stock."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        mo.action_confirm()
        self.assertEqual(mo._matia_run_factor(), 1.0)
        self.assertAlmostEqual(move._matia_needed_run_qty(), 2.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 0.0)
        self.assertAlmostEqual(move._matia_open_run_qty(), 2.0)
        mo.write({"qty_producing": 1.0})
        self.assertTrue(mo._matia_has_partial_run())
        self.assertAlmostEqual(mo._matia_run_factor(), 0.5)
        self.assertAlmostEqual(move._matia_needed_run_qty(), 1.0)
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 0.4
        )
        self.assertAlmostEqual(move._matia_covered_run_qty(), 0.4)
        self.assertAlmostEqual(move._matia_open_run_qty(), 0.6)
        mo.action_assign()
        self.assertAlmostEqual(move._matia_covered_run_qty(), 0.4)
        self.assertAlmostEqual(move._matia_open_run_qty(), 0.6)
        for qty in (0.0, 2.0, 5.0):
            mo.write({"qty_producing": qty})
            self.assertFalse(mo._matia_has_partial_run())
            self.assertEqual(mo._matia_run_factor(), 1.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 0.4)
        self.assertAlmostEqual(move._matia_open_run_qty(), 1.6)

    def test_24_assign_after_qp_rebuilds_found_only(self):
        """Check availability after Quantity Producing shows found amounts."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        mo.action_confirm()
        mo.write({"qty_producing": 1.0})
        move.write({"quantity": 1.0})
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": move.product_id.id,
                "product_uom_id": move.product_uom.id,
                "location_id": move.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "quantity": 1.0,
                "picked": True,
            }
        )
        move.write({"picked": True})
        mo.action_assign()
        self.assertEqual(move.quantity, 0.0)
        self.assertFalse(move.move_line_ids)
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 0.4
        )
        move.write({"quantity": 1.0})
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": move.product_id.id,
                "product_uom_id": move.product_uom.id,
                "location_id": move.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "quantity": 1.0,
                "picked": True,
            }
        )
        move.write({"picked": True})
        mo.action_assign()
        self.assertAlmostEqual(move.quantity, 0.4)
        self.assertAlmostEqual(
            sum(move.move_line_ids.mapped("quantity")), 0.4
        )
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 1.6
        )
        mo.action_assign()
        self.assertAlmostEqual(move.quantity, 1.0)
        self.assertAlmostEqual(
            sum(move.move_line_ids.mapped("quantity")), 1.0
        )
        # Assign-first flow: full reservation first, then the run caps it.
        mo.write({"qty_producing": 0.0})
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 2.0
        )
        mo.action_assign()
        self.assertAlmostEqual(move.quantity, 2.0)
        mo.write({"qty_producing": 1.0})
        mo.action_assign()
        self.assertAlmostEqual(move.quantity, 1.0)
        self.assertAlmostEqual(
            sum(move.move_line_ids.mapped("quantity")), 1.0
        )
        before = sorted(move.move_line_ids.ids)
        mo.action_assign()
        self.assertEqual(sorted(move.move_line_ids.ids), before)

    def test_26_covered_ignores_other_mo_reservation(self):
        """Another order's reservation never counts as this run's cover."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        mo.action_confirm()
        # Confirm the second order before the shelf holds anything:
        # ``at_confirm`` would otherwise reserve the whole quantity and a
        # forced partial reservation could no longer be set up.
        other = self.env["mrp.production"].create(
            {
                "product_id": mo.product_id.id,
                "product_qty": 1.0,
                "bom_id": mo.bom_id.id,
            }
        )
        other.action_confirm()
        other_move = other.move_raw_ids
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 1.0
        )
        other_move._action_assign(force_qty=0.4)
        self.assertAlmostEqual(
            sum(other_move.move_line_ids.mapped("quantity")), 0.4
        )
        mo.write({"qty_producing": 1.0})
        self.assertTrue(mo._matia_has_partial_run())
        self.assertAlmostEqual(move._matia_covered_run_qty(), 0.6)
        self.assertAlmostEqual(move._matia_open_run_qty(), 0.4)

    def test_25_partial_run_forecast_badge(self):
        """Row badge and header follow run coverage, not full demand."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        mo.action_confirm()
        mo.write({"qty_producing": 1.0})
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, move.location_id, 1.0
        )
        mo.action_assign()
        move.invalidate_recordset(["forecast_availability"])
        mo.invalidate_recordset(["components_availability_state"])
        self.assertAlmostEqual(move.forecast_availability, move.product_qty)
        self.assertEqual(mo.components_availability_state, "available")
        mo.write({"qty_producing": 0.0})
        move.invalidate_recordset(["forecast_availability"])
        mo.invalidate_recordset(["components_availability_state"])
        self.assertLess(move.forecast_availability, move.product_qty)
        self.assertEqual(mo.components_availability_state, "unavailable")

    def test_27_mo_qty_increase_scales_demand_without_stock(self):
        """Raising MO quantity scales demand even with no stock on hand."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        old_demand = move.product_uom_qty
        # No stock: direct component inflation stays blocked.
        with self.assertRaises(ValidationError):
            move.write({"product_uom_qty": old_demand + 1.0})
        # Same growth via the MO quantity is planning, not inflation.
        mo.write({"product_qty": mo.product_qty + 1.0})
        move.invalidate_recordset(["product_uom_qty"])
        # Core may scale the demand itself; otherwise a catch-up write to
        # the scaled need must be allowed without stock.
        if move.product_uom.compare(move.product_uom_qty, old_demand) <= 0:
            move.write({"product_uom_qty": old_demand + 1.0})
        self.assertGreater(move.product_uom_qty, old_demand)
        # Inflation beyond the scaled BoM need stays blocked.
        with self.assertRaises(ValidationError):
            move.write({"product_uom_qty": move.product_uom_qty + mo.product_qty + 1.0})

    def test_28_update_raw_moves_without_stock(self):
        """The Change Quantity wizard path scales demand with no stock."""
        mo = self._make_mo()
        move = mo.move_raw_ids
        old_demand = move.product_uom_qty
        # Core scales raw moves BEFORE writing the new MO quantity, so the
        # MO-scaled check alone cannot excuse it; the scaling itself is
        # planning and must not raise.
        mo._update_raw_moves(2.0)
        self.assertGreater(move.product_uom_qty, old_demand)

    def test_29_mo_qty_increase_fractional_bom_ratio(self):
        """The scale cap follows core's UP rounding on a fractional ratio.

        Regression: BOM 3 with line 1 and MO qty 4 needs UP(4/3) in the
        Product Unit precision; a HALF-UP cap was one step lower and
        rejected the need core itself writes.
        """
        comp = self.env["product.product"].create(
            {"name": "TEST SCALE COMP", "is_storable": True}
        )
        finished = self.env["product.product"].create(
            {"name": "TEST SCALE FG", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 3.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 1.0,
                "bom_id": bom.id,
            }
        )
        mo.action_confirm()
        move = mo.move_raw_ids
        mo.write({"product_qty": 4.0})
        move.invalidate_recordset(["product_uom_qty"])
        scaled = move.product_uom.round(4.0 / 3.0, "UP")
        stale = move.product_uom.round(4.0 / 3.0, "HALF-UP")
        self.assertLess(stale, scaled, "the ratio must repeat to tell UP apart")
        # No stock: the scaled need stays allowed, one precision step more
        # stays blocked.
        if move.product_uom.compare(move.product_uom_qty, scaled) < 0:
            move.write({"product_uom_qty": scaled})
        self.assertGreaterEqual(move.product_uom_qty, scaled)
        digits = self.env["decimal.precision"].precision_get("Product Unit")
        with self.assertRaises(ValidationError):
            move.write({"product_uom_qty": scaled + 10 ** -digits})

    def test_30_serial_partial_qty_without_lots_survives_set_qty(self):
        """A typed serial partial run keeps its quantity without serials.

        Planning flow (run-scaled print, availability): the typed quantity
        must survive ``set_qty_producing`` even with no lots attached.
        Serials stay mandatory at Produce time (finished preset), so this
        only frees planning. Regression: core snaps the quantity to
        ``len(lot_producing_ids)`` (0 here) whenever it differs from the
        order quantity.
        """
        mo, comp = self._make_tracked_mo("serial", line_qty=1.0)
        mo.action_confirm()
        mo.write({"product_qty": 4.0})
        mo._update_raw_moves(4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265300", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 4.0, lot_id=lot
        )
        mo.action_assign()
        mo.write({"qty_producing": 2.0})
        mo.set_qty_producing()
        self.assertEqual(mo.qty_producing, 2.0)
        move = mo.move_raw_ids
        self.assertEqual(move.quantity, 2.0)

    def test_31_stale_manual_flags_recovered_by_assign(self):
        """A deleted manual line must not block the partial-run rebuild.

        Deleting the detailed operation line leaves ``picked`` and
        ``manual_consumption`` on the move with no lines; Check
        availability must clear them and reserve again
        (WHTR/MO/26-00085, 2026-12-17).
        """
        mo = self._make_mo()
        move = mo.move_raw_ids
        self.env["stock.quant"]._update_available_quantity(
            move.product_id, mo.location_src_id, 10.0
        )
        mo.write({"qty_producing": 1.0})
        mo.set_qty_producing()
        # Simulate the deleted manual line: lines gone, flags left behind.
        move.move_line_ids.write({"picked": False})
        move.write({"picked": False})
        move._do_unreserve()
        move.write({"picked": True, "manual_consumption": True})
        self.assertFalse(move.move_line_ids)
        mo.action_assign()
        self.assertFalse(move.manual_consumption)
        self.assertTrue(move.move_line_ids)
        self.assertEqual(move.quantity, 1.0)

    def test_32_picked_lot_cover_counts_own_reservation(self):
        """A picked lot line must not count its own reservation as shortage.

        WHTR/MO/26-00085: 15 selected from a 25-unit lot was reported as
        only 10 available because the line's own reservation was
        subtracted while picked lines were excluded from the own share.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        quants = self.env["stock.quant"].search(
            [("product_id", "=", comp.id), ("lot_id", "=", lot.id)]
        )
        self.assertEqual(sum(quants.mapped("reserved_quantity")), 4.0)
        # Old code: 5 on hand - 4 held + 0 own share = 1 < 4 -> blocked.
        self._produce_wizard(mo)._check_form_lot_stock(mo)

    def test_33_lot_guard_allows_planning_quantities(self):
        """Partial-run planning quantities pass the lot guard.

        Regression (WHTR/MO/26-00082): Quantity Producing rewrites
        lot-less plan lines on a lot-tracked component, and the lot
        guard blocked that rewrite, so the quantity could not be
        lowered at all. Planning writes must pass — both the direct
        ``set_qty_producing`` path and the MO form save, which writes
        ``qty_producing`` and the component lines in a single
        ``write`` (core ``write`` never routes through
        ``_set_qty_producing``). A component write without
        ``qty_producing`` in the same call stays blocked by the lot
        guard. Check availability afterwards drops the placeholders
        and reserves the found lot stock, while Produce still gates
        lots.
        """
        comp = self.env["product.product"].create(
            {
                "name": "TEST LOTGUARD COMP",
                "tracking": "lot",
                "is_storable": True,
            }
        )
        finished = self.env["product.product"].create(
            {"name": "TEST LOTGUARD FG", "is_storable": True}
        )
        bom = self.env["mrp.bom"].create(
            {
                "product_tmpl_id": finished.product_tmpl_id.id,
                "product_qty": 1.0,
                "bom_line_ids": [
                    (0, 0, {"product_id": comp.id, "product_qty": 1.0})
                ],
            }
        )
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": 4.0,
                "bom_id": bom.id,
            }
        )
        mo.action_confirm()
        lot = self.env["stock.lot"].create(
            {"name": "265330", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 1.0, lot_id=lot
        )
        # Explicit assign: a configured warehouse may reserve manually.
        mo.action_assign()
        move = mo.move_raw_ids
        self.assertAlmostEqual(move.quantity, 1.0)
        # Form save: Quantity Producing and the component quantity in
        # one write (core ``write`` bypasses ``_set_qty_producing``).
        mo.write(
            {
                "qty_producing": 2.0,
                "move_raw_ids": [(1, move.id, {"quantity": 2.0})],
            }
        )
        self.assertEqual(mo.qty_producing, 2.0)
        self.assertAlmostEqual(move.quantity, 2.0)
        self.assertTrue(
            move.move_line_ids.filtered(
                lambda ml: not ml.lot_id
                and ml.product_uom_id.compare(ml.quantity, 0.0) > 0
            )
        )
        # Form-save decrease mirrors the blocked 22 -> 14 change.
        mo.write(
            {
                "qty_producing": 1.0,
                "move_raw_ids": [(1, move.id, {"quantity": 1.0})],
            }
        )
        self.assertEqual(mo.qty_producing, 1.0)
        self.assertAlmostEqual(move.quantity, 1.0)
        # Isolated negative: bump the field only, then write the
        # component quantity without ``qty_producing`` in the same
        # call — the lot guard must still block it (quantity 2 is
        # within the producing-derived amount, so only the lot
        # guard can raise here).
        mo.write({"qty_producing": 2.0})
        self.assertAlmostEqual(move.quantity, 1.0)
        with self.assertRaises(ValidationError) as cm:
            mo.write({"move_raw_ids": [(1, move.id, {"quantity": 2.0})]})
        self.assertIn("Lot/Serial", str(cm.exception))
        # Refresh after the failed write before continuing.
        mo.invalidate_recordset()
        move.invalidate_recordset()
        move = mo.move_raw_ids
        # Restore through the direct ``set_qty_producing`` path.
        mo.set_qty_producing()
        self.assertEqual(mo.qty_producing, 2.0)
        self.assertAlmostEqual(move.quantity, 2.0)
        self.assertTrue(
            move.move_line_ids.filtered(
                lambda ml: not ml.lot_id
                and ml.product_uom_id.compare(ml.quantity, 0.0) > 0
            )
        )
        # Check availability rebuilds the mixed move.
        mo.action_assign()
        self.assertFalse(
            move.move_line_ids.filtered(
                lambda ml: not ml.lot_id
                and ml.product_uom_id.compare(ml.quantity, 0.0) > 0
            )
        )
        self.assertTrue(move.move_line_ids)
        self.assertTrue(
            all(line.lot_id == lot for line in move.move_line_ids)
        )
        self.assertAlmostEqual(move.quantity, 1.0)
        self.assertAlmostEqual(move._matia_needed_run_qty(), 2.0)
        self.assertAlmostEqual(move._matia_open_run_qty(), 1.0)

    def test_34_picked_availability_credits_picked_share(self):
        """Picked lot lines must not falsely shortage the product gate.

        Regression (WHTR/MO/26-00049-002): the run's own 14 picked
        units were excluded from the own share while their
        reservation was subtracted from free stock, so usable read
        12 against a need of 14. Mirrors the test_32 setup at the
        product level: 5 on hand, 4 held by this run, need 4.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        quants = self.env["stock.quant"].search(
            [("product_id", "=", comp.id), ("lot_id", "=", lot.id)]
        )
        self.assertEqual(sum(quants.mapped("reserved_quantity")), 4.0)
        # Old code: free 1 + own unpicked share 0 = 1 < need 4 -> raised.
        self._produce_wizard(mo)._check_availability(mo, 1.0)
        # Inflation beyond held creates no credit. reserved_quantity
        # is core-computed from move lines (CI runs 51789214721,
        # 51789915292, 51790448912: inflating the lotA line syncs
        # held 4 -> 10, a direct SQL restore is overwritten on
        # recompute, and a same-location lotB line makes core
        # reserve a quant for lotB too), so divergence must come
        # from scope: the gates search quants child_of the move
        # source location, while the own-share loops sum ALL move
        # lines. Put the extra picked line at an out-of-scope
        # production location: own share without held reservation
        # in source scope, exactly the picked plan line with no
        # reservation behind it in scope that min(own, held)
        # guards. Created under the planning-write bypass, as in
        # real planning writes (the lot guard would otherwise
        # block it).
        oos_loc = self.env["stock.location"].search(
            [("usage", "=", "production")], limit=1
        )
        if not oos_loc:
            for cand in self.env["stock.location"].search(
                [("usage", "=", "internal")], limit=50
            ):
                if not (cand.parent_path or "").startswith(
                    move.location_id.parent_path or ""
                ):
                    oos_loc = cand
                    break
        self.assertTrue(oos_loc)
        self.assertFalse(
            (oos_loc.parent_path or "").startswith(
                move.location_id.parent_path or "\0"
            )
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265210", "product_id": comp.id}
        )
        self.env["stock.move.line"].with_context(
            matia_allow_lotless_planning=True
        ).create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 6.0,
                "lot_id": lot_b.id,
                "picked": True,
                "location_id": oos_loc.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        scope_quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", comp.id),
                ("location_id", "child_of", move.location_id.id),
            ]
        )
        self.assertEqual(
            sum(scope_quants.mapped("reserved_quantity")), 4.0
        )
        # own_all = 4 + 6 = 10, held(scope) = 4, free(scope) = 1:
        # capped usable = 1 + min(10, 4) = 5 < need 8; uncapped
        # 11 would pass.
        with self.assertRaises(ValidationError):
            self._produce_wizard(mo)._check_availability(mo, 2.0)

    def test_35_snapshot_and_consumed_gate_credit_picked_share(self):
        """Snapshot and consumed-lot gate credit picked form lines.

        The snapshot is taken before ``set_qty_producing`` rewrites
        the lines, so picked form selections must enter it; the
        consumed gate then credits them capped at the held
        reservation, and inflation beyond held stays blocked.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        wiz = self._produce_wizard(mo)
        snap = wiz._snapshot_reserved_lots(mo)
        self.assertEqual(snap[move.id][lot.id], 4.0)
        # Fallback (no snapshot passed): picked-inclusive share,
        # capped at held (4), covers the need of 4.
        wiz._check_consumed_lot_availability(move, lot, need=4.0)
        # Snapshot-branch cap (reserved passed): inflation beyond
        # held (4) creates no credit: free 1 + min(10, held 4) = 5
        # < need 10 still blocks.
        with self.assertRaises(ValidationError):
            wiz._check_consumed_lot_availability(
                move, lot, need=10.0, reserved=10.0
            )
        # Fallback-branch cap (no reserved passed): model manual
        # inflation honestly. reserved_quantity is core-computed
        # from move lines (CI runs 51789214721, 51789915292,
        # 51790448912: inflating the lotA line syncs held 4 -> 10,
        # a direct SQL restore is overwritten on recompute, and a
        # same-location lotB line makes core reserve a quant for
        # lotB too), so divergence must come from scope: the gate
        # searches quants child_of the move source location,
        # while the own-share loop sums ALL move lines. Put the
        # extra picked line at an out-of-scope production
        # location: own share for lotB without held reservation
        # in source scope, exactly the picked plan line with no
        # reservation behind it in scope that min(own, held)
        # guards. Created under the planning-write bypass.
        oos_loc = self.env["stock.location"].search(
            [("usage", "=", "production")], limit=1
        )
        if not oos_loc:
            for cand in self.env["stock.location"].search(
                [("usage", "=", "internal")], limit=50
            ):
                if not (cand.parent_path or "").startswith(
                    move.location_id.parent_path or ""
                ):
                    oos_loc = cand
                    break
        self.assertTrue(oos_loc)
        self.assertFalse(
            (oos_loc.parent_path or "").startswith(
                move.location_id.parent_path or "\0"
            )
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265210", "product_id": comp.id}
        )
        self.env["stock.move.line"].with_context(
            matia_allow_lotless_planning=True
        ).create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 6.0,
                "lot_id": lot_b.id,
                "picked": True,
                "location_id": oos_loc.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        scope_quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", comp.id),
                ("location_id", "child_of", move.location_id.id),
            ]
        )
        self.assertEqual(
            sum(scope_quants.mapped("reserved_quantity")), 4.0
        )
        # lotB quants in source scope: none (held 0), capped
        # usable = 0 + min(own 6, held 0) = 0 < need 4; uncapped
        # would read 6 and wrongly pass.
        with self.assertRaises(ValidationError):
            wiz._check_consumed_lot_availability(move, lot_b, need=4.0)

    def test_36_picked_display_cover_partial_run(self):
        """Picked own reservation covers the run need on the display.

        Display regression (WHTR/MO/26-00049-002): partial run need 2,
        free shelf 1 plus this run's 4 picked and held units; covered
        must read the full need (2) with nothing open, so the row
        forecast grants full availability and the header stays
        available. The old display helper excluded picked lines:
        covered read 1 and open read 1.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        # A plain Quantity Producing write leaves the picked lines
        # untouched (cf. test_33) and only scales the run need; the
        # picked state is asserted so that assumption stays locked.
        mo.write({"qty_producing": 0.5})
        self.assertTrue(move.move_line_ids)
        self.assertTrue(all(line.picked for line in move.move_line_ids))
        self.assertAlmostEqual(
            sum(move.move_line_ids.mapped("quantity")), 4.0
        )
        self.assertTrue(mo._matia_has_partial_run())
        self.assertAlmostEqual(move._matia_needed_run_qty(), 2.0)
        self.assertAlmostEqual(move._matia_shelf_free_qty(), 1.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 2.0)
        self.assertAlmostEqual(move._matia_open_run_qty(), 0.0)
        move.invalidate_recordset(["forecast_availability"])
        mo.invalidate_recordset(["components_availability_state"])
        self.assertAlmostEqual(move.forecast_availability, move.product_qty)
        self.assertEqual(mo.components_availability_state, "available")

    def test_37_picked_display_inflation_capped_at_held(self):
        """Picked inflation beyond the held reservation adds no cover.

        Same out-of-scope divergence as test_34/test_35: the gates
        search quants child_of the move source location while the
        own-share loop sums ALL move lines, so an extra picked line
        at a production location is own share without held
        reservation in scope. The display credit must stay capped at
        the held 4 and never at the inflated own sum of 10.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=4.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 5.0, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        # The non-partial header branch credits the picked own share:
        # free 1 plus picked-held 4 covers the full need 4, so the
        # header stays available. The old unpicked-only own share
        # would read free 1 < need 4 and downgrade to unavailable.
        mo.invalidate_recordset(["components_availability_state"])
        self.assertEqual(mo.components_availability_state, "available")
        oos_loc = self.env["stock.location"].search(
            [("usage", "=", "production")], limit=1
        )
        if not oos_loc:
            for cand in self.env["stock.location"].search(
                [("usage", "=", "internal")], limit=50
            ):
                if not (cand.parent_path or "").startswith(
                    move.location_id.parent_path or ""
                ):
                    oos_loc = cand
                    break
        self.assertTrue(oos_loc)
        self.assertFalse(
            (oos_loc.parent_path or "").startswith(
                move.location_id.parent_path or "\0"
            )
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265210", "product_id": comp.id}
        )
        self.env["stock.move.line"].with_context(
            matia_allow_lotless_planning=True
        ).create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 6.0,
                "lot_id": lot_b.id,
                "picked": True,
                "location_id": oos_loc.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        scope_quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", comp.id),
                ("location_id", "child_of", move.location_id.id),
            ]
        )
        self.assertEqual(
            sum(scope_quants.mapped("reserved_quantity")), 4.0
        )
        # Own picked sum is 10 (4 held + 6 out of scope); the display
        # credit stays capped at the held reservation in scope.
        self.assertAlmostEqual(move._matia_own_held_qty(), 4.0)
        # Free 1 in scope plus the capped credit 4 covers the full
        # demand 4, exactly as without the inflation line.
        self.assertAlmostEqual(move._matia_covered_run_qty(), 4.0)

    def _make_partial_exp_date_case(self, shelf_qty):
        """Partial-run MO whose full demand needs a future receipt.

        BOM line 10, MO qty 1, Quantity Producing 0.5 -> run need 5.
        Shelf stock (``shelf_qty`` on hand, assigned then picked)
        decides cover; a confirmed future incoming move of 10 (supplier
        -> source, +30d) covers the full-demand shortage so core sets
        ``forecast_expected_date`` on the raw move, like prod
        WHTR/MO/26-00049-002 (demand 62, shelf 26, incoming scheduled).
        The MO ``date_start`` is set the day after the receipt date so
        core yields 'expected' (latest forecast date not after
        ``date_start``), not 'late', matching the prod relation.

        @param shelf_qty: on-hand quantity of the lot component.
        @return: (mo, move) - the partial-run order and its raw move.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=10.0)
        lot = self.env["stock.lot"].create(
            {"name": "265200", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, shelf_qty, lot_id=lot
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"lot_id": lot.id, "picked": True})
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        self.assertTrue(supplier)
        future = fields.Datetime.now() + timedelta(days=30)
        incoming = self.env["stock.move"].create(
            {
                "product_id": comp.id,
                "product_uom_qty": 10.0,
                "product_uom": comp.uom_id.id,
                "location_id": supplier.id,
                "location_dest_id": move.location_id.id,
                "date": future,
                "date_deadline": future,
            }
        )
        incoming._action_confirm()
        self.assertIn(incoming.state, ("confirmed", "waiting", "partially_available", "assigned"))
        mo.write({"date_start": future + timedelta(days=1)})
        mo.write({"qty_producing": 0.5})
        self.assertTrue(mo._matia_has_partial_run())
        return mo, move

    def test_38_partial_covered_clears_expected_date(self):
        """Covered partial run clears the core expected date and header.

        Shelf 6 picked/held covers the run need 5, so the partial
        grant must also drop core's forecast_expected_date (set from
        the future receipt): the row shows Available, not the Exp
        date pill, and with the date cleared core's header recompute
        yields available. This end state does not claim the explicit
        mrp_production expected->available upgrade branch itself is
        exercised here; that branch is a safeguard for core still
        yielding 'expected' under different compute ordering. The
        not-covered twin (test_39) proves core sets the date in
        this setup, so this clearing is not vacuous.
        """
        mo, move = self._make_partial_exp_date_case(6.0)
        self.assertAlmostEqual(move._matia_needed_run_qty(), 5.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 5.0)
        move.invalidate_recordset(
            ["forecast_availability", "forecast_expected_date"]
        )
        mo.invalidate_recordset(
            ["components_availability_state", "components_availability"]
        )
        self.assertFalse(move.forecast_expected_date)
        self.assertAlmostEqual(move.forecast_availability, move.product_qty)
        self.assertEqual(mo.components_availability_state, "available")
        self.assertEqual(mo.components_availability, self.env._("Available"))

    def test_39_partial_not_covered_keeps_expected_date(self):
        """Uncovered partial run keeps core's expected date and header.

        Same setup as test_38 but shelf 3 picked/held covers only 3
        of the run need 5: no grant, no date clearing, and the header
        stays at core's 'expected' (MO date_start is after the latest
        forecast date, so core yields 'expected', not 'late').
        """
        mo, move = self._make_partial_exp_date_case(3.0)
        self.assertAlmostEqual(move._matia_needed_run_qty(), 5.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 3.0)
        move.invalidate_recordset(
            ["forecast_availability", "forecast_expected_date"]
        )
        mo.invalidate_recordset(
            ["components_availability_state", "components_availability"]
        )
        self.assertTrue(move.forecast_expected_date)
        # Core forecast_availability counts future incoming (10.0 here), so it is not the not-covered signal; run cover is.
        self.assertLess(move._matia_covered_run_qty(), move._matia_needed_run_qty())
        self.assertEqual(mo.components_availability_state, "expected")

    def _make_picked_lot_topup_case(self, shelf_qty):
        """Picked lot line of 14 on lot A with run need 14 (prod 14 case).

        BOM line 20 with MO quantity 1 gives demand 20; assigning first
        reserves from lot A's shelf stock, then the single line is
        written back to a picked 14 (its reservation follows the line
        quantity in Odoo 19) and Quantity Producing 0.7 sets the run
        need to 14, leaving the picked selection untouched.

        @param shelf_qty: on-hand quantity of lot A at the source.
        @return: (mo, comp, move, lot_a) - the order, component, raw
            move and picked lot.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=20.0)
        lot_a = self.env["stock.lot"].create(
            {"name": "265410", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, shelf_qty, lot_id=lot_a
        )
        mo.action_assign()
        move = mo.move_raw_ids
        self.assertEqual(len(move.move_line_ids), 1)
        move.move_line_ids.write(
            {"lot_id": lot_a.id, "picked": True, "quantity": 14.0}
        )
        move.write({"picked": True})
        mo.write({"qty_producing": 0.7})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 14.0)
        self.assertAlmostEqual(move._matia_own_held_qty(), 14.0)
        return mo, comp, move, lot_a

    def _lot_reserved_qty(self, comp, lot):
        """Reserved quantity of one lot, in the product UoM.

        @param comp: tracked component product.
        @param lot: ``stock.lot`` to sum reservations for.
        @return: reserved quantity as float.
        """
        quants = self.env["stock.quant"].search(
            [("product_id", "=", comp.id), ("lot_id", "=", lot.id)]
        )
        return sum(quants.mapped("reserved_quantity"))

    def test_40_picked_lot_topup_on_run_growth(self):
        """Run growth tops up picked lot lines from the same lot's free stock.

        Prod regression (WHTR/MO/26-00049-002 after 14 -> 18): pure-lot
        picked lines stayed at 14 while unpicked moves rebuilt to the
        new need, even though the same lots held free stock. Growing
        Quantity Producing 0.7 -> 0.9 (need 14 -> 18) and pressing
        Check availability must increase the existing picked line to
        18 with the quant reservation following, selections preserved,
        and a second press must change nothing.
        """
        mo, comp, move, lot_a = self._make_picked_lot_topup_case(30.0)
        # Line ids captured BEFORE the first press: the top-up must
        # increase the existing line, never drop/recreate it.
        line_ids = move.move_line_ids.ids
        self.assertEqual(len(line_ids), 1)
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.ids, line_ids)
        self.assertEqual(lines.lot_id, lot_a)
        self.assertTrue(lines.picked)
        self.assertAlmostEqual(lines.quantity, 18.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 18.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 18.0)
        # Idempotent: shortage is now zero, a second press writes nothing.
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines.ids, line_ids)
        self.assertAlmostEqual(lines.quantity, 18.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 18.0)

    def test_41_picked_lot_topup_extends_to_unselected_lot(self):
        """Selected-lot free zero: phase 2 pulls the shortage from lot B.

        User decision 2026-12-25 supersedes the earlier no-pull
        acceptance: preserve the picked selection (lot A line stays
        14, picked), but a grown run must not stay short while the
        shelf holds other lots. Lot A holds exactly the picked 14
        (free 0); lot B holds 20 unselected. Growing the need 14 ->
        18 must create a new unpicked lot-B line of 4 at the source
        with B reserved growing to 4, and a second press must add
        nothing.
        """
        mo, comp, move, lot_a = self._make_picked_lot_topup_case(14.0)
        lot_b = self.env["stock.lot"].create(
            {"name": "265411", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 20.0, lot_id=lot_b
        )
        a_line_id = move.move_line_ids.id
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(len(lines), 2)
        line_a = lines.filtered(lambda ml: ml.id == a_line_id)
        self.assertEqual(line_a.lot_id, lot_a)
        self.assertTrue(line_a.picked)
        self.assertAlmostEqual(line_a.quantity, 14.0)
        line_b = lines.filtered(lambda ml: ml.lot_id == lot_b)
        self.assertEqual(len(line_b), 1)
        self.assertFalse(line_b.picked)
        self.assertAlmostEqual(line_b.quantity, 4.0)
        self.assertEqual(line_b.location_id, mo.location_src_id)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 14.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_b), 4.0)
        # Idempotent: shortage is now zero, a second press adds nothing.
        line_ids_after_first = lines.ids
        mo.action_assign()
        lines_after = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines_after.ids, line_ids_after_first)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_b), 4.0)

    def test_42_picked_lot_topup_noop_when_covered(self):
        """Equal run need leaves picked lot lines untouched.

        Own held 14 already covers the need 14 (Quantity Producing
        0.7), so Check availability writes nothing: same line, same
        quantity, same reservation.
        """
        mo, comp, move, lot_a = self._make_picked_lot_topup_case(30.0)
        lines_before = move.move_line_ids
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines.ids, lines_before.ids)
        self.assertAlmostEqual(lines.quantity, 14.0)
        self.assertTrue(lines.picked)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 14.0)

    def test_43_picked_lot_topup_spills_in_line_order(self):
        """Two picked lots: shortage spills to the second lot in line order.

        Prod shape scaled (Rubber 2+12): picked lines A=2 then B=12
        (total 14); lot A holds only 4 on hand (free 2), lot B holds
        30. Growing the need 14 -> 18 must cap A at its free 2
        (2 -> 4), spill the remaining 2 to B (12 -> 14), keep both
        line ids captured before the press, and land reservations at
        A=4 / B=14.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=20.0)
        lot_a = self.env["stock.lot"].create(
            {"name": "265412", "product_id": comp.id}
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265413", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 4.0, lot_id=lot_a
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 30.0, lot_id=lot_b
        )
        mo.action_assign()
        move = mo.move_raw_ids
        self.assertTrue(move.move_line_ids)
        # The assign above reserves shelf stock in quant order and can
        # leave extra lines (e.g. a lot-B line for the balance) that are
        # NOT part of the prod pure-lot shape. Clear every assigned
        # line, then rebuild exactly the two picked lines below.
        move.move_line_ids.write({"picked": False})
        move.write({"picked": False, "manual_consumption": False})
        move._do_unreserve()
        move.move_line_ids.unlink()
        # First picked line A=2 (reservation follows the write).
        first_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 2.0,
                "lot_id": lot_a.id,
                "picked": True,
                "location_id": mo.location_src_id.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        first_line.write({"quantity": 2.0})
        # Second picked line B=12 at the source; write it back so its
        # reservation is on the quant before the press.
        second_line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 12.0,
                "lot_id": lot_b.id,
                "picked": True,
                "location_id": mo.location_src_id.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        second_line.write({"quantity": 12.0})
        move.write({"picked": True})
        mo.write({"qty_producing": 0.7})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 14.0)
        lines_before = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        # Precondition: exactly the two picked lot lines, nothing else.
        self.assertEqual(len(lines_before), 2)
        self.assertTrue(all(line.picked for line in lines_before))
        self.assertEqual(
            {line.lot_id.id for line in lines_before}, {lot_a.id, lot_b.id}
        )
        line_ids_before = lines_before.ids
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines.ids, line_ids_before)
        by_lot = {line.lot_id.id: line for line in lines}
        self.assertAlmostEqual(by_lot[lot_a.id].quantity, 4.0)
        self.assertAlmostEqual(by_lot[lot_b.id].quantity, 14.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 4.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_b), 14.0)

    def test_44_picked_lot_topup_location_scoped(self):
        """Sibling-sublocation free stock is never credited to the line.

        The picked line sits at sublocation A and lot A's free stock
        exists only at sibling sublocation B (both under the move
        source). Growing the need must produce no new lines and no
        quantity/reservation change across two presses.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=20.0)
        sub_a = self.env["stock.location"].create(
            {
                "name": "TEST TOPUP SUB A",
                "location_id": mo.location_src_id.id,
                "usage": "internal",
            }
        )
        sub_b = self.env["stock.location"].create(
            {
                "name": "TEST TOPUP SUB B",
                "location_id": mo.location_src_id.id,
                "usage": "internal",
            }
        )
        lot_a = self.env["stock.lot"].create(
            {"name": "265414", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, sub_a, 14.0, lot_id=lot_a
        )
        mo.action_assign()
        move = mo.move_raw_ids
        self.assertEqual(len(move.move_line_ids), 1)
        line = move.move_line_ids
        self.assertEqual(line.location_id, sub_a)
        line.write(
            {"lot_id": lot_a.id, "picked": True, "quantity": 14.0}
        )
        move.write({"picked": True})
        mo.write({"qty_producing": 0.7})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 14.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 14.0)
        # Same-lot free stock appears only at the sibling sublocation.
        self.env["stock.quant"]._update_available_quantity(
            comp, sub_b, 30.0, lot_id=lot_a
        )
        line_id_before = line.id
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.action_assign()
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines.ids, [line_id_before])
        self.assertAlmostEqual(lines.quantity, 14.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 14.0)

    def test_45_picked_lot_topup_down_rounding_line_uom(self):
        """Larger line UoM allocates with DOWN rounding, never overshooting.

        Picked line is 1 dozen (12 Units) on a 32-Unit lot (free 20);
        the grown need is 36 (shortage 24). The expected allocation
        is computed in-test with the same DOWN conversion the code
        must use, whatever grid the dozen UoM carries: on a 0.01
        grid DOWN grants 1.66 dozen (19.92u) while HALF-UP would
        grant 1.67 dozen (20.04u), overshooting the free 20. The
        dozen ``rounding`` field is computed (readonly, store=False)
        in Odoo 19, so it cannot be set at create/write; it is read
        as-is instead of preconditioned.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=40.0)
        try:
            dozen = self.env.ref("uom.product_uom_dozen")
        except ValueError:
            dozen = self.env["uom.uom"].create(
                {
                    "name": "TEST TOPUP DOZEN",
                    "relative_factor": 12.0,
                    "relative_uom_id": comp.uom_id.id,
                }
            )
        lot_a = self.env["stock.lot"].create(
            {"name": "265415", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 32.0, lot_id=lot_a
        )
        mo.action_assign()
        move = mo.move_raw_ids
        # Clear the assigned reservation, then rebuild the picked line
        # directly in the larger line UoM (1 dozen = 12 Units).
        move.move_line_ids.write({"picked": False})
        move.write({"picked": False, "manual_consumption": False})
        move._do_unreserve()
        move.move_line_ids.unlink()
        line = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": dozen.id,
                "quantity": 2.0,
                "lot_id": lot_a.id,
                "picked": True,
                "location_id": mo.location_src_id.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        # Write 2 -> 1 dozen so the reservation syncs to 12 Units.
        line.write({"quantity": 1.0})
        move.write({"picked": True})
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 12.0)
        mo.write({"qty_producing": 0.45})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 36.0)
        # Expected allocation via the code's DOWN conversion, on
        # whatever rounding grid this dozen actually carries.
        shortage_qty = (
            move._matia_needed_run_qty() - move._matia_own_held_qty()
        )
        self.assertAlmostEqual(shortage_qty, 24.0)
        free_qty = move._matia_shelf_free_qty()
        self.assertAlmostEqual(free_qty, 20.0)
        expected_alloc_dozen = comp.uom_id._compute_quantity(
            min(shortage_qty, free_qty), dozen, rounding_method="DOWN"
        )
        expected_delta_product = dozen._compute_quantity(
            expected_alloc_dozen,
            comp.uom_id,
            rounding_method="HALF-UP",
        )
        line_id_before = line.id
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines.ids, [line_id_before])
        self.assertAlmostEqual(lines.quantity, 1.0 + expected_alloc_dozen)
        reserved_after = self._lot_reserved_qty(comp, lot_a)
        reserved_delta = reserved_after - 12.0
        self.assertAlmostEqual(reserved_delta, expected_delta_product)
        # No overshoot: reserved delta never exceeds the free 20 or
        # the shortage 24 (in product Units).
        self.assertLessEqual(reserved_delta, 20.0)
        self.assertLessEqual(reserved_delta, 24.0)

    def test_46_picked_lot_topup_phase1_partial_then_phase2(self):
        """Selected lot partially covers; the remainder comes from lot B.

        Picked line A=14 on a 16-Unit lot A (free 2); lot B (30) was
        never selected. Growing the need 14 -> 18 (shortage 4) must
        top up A by its free 2 (14 -> 16, same line, still picked),
        then phase 2 creates a new unpicked B line of 2, landing
        reserved A=16 / B=2 with covered == need.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=20.0)
        lot_a = self.env["stock.lot"].create(
            {"name": "265416", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 16.0, lot_id=lot_a
        )
        mo.action_assign()
        move = mo.move_raw_ids
        # Clear the assigned lines, then rebuild the single picked
        # A=14 line (the prod picked shape before the run grows).
        move.move_line_ids.write({"picked": False})
        move.write({"picked": False, "manual_consumption": False})
        move._do_unreserve()
        move.move_line_ids.unlink()
        line_a = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 14.0,
                "lot_id": lot_a.id,
                "picked": True,
                "location_id": mo.location_src_id.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        line_a.write({"quantity": 14.0})
        move.write({"picked": True})
        lot_b = self.env["stock.lot"].create(
            {"name": "265417", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 30.0, lot_id=lot_b
        )
        mo.write({"qty_producing": 0.7})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 14.0)
        self.assertAlmostEqual(move._matia_own_held_qty(), 14.0)
        line_a_id = line_a.id
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 18.0)
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(len(lines), 2)
        kept_a = lines.filtered(lambda ml: ml.id == line_a_id)
        self.assertEqual(kept_a.lot_id, lot_a)
        self.assertTrue(kept_a.picked)
        self.assertAlmostEqual(kept_a.quantity, 16.0)
        line_b = lines.filtered(lambda ml: ml.lot_id == lot_b)
        self.assertEqual(len(line_b), 1)
        self.assertFalse(line_b.picked)
        self.assertAlmostEqual(line_b.quantity, 2.0)
        self.assertEqual(line_b.location_id, mo.location_src_id)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 16.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_b), 2.0)
        self.assertAlmostEqual(move._matia_covered_run_qty(), 18.0)

    def test_47_picked_lot_topup_phase2_nets_over_reserved_quant(self):
        """Phase-2 group free nets an over-reserved sibling quant.

        Unselected lot B at the source has two quants differing by
        owner: an owned quant with quantity 4 reserved 10 by another
        move's lot line (free -6) and an unowned quant with quantity
        10 reserved 0 (free 10). Net group free is therefore
        (4-10)+10 = 4, not the gross-positive 10. Selected lot A
        (16 on hand, picked 14, free 2) covers only part of the
        grown shortage, so phase 2 must cap its B line at the net
        4: total reserved at lot B then equals its 14 on hand, the
        remainder stays open, and a second press adds no B line.
        """
        mo, comp = self._make_tracked_mo("lot", line_qty=30.0)
        lot_a = self.env["stock.lot"].create(
            {"name": "265418", "product_id": comp.id}
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "265419", "product_id": comp.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 16.0, lot_id=lot_a
        )
        mo.action_assign()
        move = mo.move_raw_ids
        move.move_line_ids.write({"picked": False})
        move.write({"picked": False, "manual_consumption": False})
        move._do_unreserve()
        move.move_line_ids.unlink()
        line_a = self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "product_id": comp.id,
                "product_uom_id": move.product_uom.id,
                "quantity": 14.0,
                "lot_id": lot_a.id,
                "picked": True,
                "location_id": mo.location_src_id.id,
                "location_dest_id": move.location_dest_id.id,
                "company_id": move.company_id.id,
            }
        )
        line_a.write({"quantity": 14.0})
        move.write({"picked": True})
        self.assertAlmostEqual(move._matia_own_held_qty(), 14.0)
        # Lot B: owned quant 4 over-reserved to 10 by another move,
        # plus an unowned free quant of 10 at the same location.
        owner = self.env["res.partner"].create(
            {"name": "TEST TOPUP OWNER"}
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 4.0, lot_id=lot_b, owner_id=owner
        )
        self.env["stock.quant"]._update_available_quantity(
            comp, mo.location_src_id, 10.0, lot_id=lot_b
        )
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        self.assertTrue(supplier)
        other_move = self.env["stock.move"].create(
            {
                "product_id": comp.id,
                "product_uom_qty": 10.0,
                "product_uom": comp.uom_id.id,
                "location_id": supplier.id,
                "location_dest_id": mo.location_src_id.id,
            }
        )
        other_move._action_confirm()
        other_line = (
            self.env["stock.move.line"]
            .with_context(matia_allow_lotless_planning=True)
            .create(
                {
                    "move_id": other_move.id,
                    "product_id": comp.id,
                    "product_uom_id": comp.uom_id.id,
                    "quantity": 10.0,
                    "lot_id": lot_b.id,
                    "picked": False,
                    "owner_id": owner.id,
                    "location_id": mo.location_src_id.id,
                    "location_dest_id": move.location_dest_id.id,
                    "company_id": move.company_id.id,
                }
            )
        )
        other_line.with_context(
            matia_allow_lotless_planning=True
        ).write({"quantity": 10.0})
        owner_quants = self.env["stock.quant"].search(
            [
                ("product_id", "=", comp.id),
                ("lot_id", "=", lot_b.id),
                ("owner_id", "=", owner.id),
            ]
        )
        self.assertAlmostEqual(sum(owner_quants.mapped("quantity")), 4.0)
        self.assertAlmostEqual(
            sum(owner_quants.mapped("reserved_quantity")), 10.0
        )
        lot_b_quants = self.env["stock.quant"].search(
            [("product_id", "=", comp.id), ("lot_id", "=", lot_b.id)]
        )
        self.assertAlmostEqual(sum(lot_b_quants.mapped("quantity")), 14.0)
        # Need 27 (0.9 of 30): phase 1 takes A's free 2, phase 2 must
        # cap B at the net free 4, leaving 7 open.
        line_a_id = line_a.id
        mo.write({"qty_producing": 0.9})
        self.assertAlmostEqual(move._matia_needed_run_qty(), 27.0)
        mo.action_assign()
        lines = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(len(lines), 2)
        kept_a = lines.filtered(lambda ml: ml.id == line_a_id)
        self.assertTrue(kept_a.picked)
        self.assertAlmostEqual(kept_a.quantity, 16.0)
        line_b = lines.filtered(lambda ml: ml.lot_id == lot_b)
        self.assertEqual(len(line_b), 1)
        self.assertFalse(line_b.picked)
        self.assertAlmostEqual(line_b.quantity, 4.0)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_a), 16.0)
        reserved_b = self._lot_reserved_qty(comp, lot_b)
        self.assertAlmostEqual(reserved_b, 14.0)
        self.assertLessEqual(reserved_b, 14.0)
        # Second press: B net free is now 0, no second B line appears.
        line_ids_after_first = lines.ids
        mo.action_assign()
        lines_after = move.move_line_ids.filtered(
            lambda ml: ml.state not in ("done", "cancel")
        )
        self.assertEqual(lines_after.ids, line_ids_after_first)
        self.assertAlmostEqual(self._lot_reserved_qty(comp, lot_b), 14.0)
