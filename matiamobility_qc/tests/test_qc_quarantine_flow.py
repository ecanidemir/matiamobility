# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Receipt quarantine flow (Yol B): planned receipts land in QC.

A planned product validates into the warehouse QC quarantine location
(outside the stock subtree) with no check at all; a passing check then
creates the draft release transfer whose destination is the putaway
rule shelf, and a failing check segregates from quarantine through
the ordinary NCR wizard. Direct-to-stock validation of a planned
line stays blocked for every user; unplanned products never change.
"""

from datetime import timedelta
from unittest import mock

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from ..qc_location import resolve_qc_location


# post_install, not at_install: during a -u of this module its
# at_install tests run in a partial registry where purchase_stock
# (not a dependency of this module) has not loaded yet, so its
# res.partner.group_rfq column (NOT NULL in the DB) rejects every
# partner insert. Post-install the full registry is present.
@tagged("post_install", "-at_install")
class TestQcReceiptQuarantineFlow(TransactionCase):
    """Planned PO receipt -> quarantine -> QC verdict -> putaway/NCR."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        cls.reporter = cls.env["res.users"].create(
            {
                "name": "QCQR Reporter",
                "login": "qcqr_reporter",
                "group_ids": [
                    (
                        4,
                        cls.env.ref("matiamobility_qc.group_ncr_user").id,
                    )
                ],
            }
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "QC Quarantine Warehouse", "code": "QCQR"}
            )
        cls.incoming_type = cls.env["stock.picking.type"].search(
            [
                ("warehouse_id", "=", cls.warehouse.id),
                ("code", "=", "incoming"),
            ],
            limit=1,
        )
        cls.assertTrue(
            cls.incoming_type, "Incoming operation type must exist."
        )
        cls.internal_type = cls.env["stock.picking.type"].search(
            [
                ("warehouse_id", "=", cls.warehouse.id),
                ("code", "=", "internal"),
            ],
            limit=1,
        )
        if not cls.internal_type:
            stock = cls.warehouse.lot_stock_id
            cls.internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "QCQR Internal",
                    "code": "internal",
                    "sequence_code": "QCQR-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.product = cls.env["product.product"].create(
            {"name": "QCQR Planned Part", "is_storable": True}
        )
        cls.env["matiamobility.qc.plan"].create(
            {
                "name": "QCQR Plan",
                "product_tmpl_id": cls.product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        cls.lot_product = cls.env["product.product"].create(
            {
                "name": "QCQR Lot Part",
                "is_storable": True,
                "tracking": "lot",
            }
        )
        cls.env["matiamobility.qc.plan"].create(
            {
                "name": "QCQR Lot Plan",
                "product_tmpl_id": cls.lot_product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        cls.plain_product = cls.env["product.product"].create(
            {"name": "QCQR Unplanned Part", "is_storable": True}
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "QCQR Vendor", "is_company": True}
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "QCQR Category", "code": "qcqr_cat"})
        # Putaway: both planned products stock onto this shelf.
        stock = cls.warehouse.lot_stock_id
        cls.shelf = cls.env["stock.location"].create(
            {
                "name": "QCQR Shelf",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        for product in (cls.product, cls.lot_product):
            cls.env["stock.putaway.rule"].create(
                {
                    "product_id": product.id,
                    "location_in_id": stock.id,
                    "location_out_id": cls.shelf.id,
                    "sequence": 1,
                }
            )
        cls.qc_location = resolve_qc_location(cls.env, cls.warehouse)
        if not cls.qc_location:
            raise AssertionError("QC location must exist.")
        stock_subtree = cls.env["stock.location"].search(
            [("id", "child_of", stock.id)]
        )
        if cls.qc_location.id in stock_subtree.ids:
            raise AssertionError(
                "QC location must stay outside the stock subtree."
            )

    def _qty_at(self, product, location, lot=None):
        """On-hand quantity of a product at one location (lot-aware)."""
        domain = [
            ("product_id", "=", product.id),
            ("location_id", "=", location.id),
            ("quantity", ">", 0),
        ]
        if lot:
            domain.append(("lot_id", "=", lot.id))
        return sum(
            quant.quantity for quant in self.env["stock.quant"].search(domain)
        )

    def _receipt(self, product, qty=10.0, lot=None, processed=None):
        """Create a confirmed receipt with ``processed`` units entered."""
        dest = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "partner_id": self.vendor.id,
                "location_id": (
                    self.incoming_type.default_location_src_id.id
                ),
                "location_dest_id": dest.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "product_uom": product.uom_id.id,
                            "location_id": (
                                self.incoming_type.default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = processed if processed is not None else qty
        if lot:
            picking.move_line_ids.lot_id = lot.id
        return picking

    def _plan_type_product(self, label, plan_type):
        """Create a product whose only active plan has ``plan_type``."""
        product = self.env["product.product"].create(
            {"name": "QCQR %s Part" % label, "is_storable": True}
        )
        self.env["matiamobility.qc.plan"].create(
            {
                "name": "QCQR %s Plan" % label,
                "product_tmpl_id": product.product_tmpl_id.id,
                "plan_type": plan_type,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        return product

    def _box_uom(self, product):
        """Return (create if needed) a 12-per-box UoM above Units."""
        box = self.env["uom.uom"].search(
            [("name", "=", "QCQR Box 12")], limit=1
        )
        if not box:
            box = self.env["uom.uom"].create(
                {
                    "name": "QCQR Box 12",
                    "relative_factor": 12.0,
                    "relative_uom_id": product.uom_id.id,
                }
            )
        return box

    def _receipt_in_uom(self, product, uom, qty):
        """Receipt entered in ``uom`` (planned: lands in QC)."""
        dest = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "partner_id": self.vendor.id,
                "location_id": (
                    self.incoming_type.default_location_src_id.id
                ),
                "location_dest_id": dest.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "product_uom": uom.id,
                            "location_id": (
                                self.incoming_type.default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        picking.move_ids.quantity = qty
        return picking

    def _check_from_button(self, picking):
        """Open (find-or-create) the single-unit check of a receipt."""
        action = picking.action_open_qc_checks()
        return self.env["matiamobility.qc.check"].browse(action["res_id"])

    def test_planned_receipt_lands_in_quarantine_without_check(self):
        """No inspection yet: validate freely, stock stays untouched."""
        picking = self._receipt(self.product, qty=10.0)
        self.assertEqual(
            picking.move_ids.location_dest_id,
            self.qc_location,
            "The create redirect must target quarantine.",
        )
        self.assertFalse(picking._qc_gate_blockers())
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 10.0
        )
        self.assertEqual(
            self._qty_at(self.product, self.warehouse.lot_stock_id), 0.0
        )

    def test_instruction_only_product_not_quarantined(self):
        """An instruction plan alone never quarantines a receipt."""
        product = self._plan_type_product("Instruction", "instruction")
        picking = self._receipt(product, qty=5.0)
        self.assertEqual(
            picking.move_ids.location_dest_id,
            self.warehouse.lot_stock_id,
            "Instruction-only receipts must land in stock, not QC.",
        )
        self.assertFalse(picking._qc_gate_blockers())
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            self._qty_at(product, self.warehouse.lot_stock_id), 5.0
        )
        self.assertEqual(self._qty_at(product, self.qc_location), 0.0)

    def test_tracking_only_product_not_quarantined(self):
        """A production-tracking plan alone never quarantines a receipt."""
        product = self._plan_type_product(
            "Tracking", "production_tracking"
        )
        picking = self._receipt(product, qty=5.0)
        self.assertEqual(
            picking.move_ids.location_dest_id,
            self.warehouse.lot_stock_id,
            "Tracking-only receipts must land in stock, not QC.",
        )
        self.assertFalse(picking._qc_gate_blockers())
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            self._qty_at(product, self.warehouse.lot_stock_id), 5.0
        )
        self.assertEqual(self._qty_at(product, self.qc_location), 0.0)

    def test_production_control_only_product_quarantined(self):
        """A lone production-control plan still quarantines (pair pin)."""
        product = self._plan_type_product(
            "ControlOnly", "production_control"
        )
        picking = self._receipt(product, qty=5.0)
        self.assertEqual(
            picking.move_ids.location_dest_id,
            self.qc_location,
            "Production-control-only receipts must land in QC.",
        )
        self.assertFalse(picking._qc_gate_blockers())

    def test_multi_uom_receipt_check_qty_converted_to_product_uom(self):
        """S8: 2 Boxes entered -> check shows 24 in the product UoM."""
        box = self._box_uom(self.product)
        picking = self._receipt_in_uom(self.product, box, 2.0)
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 24.0
        )
        check = self._check_from_button(picking)
        self.assertEqual(check.product_uom_qty, 24.0)
        self.assertEqual(check.uom_id, self.product.uom_id)

    def test_pass_release_cap_converts_check_uom(self):
        """Polish-2a: a 1-Box check caps the release at 12 Units."""
        box = self._box_uom(self.product)
        picking = self._receipt_in_uom(self.product, box, 2.0)
        picking.button_validate()
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 24.0
        )
        check = self._check_from_button(picking)
        check.write({"product_uom_qty": 1.0, "uom_id": box.id})
        check.line_ids.result = "pass"
        check.action_finish()
        self.assertEqual(self._qty_at(self.product, self.shelf), 12.0)
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 12.0
        )

    def test_internal_picking_has_no_qc_plan_scope(self):
        """S17: internal transfers never offer/create QC checks."""
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        internal = self.env["stock.picking"].create(
            {
                "picking_type_id": self.internal_type.id,
                "location_id": self.qc_location.id,
                "location_dest_id": self.shelf.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 5.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": self.qc_location.id,
                            "location_dest_id": self.shelf.id,
                        },
                    )
                ],
            }
        )
        internal.action_confirm()
        internal.move_ids.quantity = 5.0
        internal.button_validate()
        self.assertEqual(internal.state, "done")
        self.assertFalse(internal.x_has_qc_plan)
        self.assertEqual(internal._planned_qc_units(), [])
        internal.action_open_qc_checks()
        self.assertEqual(
            self.env["matiamobility.qc.check"].search_count(
                [("picking_id", "=", internal.id)]
            ),
            0,
            "Opening checks on an internal transfer creates none.",
        )

    def test_resolve_prefers_stocked_location_over_empty_field(self):
        """Resolve: empty wh-field loc loses to the one stocked rival."""
        if "wh_qc_stock_loc_id" not in self.warehouse._fields:
            self.skipTest("Warehouse QC location field not installed.")
        picking = self._receipt(self.product, qty=3.0)
        picking.button_validate()
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 3.0
        )
        duplicate = self.env["stock.location"].create(
            {
                "name": "Quality Control",
                "usage": "internal",
                "location_id": self.warehouse.view_location_id.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        self.warehouse.write({"wh_qc_stock_loc_id": duplicate.id})
        self.assertEqual(
            resolve_qc_location(self.env, self.warehouse, create=False),
            self.qc_location,
            "An empty field location must not hide stocked quarantine.",
        )
        self.env["stock.quant"]._update_available_quantity(
            self.product, duplicate, 1.0
        )
        self.assertEqual(
            resolve_qc_location(self.env, self.warehouse, create=False),
            duplicate,
            "Once the field location holds stock, the field wins.",
        )

    def test_direct_to_stock_is_structurally_blocked(self):
        """Rerouting a planned line to stock blocks every user."""
        picking = self._receipt(self.product, qty=10.0)
        picking.move_ids.write(
            {"location_dest_id": self.warehouse.lot_stock_id.id}
        )
        with self.assertRaisesRegex(UserError, "Quality Control quarantine"):
            picking.button_validate()
        self.assertNotEqual(picking.state, "done")
        # The env user is admin: structural blockers hide Validate too.
        self.assertTrue(picking.x_qc_validate_blocked)

    def test_partial_receipt_and_backorder_stay_quarantined(self):
        """A partial validation lands in QC; the backorder follows."""
        picking = self._receipt(self.product, qty=10.0, processed=4.0)
        picking.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(self._qty_at(self.product, self.qc_location), 4.0)
        backorder = picking.backorder_ids.filtered(
            lambda back: back.state != "cancel"
        )
        self.assertTrue(backorder, "A backorder must carry the remainder.")
        self.assertTrue(
            all(
                move.location_dest_id == self.qc_location
                for move in backorder.move_ids
            ),
            "Orig dests: %s | Backorder header dest: %s | Backorder dests: %s"
            % (
                [
                    move.location_dest_id.display_name
                    for move in picking.move_ids
                ],
                backorder.location_dest_id.display_name,
                [
                    (
                        move.product_id.name,
                        move.location_id.display_name,
                        move.location_dest_id.display_name,
                    )
                    for move in backorder.move_ids
                ],
            ),
        )
        self.assertFalse(backorder._qc_gate_blockers())

    def test_prevalidate_check_qty_syncs_after_partial_receipt(self):
        """A draft opened pre-validation tracks the received qty."""
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        self.assertEqual(check.product_uom_qty, 5.0)
        picking.move_ids.quantity = 2.0
        picking.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, "done")
        backorder = picking.backorder_ids.filtered(
            lambda back: back.state != "cancel"
        )
        self.assertTrue(backorder, "A backorder must carry the remainder.")
        reopened = self._check_from_button(picking)
        self.assertEqual(reopened, check)
        self.assertEqual(
            check.product_uom_qty,
            2.0,
            "Reopening must sync the draft to the received quantity.",
        )
        backorder_check = self._check_from_button(backorder)
        self.assertEqual(backorder_check.product_uom_qty, 3.0)

    def test_pass_releases_to_putaway_shelf(self):
        """Pass auto-validates the release onto the putaway shelf."""
        picking = self._receipt(self.product, qty=10.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        check.line_ids.result = "pass"
        check.action_finish()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.picking_type_id, self.internal_type)
        self.assertEqual(release.location_id, self.qc_location)
        self.assertEqual(
            release.state,
            "done",
            "A passing check must auto-validate its release transfer.",
        )
        self.assertEqual(
            release.move_ids.location_dest_id,
            self.shelf,
            "Release destination must be the putaway shelf, not stock root.",
        )
        # Idempotent: a repeat call returns the same transfer.
        self.assertEqual(
            picking._qc_create_release_transfer(check), release
        )
        self.assertEqual(self._qty_at(self.product, self.shelf), 10.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 0.0)

    def test_pass_release_capped_to_checked_qty(self):
        """A pass releases at most the checked quantity, never all in QC."""
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 5.0
        )
        check = self._check_from_button(picking)
        check.product_uom_qty = 2.0
        check.line_ids.result = "pass"
        check.action_finish()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(
            release.state,
            "done",
            "A passing check must auto-validate its release transfer.",
        )
        self.assertEqual(self._qty_at(self.product, self.shelf), 2.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 3.0)

    def test_pass_before_receipt_validate_releases_on_validation(self):
        """A pass finished early releases when the receipt validates."""
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        check.line_ids.result = "pass"
        check.action_finish()
        check.invalidate_recordset()
        self.assertEqual(check.state, "done")
        self.assertEqual(check.verdict, "pass")
        self.assertFalse(
            self.env["stock.picking"].search(
                [("origin", "=", "%s / %s" % (picking.name, check.name))]
            ),
            "No release can exist before the receipt is validated.",
        )
        check.invalidate_recordset()
        self.assertFalse(
            any(
                "could not be created automatically" in (body or "")
                for body in check.message_ids.mapped("body")
            ),
            "Pre-validation deferral must stay silent on the check.",
        )
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        self.assertEqual(self._qty_at(self.product, self.shelf), 5.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 0.0)
        check.invalidate_recordset()
        self.assertTrue(
            any(
                "validated automatically" in (body or "")
                for body in check.message_ids.mapped("body")
            ),
            "The finished check must carry the release outcome note.",
        )
        picking.invalidate_recordset()
        self.assertTrue(
            any(
                "validated automatically" in (body or "")
                for body in picking.message_ids.mapped("body")
            ),
            "The receipt must carry the release outcome note.",
        )

    def test_pass_with_lot_releases_that_lot(self):
        """Lot-tracked pass releases the received lot to putaway."""
        lot = self.env["stock.lot"].create(
            {"name": "QCQR-LOT-1", "product_id": self.lot_product.id}
        )
        picking = self._receipt(self.lot_product, qty=6.0, lot=lot)
        picking.button_validate()
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot), 6.0
        )
        check = self._check_from_button(picking)
        self.assertEqual(check.lot_id, lot)
        check.line_ids.result = "pass"
        check.action_finish()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        release.invalidate_recordset()
        self.assertEqual(
            release.move_line_ids.location_dest_id, self.shelf,
            "Moves: %s | Lines: %s"
            % (
                [
                    (
                        move.product_id.name,
                        move.product_uom_qty,
                        move.state,
                        move.location_id.display_name,
                        move.location_dest_id.display_name,
                        len(move.move_line_ids),
                    )
                    for move in release.move_ids
                ],
                [
                    (
                        line.id,
                        line.picking_id.id if line.picking_id else None,
                        line.state,
                        line.lot_id.name if line.lot_id else None,
                        line.quantity,
                        line.location_dest_id.display_name
                        if line.location_dest_id
                        else None,
                    )
                    for line in release.move_ids.mapped("move_line_ids")
                ],
            ),
        )
        self.assertEqual(
            release.move_line_ids.lot_id, lot,
            "Release lines after confirm: %s"
            % [
                (line.lot_id.name, line.quantity)
                for line in release.move_line_ids
            ],
        )
        self.assertEqual(release.state, "done")
        self.assertEqual(
            self._qty_at(self.lot_product, self.shelf, lot=lot), 6.0
        )
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot), 0.0
        )

    def test_fail_segregates_from_quarantine_via_ncr_wizard(self):
        """Fail opens an NCR whose batch source is the QC location."""
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        check.line_ids.result = "fail"
        check.action_finish()
        self.assertEqual(check.verdict, "fail")
        self.assertFalse(
            self.env["stock.picking"].search(
                [("origin", "like", "%s / %s" % (picking.name, check.name))]
            ),
            "A failed check must not release anything.",
        )
        wizard = self.env["matiamobility.ncr.wizard"].with_context(
            default_source_type="picking",
            default_picking_id=picking.id,
            default_qc_check_id=check.id,
        ).create({})
        self.assertTrue(wizard.line_ids)
        self.assertEqual(
            wizard.line_ids.source_location_id,
            self.qc_location,
            "Wizard rows must source from the quarantine shelf.",
        )
        wizard.line_ids.write({"product_uom_qty": 2.0})
        action = wizard.action_confirm()
        ncr = self.env["matiamobility.ncr"].browse(action["res_id"])
        self.assertEqual(ncr.line_ids.origin_location_id, self.qc_location)
        # The wizard leaves the report fields to the NCR form; fill
        # the submit-required ones, then segregation executes at
        # submit, not at wizard confirm.
        ncr.write(
            {
                "defect_description": "Quarantine fail batch.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
            }
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        self.assertEqual(self._qty_at(self.product, self.qc_location), 3.0)
        self.assertEqual(
            self._qty_at(self.product, ncr.ncr_location_id), 2.0
        )

    def test_nested_move_line_dest_redirected_to_quarantine(self):
        """Lines created with the move follow it into quarantine.

        Direct ``stock.move.create`` with nested line commands is the
        path that materializes lines verbatim (nested picking create
        drops them in this core version); both move and line
        destinations must land in quarantine.
        """
        dest = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "partner_id": self.vendor.id,
                "location_id": (
                    self.incoming_type.default_location_src_id.id
                ),
                "location_dest_id": dest.id,
            }
        )
        move = self.env["stock.move"].create(
            {
                "picking_id": picking.id,
                "product_id": self.product.id,
                "product_uom_qty": 5.0,
                "product_uom": self.product.uom_id.id,
                "location_id": (
                    self.incoming_type.default_location_src_id.id
                ),
                "location_dest_id": dest.id,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "quantity": 5.0,
                            "product_uom_id": self.product.uom_id.id,
                            "location_id": (
                                self.incoming_type.default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        self.assertEqual(move.location_dest_id, self.qc_location)
        self.assertTrue(move.move_line_ids)
        self.assertEqual(
            move.move_line_ids.location_dest_id, self.qc_location
        )

    def test_manager_releases_quarantine_without_inspection(self):
        """Skip path: manager release auto-validates onto the shelf."""
        picking = self._receipt(self.product, qty=10.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        self.assertTrue(picking.x_qc_has_quarantine_stock)
        action = picking.action_qc_release_quarantine()
        release = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(
            release.origin, "%s / MANUAL-RELEASE" % picking.name
        )
        self.assertEqual(release.move_ids.location_dest_id, self.shelf)
        self.assertEqual(release.state, "done")
        self.assertEqual(self._qty_at(self.product, self.shelf), 10.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 0.0)
        for record in (release, picking, check):
            bodies = " ".join(record.message_ids.mapped("body"))
            self.assertIn("without inspection", bodies)
        # Idempotent per receipt: same transfer, no duplicate notes.
        note_count = len(release.message_ids)
        again = picking.action_qc_release_quarantine()
        self.assertEqual(again["res_id"], release.id)
        release.invalidate_recordset()
        self.assertEqual(len(release.message_ids), note_count)

    def test_non_manager_cannot_skip_release(self):
        """Releasing without inspection is a manager-only action."""
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        with self.assertRaises(UserError):
            picking.with_user(self.reporter).action_qc_release_quarantine()

    def test_manual_release_rejected_on_internal_picking(self):
        """The skip path is incoming-only, even for managers."""
        receipt = self._receipt(self.product, qty=3.0)
        receipt.button_validate()
        internal = self.env["stock.picking"].create(
            {
                "picking_type_id": self.internal_type.id,
                "location_id": self.qc_location.id,
                "location_dest_id": self.shelf.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 3.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": self.qc_location.id,
                            "location_dest_id": self.shelf.id,
                        },
                    )
                ],
            }
        )
        internal.action_confirm()
        internal.move_ids.quantity = 3.0
        internal.button_validate()
        self.assertEqual(internal.state, "done")
        with self.assertRaisesRegex(UserError, "incoming receipt"):
            internal.action_qc_release_quarantine()
        self.assertFalse(
            self.env["stock.picking"].search(
                [("origin", "=", "%s / MANUAL-RELEASE" % internal.name)]
            )
        )

    def test_manual_release_after_plan_deactivated(self):
        """Deactivating the plan still lets a manager release."""
        picking = self._receipt(self.product, qty=10.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        check.plan_id.sudo().write({"active": False})
        action = picking.action_qc_release_quarantine()
        release = self.env["stock.picking"].browse(action["res_id"])
        self.assertEqual(release.state, "done")
        self.assertEqual(self._qty_at(self.product, self.shelf), 10.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 0.0)

    def test_manual_release_validate_failure_keeps_draft(self):
        """Failed auto-validation keeps the draft and says so."""
        picking = self._receipt(self.product, qty=4.0)
        picking.button_validate()
        with mock.patch.object(
            type(picking), "button_validate", side_effect=Exception("boom")
        ):
            picking.action_qc_release_quarantine()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / MANUAL-RELEASE" % picking.name)]
        )
        self.assertEqual(len(release), 1)
        release.invalidate_recordset()
        self.assertIn(release.state, ("draft", "confirmed", "assigned"))
        self.assertEqual(self._qty_at(self.product, self.qc_location), 4.0)
        bodies = " ".join(release.message_ids.mapped("body"))
        bodies += " ".join(picking.message_ids.mapped("body"))
        self.assertIn("validation failed", bodies)
        release.button_validate()
        self.assertEqual(self._qty_at(self.product, self.shelf), 4.0)

    def test_unplanned_product_unchanged(self):
        """No plan: dest stays stock and validation is free."""
        picking = self._receipt(self.plain_product, qty=7.0)
        self.assertEqual(
            picking.move_ids.location_dest_id,
            self.warehouse.lot_stock_id,
        )
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        self.assertEqual(
            self._qty_at(
                self.plain_product, self.warehouse.lot_stock_id
            ),
            7.0,
        )

    def test_pass_auto_validates_release_transfer(self):
        """When auto-validation fails, the draft release stays put."""
        picking = self._receipt(self.product, qty=4.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        check.line_ids.result = "pass"
        with mock.patch.object(
            type(picking), "button_validate", side_effect=Exception("boom")
        ):
            check.action_finish()
        check.invalidate_recordset()
        self.assertEqual(check.state, "done")
        self.assertEqual(check.verdict, "pass")
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        release.invalidate_recordset()
        self.assertIn(release.state, ("draft", "confirmed", "assigned"))
        self.assertEqual(self._qty_at(self.product, self.qc_location), 4.0)
        self.assertEqual(self._qty_at(self.product, self.shelf), 0.0)
        for record in (check, picking):
            self.assertTrue(
                any(
                    "could not be validated" in (body or "")
                    for body in record.message_ids.mapped("body")
                ),
                "The validation failure note must land on %s."
                % record.display_name,
            )
        release.button_validate()
        self.assertEqual(self._qty_at(self.product, self.shelf), 4.0)
        self.assertEqual(self._qty_at(self.product, self.qc_location), 0.0)

    def test_open_qc_checks_skips_lotless_tracked_done_line(self):
        """Lot-less tracked done lines are skipped, not errored on."""
        picking = self._receipt(self.lot_product, qty=6.0)
        self.assertTrue(picking.move_line_ids.filtered("quantity"))
        self.assertFalse(picking.move_line_ids.lot_id)
        action = picking.action_open_qc_checks()
        self.assertEqual(action["res_model"], "matiamobility.qc.check")
        self.assertFalse(
            self.env["matiamobility.qc.check"].search(
                [("picking_id", "=", picking.id)]
            ),
            "A lot-less tracked unit must not create a check yet.",
        )

    def _multi_lot_receipt(self, product, lot_qtys):
        """Receipt with one move line per (lot, qty), dest already QC."""
        total = sum(qty for _lot, qty in lot_qtys)
        picking = self._receipt(product, qty=total)
        move = picking.move_ids
        move.move_line_ids.unlink()
        for lot, qty in lot_qtys:
            self.env["stock.move.line"].create(
                {
                    "move_id": move.id,
                    "picking_id": picking.id,
                    "product_id": product.id,
                    "lot_id": lot.id,
                    "quantity": qty,
                    "product_uom_id": product.uom_id.id,
                    "location_id": move.location_id.id,
                    "location_dest_id": move.location_dest_id.id,
                }
            )
        return picking

    def test_finish_blocked_on_cancelled_receipt(self):
        """S16: a check of a cancelled receipt cannot be finished."""
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        picking.action_cancel()
        self.assertEqual(picking.state, "cancel")
        check.line_ids.result = "pass"
        with self.assertRaisesRegex(UserError, "cancelled receipt"):
            check.action_finish()
        self.assertEqual(check.state, "draft")
        self.assertFalse(
            self.env["stock.picking"].search(
                [("origin", "=", "%s / %s" % (picking.name, check.name))]
            ),
            "No release may be created for a cancelled receipt.",
        )
        count_before = self.env["matiamobility.qc.check"].search_count(
            [("picking_id", "=", picking.id)]
        )
        picking.action_open_qc_checks()
        self.assertEqual(
            self.env["matiamobility.qc.check"].search_count(
                [("picking_id", "=", picking.id)]
            ),
            count_before,
            "Reopening on a cancelled picking creates no new check.",
        )

    def test_consecutive_partials(self):
        """S3: two partial validations chain checks 4 / 2 / 4, QC 6."""
        picking = self._receipt(self.product, qty=10.0)
        check = self._check_from_button(picking)
        self.assertEqual(check.product_uom_qty, 10.0)
        picking.move_ids.quantity = 4.0
        picking.with_context(skip_backorder=True).button_validate()
        backorder_a = picking.backorder_ids.filtered(
            lambda back: back.state != "cancel"
        )
        self.assertTrue(backorder_a, "First partial must backorder.")
        self.assertEqual(
            self._check_from_button(picking).product_uom_qty,
            4.0,
            "The pre-opened draft syncs to the first partial.",
        )
        backorder_a.move_ids.quantity = 2.0
        backorder_a.with_context(skip_backorder=True).button_validate()
        backorder_b = backorder_a.backorder_ids.filtered(
            lambda back: back.state != "cancel"
        )
        self.assertTrue(backorder_b, "Second partial must backorder.")
        self.assertEqual(
            self._qty_at(self.product, self.qc_location), 6.0
        )
        self.assertEqual(
            self._check_from_button(backorder_a).product_uom_qty, 2.0
        )
        self.assertEqual(
            self._check_from_button(backorder_b).product_uom_qty, 4.0
        )

    def test_split_lots_release_per_lot(self):
        """S5: lotA/lotB checks release independently per lot."""
        lot_a = self.env["stock.lot"].create(
            {"name": "QCQR-LOTA", "product_id": self.lot_product.id}
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "QCQR-LOTB", "product_id": self.lot_product.id}
        )
        picking = self._multi_lot_receipt(
            self.lot_product, [(lot_a, 6.0), (lot_b, 4.0)]
        )
        picking.button_validate()
        picking.action_open_qc_checks()
        checks = self.env["matiamobility.qc.check"].search(
            [("picking_id", "=", picking.id)]
        )
        self.assertEqual(len(checks), 2)
        by_lot = {check.lot_id: check for check in checks}
        self.assertEqual(by_lot[lot_a].product_uom_qty, 6.0)
        self.assertEqual(by_lot[lot_b].product_uom_qty, 4.0)
        by_lot[lot_a].line_ids.result = "pass"
        by_lot[lot_a].action_finish()
        self.assertEqual(
            self._qty_at(self.lot_product, self.shelf, lot=lot_a), 6.0
        )
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot_b),
            4.0,
        )

    def test_serial_receipt_per_serial_checks(self):
        """S6: one check per serial; a pass releases only that serial."""
        product = self.env["product.product"].create(
            {
                "name": "QCQR Serial Part",
                "is_storable": True,
                "tracking": "serial",
            }
        )
        self.env["matiamobility.qc.plan"].create(
            {
                "name": "QCQR Serial Plan",
                "product_tmpl_id": product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        serials = [
            self.env["stock.lot"].create(
                {"name": "QCQR-SER-%d" % number, "product_id": product.id}
            )
            for number in (1, 2, 3)
        ]
        picking = self._multi_lot_receipt(
            product, [(serial, 1.0) for serial in serials]
        )
        picking.button_validate()
        picking.action_open_qc_checks()
        checks = self.env["matiamobility.qc.check"].search(
            [("picking_id", "=", picking.id)]
        )
        self.assertEqual(len(checks), 3)
        self.assertEqual(
            set(checks.mapped("lot_id")), set(serials),
            "Every serial must own exactly one check.",
        )
        first = checks.filtered(lambda c: c.lot_id == serials[0])
        first.line_ids.result = "pass"
        first.action_finish()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, first.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        # No putaway rule for the serial product: the builder
        # fallback lands the release on the stock root.
        self.assertEqual(
            self._qty_at(
                product, self.warehouse.lot_stock_id, lot=serials[0]
            ),
            1.0,
        )
        for serial in serials[1:]:
            self.assertEqual(
                self._qty_at(product, self.qc_location, lot=serial), 1.0
            )

    def test_reporter_cannot_validate_rerouted_receipt(self):
        """S13: the structural gate also bites the reporter server-side."""
        picking = self._receipt(self.product, qty=10.0)
        picking.move_ids.write(
            {"location_dest_id": self.warehouse.lot_stock_id.id}
        )
        with self.assertRaises(UserError):
            picking.with_user(self.reporter).button_validate()
        picking.invalidate_recordset()
        self.assertNotEqual(picking.state, "done")

    def test_receipt_freezes_production_control_only_plan(self):
        """S14: a lone production-control plan freezes on the check."""
        product = self._plan_type_product(
            "FreezeControl", "production_control"
        )
        plan = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "=", product.product_tmpl_id.id),
                ("active", "=", True),
            ],
            limit=1,
        )
        picking = self._receipt(product, qty=5.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        self.assertEqual(check.plan_id, plan)
        self.assertEqual(check.plan_type, "production_control")

    def test_pass_empty_groups_notes_manual_release(self):
        """Polish-3: empty pass release on a done receipt notes it."""
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        check = self._check_from_button(picking)
        picking.action_qc_release_quarantine()
        check.line_ids.result = "pass"
        check.action_finish()
        self.assertEqual(check.state, "done")
        for record in (picking, check):
            bodies = " ".join(record.message_ids.mapped("body"))
            self.assertIn("could not be created automatically", bodies)

    def test_done_check_not_resynced_on_reopen(self):
        """S15: a finished check keeps its quantity on reopen."""
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        picking.move_ids.quantity = 2.0
        picking.with_context(skip_backorder=True).button_validate()
        backorder = picking.backorder_ids.filtered(
            lambda back: back.state != "cancel"
        )
        self.assertTrue(backorder, "A backorder must carry the remainder.")
        reopened = self._check_from_button(picking)
        self.assertEqual(reopened.product_uom_qty, 2.0)
        # Diverge from the planned 2.0 so a buggy resync writing the
        # planned quantity onto the finished check would be caught.
        reopened.write({"product_uom_qty": 1.0})
        reopened.line_ids.result = "pass"
        reopened.action_finish()
        self.assertEqual(reopened.state, "done")
        backorder.move_ids.quantity = 3.0
        backorder.button_validate()
        again = self._check_from_button(picking)
        self.assertEqual(again, reopened)
        self.assertEqual(again.state, "done")
        self.assertEqual(
            again.product_uom_qty,
            1.0,
            "Sync must never rewrite a finished check.",
        )

    def test_check_company_must_match_picking_company(self):
        """C1: a check cannot live in another company than its receipt."""
        other_company = self.env["res.company"].create(
            {"name": "QCQR Other Company"}
        )
        picking = self._receipt(self.product, qty=5.0)
        with self.assertRaisesRegex(UserError, "company must match"):
            # Savepoint: a failed create must not leave its row behind
            # for the positive create below (single-check constraint).
            with self.env.cr.savepoint():
                self.env["matiamobility.qc.check"].create(
                    {
                        "picking_id": picking.id,
                        "source_type": "picking",
                        "product_id": self.product.id,
                        "product_uom_qty": 1.0,
                        "uom_id": self.product.uom_id.id,
                        "company_id": other_company.id,
                    }
                )
        check = self.env["matiamobility.qc.check"].create(
            {
                "picking_id": picking.id,
                "source_type": "picking",
                "product_id": self.product.id,
                "product_uom_qty": 1.0,
                "uom_id": self.product.uom_id.id,
            }
        )
        self.assertEqual(check.company_id, picking.company_id)

    def test_check_product_must_be_on_picking(self):
        """C1: a receipt check cannot reference products never received."""
        lot = self.env["stock.lot"].create(
            {"name": "QCQR-C1-LOT", "product_id": self.lot_product.id}
        )
        picking = self._receipt(self.product, qty=5.0)
        with self.assertRaisesRegex(UserError, "not on this transfer"):
            self.env["matiamobility.qc.check"].create(
                {
                    "picking_id": picking.id,
                    "source_type": "picking",
                    "product_id": self.lot_product.id,
                    "lot_id": lot.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.lot_product.uom_id.id,
                }
            )

    def test_pass_release_carries_package(self):
        """C2: a packaged receipt keeps its package through release."""
        package = self.env["stock.package"].create({"name": "QCQR-PKG-1"})
        picking = self._receipt(self.product, qty=4.0)
        move = picking.move_ids
        move.move_line_ids.unlink()
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": self.product.id,
                "quantity": 4.0,
                "product_uom_id": self.product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "result_package_id": package.id,
            }
        )
        picking.button_validate()
        qc_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.qc_location.id),
                ("package_id", "=", package.id),
            ]
        )
        self.assertEqual(sum(qc_quant.mapped("quantity")), 4.0)
        check = self._check_from_button(picking)
        check.line_ids.result = "pass"
        check.action_finish()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        self.assertEqual(release.move_line_ids.package_id, package)
        dest_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("package_id", "=", package.id),
                ("location_id", "!=", self.qc_location.id),
            ]
        )
        self.assertEqual(sum(dest_quant.mapped("quantity")), 4.0)
        self.assertFalse(
            self.env["stock.quant"].search(
                [
                    ("package_id", "=", package.id),
                    ("location_id", "=", self.qc_location.id),
                ]
            )
        )

    def test_partial_package_release_behavior(self):
        """C2/TurD: a partial release unpacks, the rest stays packaged."""
        package = self.env["stock.package"].create(
            {"name": "QCQR-PKG-PART"}
        )
        picking = self._receipt(self.product, qty=10.0)
        move = picking.move_ids
        move.move_line_ids.unlink()
        self.env["stock.move.line"].create(
            {
                "move_id": move.id,
                "picking_id": picking.id,
                "product_id": self.product.id,
                "quantity": 10.0,
                "product_uom_id": self.product.uom_id.id,
                "location_id": picking.location_id.id,
                "location_dest_id": move.location_dest_id.id,
                "result_package_id": package.id,
            }
        )
        picking.button_validate()
        qc_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.qc_location.id),
                ("package_id", "=", package.id),
            ]
        )
        self.assertEqual(sum(qc_quant.mapped("quantity")), 10.0)
        check = self._check_from_button(picking)
        check.write({"product_uom_qty": 4.0})
        check.line_ids.result = "pass"
        check.action_finish()
        self.assertEqual(check.state, "done")
        self.assertEqual(check.verdict, "pass")
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / %s" % (picking.name, check.name))]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        dest_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("package_id", "=", package.id),
                ("location_id", "=", release.move_ids.location_dest_id.id),
            ]
        )
        self.assertEqual(sum(dest_quant.mapped("quantity")), 0.0)
        unpacked_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("package_id", "=", False),
                ("location_id", "=", release.move_ids.location_dest_id.id),
            ]
        )
        self.assertEqual(sum(unpacked_quant.mapped("quantity")), 4.0)
        qc_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("location_id", "=", self.qc_location.id),
                ("package_id", "=", package.id),
            ]
        )
        self.assertEqual(sum(qc_quant.mapped("quantity")), 6.0)
        all_package_quant = self.env["stock.quant"].search(
            [
                ("product_id", "=", self.product.id),
                ("package_id", "=", package.id),
            ]
        )
        # Only the 6.0 remainder is still in the package; the
        # released 4.0 arrived unpackaged (core refuses to split
        # one package into two locations).
        self.assertEqual(sum(all_package_quant.mapped("quantity")), 6.0)

    def test_resolve_finds_inactive_field_location(self):
        """Resolve: an inactive warehouse-field QC loc is still found."""
        if "wh_qc_stock_loc_id" not in self.warehouse._fields:
            self.skipTest("Warehouse QC location field not installed.")
        duplicate = self.env["stock.location"].create(
            {
                "name": "Quality Control",
                "usage": "internal",
                "location_id": self.warehouse.view_location_id.id,
                "company_id": self.warehouse.company_id.id,
            }
        )
        # Deactivate while still empty: core refuses to disable a
        # location that still contains products.
        duplicate.write({"active": False})
        self.env["stock.quant"]._update_available_quantity(
            self.product, duplicate, 1.0
        )
        self.warehouse.write({"wh_qc_stock_loc_id": duplicate.id})
        self.assertEqual(
            resolve_qc_location(self.env, self.warehouse, create=False),
            duplicate,
            "An inactive field location must not be skipped by resolve.",
        )

    def test_picking_check_unique_index_exists(self):
        """Tur G: DB partial unique index backs concurrent clicks."""
        self.env.cr.execute(
            "SELECT 1 FROM pg_indexes WHERE indexname = %s",
            ("matiamobility_qc_check_picking_product_lot_uniq",),
        )
        self.assertTrue(
            self.env.cr.fetchone(),
            "Partial unique index on picking checks is missing.",
        )
    def test_release_builder_stamps_receipt_company(self):
        """Tur F: builder moves carry the receipt company, not env.

        Regression (.559): builder-created release moves fell to
        the env company, so the negative-stock guard filtered
        out the receiving company's quants. A full second-company
        warehouse fixture is unreliable in a bare test DB (its
        location tree/company roots are not generated), so this
        pins the builder stamp directly under a foreign env
        company instead.
        """
        picking = self._receipt(self.product, qty=5.0)
        picking.button_validate()
        groups = picking._qc_quarantine_line_groups(
            self.qc_location, product=self.product
        )
        self.assertTrue(groups)
        other_company = self.env["res.company"].create(
            {"name": "QCQR Other Company"}
        )
        env_other = self.env(
            context={**self.env.context, "company_id": other_company.id}
        )
        picking_other = picking.with_env(env_other)
        release, _dest_names = picking_other._qc_build_release_picking(
            groups, "QCQR-BUILDER-COMPANY-TEST"
        )
        self.assertTrue(release)
        self.assertEqual(
            set(release.move_ids.company_id.ids),
            {picking.company_id.id},
            "Release moves must carry the receipt company, not env.",
        )


    def test_manual_release_after_fail_segregation_releases_remainder(
        self,
    ):
        """Tur H: a segregated lot is netted out of manual release.

        Live repro: after lot A failed and segregated at submit,
        a manual release rebuilt lot A from the receipt's history
        lines and faulted "Not enough stock", trapping lot B.
        """
        lot_a = self.env["stock.lot"].create(
            {"name": "QCQR-LOT-HA", "product_id": self.lot_product.id}
        )
        lot_b = self.env["stock.lot"].create(
            {"name": "QCQR-LOT-HB", "product_id": self.lot_product.id}
        )
        picking = self._multi_lot_receipt(
            self.lot_product, [(lot_a, 6.0), (lot_b, 4.0)]
        )
        picking.button_validate()
        picking.action_open_qc_checks()
        checks = self.env["matiamobility.qc.check"].search(
            [("picking_id", "=", picking.id)]
        )
        self.assertEqual(len(checks), 2)
        check_a = checks.filtered(lambda check: check.lot_id == lot_a)
        self.assertTrue(check_a)
        check_a.line_ids.result = "fail"
        check_a.action_finish()
        self.assertEqual(check_a.verdict, "fail")
        wizard = self.env["matiamobility.ncr.wizard"].with_context(
            default_source_type="picking",
            default_picking_id=picking.id,
            default_qc_check_id=check_a.id,
        ).create({})
        self.assertEqual(
            wizard.line_ids.source_location_id, self.qc_location
        )
        line_a = wizard.line_ids.filtered(
            lambda line: line.lot_id == lot_a
        )
        self.assertEqual(len(line_a), 1)
        line_a.write({"product_uom_qty": 6.0})
        wizard.line_ids.filtered(
            lambda line: line.lot_id == lot_b
        ).write({"product_uom_qty": 0.0})
        ncr = self.env["matiamobility.ncr"].browse(
            wizard.action_confirm()["res_id"]
        )
        ncr.write(
            {
                "defect_description": "Lot A failed quarantine control.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
            }
        )
        ncr.action_submit()
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot_a), 0.0
        )
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot_b), 4.0
        )
        picking.action_qc_release_quarantine()
        release = self.env["stock.picking"].search(
            [("origin", "=", "%s / MANUAL-RELEASE" % picking.name)]
        )
        self.assertEqual(len(release), 1)
        self.assertEqual(release.state, "done")
        self.assertEqual(set(release.move_line_ids.lot_id), {lot_b})
        self.assertEqual(
            self._qty_at(self.lot_product, self.shelf, lot=lot_b), 4.0
        )
        self.assertEqual(
            self._qty_at(self.lot_product, self.qc_location, lot=lot_b), 0.0
        )


    def test_stale_draft_check_reminder_cycle(self):
        """Stale draft checks remind per the notify rule cadence."""
        rule = (
            self.env["matiamobility.ncr.notify.rule"]
            .sudo()
            ._ensure_stage("qc_check_stale")
        )
        rule.write(
            {
                "active": True,
                "reminder_days": 3,
                "to_managers": True,
                "to_reporter": True,
            }
        )
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        # The CI test env user is archived, so point the check at a
        # real active manager/inspector for recipient resolution.
        manager = self.env["res.users"].create(
            {
                "name": "QCQR Stale Manager",
                "login": "qcqr_stale_manager",
                "group_ids": [
                    (
                        4,
                        self.env.ref(
                            "matiamobility_qc.group_ncr_manager"
                        ).id,
                    )
                ],
            }
        )
        check.write({"inspector_id": manager.id})

        def reminder_messages():
            return self.env["mail.message"].search(
                [
                    ("model", "=", "matiamobility.qc.check"),
                    ("res_id", "=", check.id),
                    (
                        "subject",
                        "=",
                        "Reminder: QC check waiting: %s" % check.name,
                    ),
                ]
            )

        # Fresh draft: silent. Two days old: still silent.
        self.env["matiamobility.qc.check"]._cron_stale_check_reminders()
        self.assertFalse(reminder_messages())
        self.env.cr.execute(
            "UPDATE matiamobility_qc_check "
            "SET create_date = CURRENT_TIMESTAMP - INTERVAL '2 days' "
            "WHERE id = %s",
            [check.id],
        )
        check.invalidate_recordset(["create_date", "last_reminder_date"])
        self.env["matiamobility.qc.check"]._cron_stale_check_reminders()
        self.assertFalse(reminder_messages())
        # Past the threshold the reminder fires and stamps.
        self.env.cr.execute(
            "UPDATE matiamobility_qc_check "
            "SET create_date = CURRENT_TIMESTAMP - INTERVAL '8 days' "
            "WHERE id = %s",
            [check.id],
        )
        check.invalidate_recordset(["create_date", "last_reminder_date"])
        today = fields.Date.context_today(check)
        self.assertGreaterEqual(
            (today - check.create_date.date()).days,
            3,
            "Backdated create_date not visible: %s" % check.create_date,
        )
        group = self.env.ref("matiamobility_qc.group_ncr_manager")
        self.assertTrue(
            check._stale_reminder_recipients(rule),
            "No stale-reminder recipients resolved. "
            "rule(active=%s,to_mgr=%s,to_rep=%s,days=%s) "
            "group_users=%s inspector=%s env_user_companies=%s "
            "check_company=%s env_user_active=%s"
            % (
                rule.active,
                rule.to_managers,
                rule.to_reporter,
                rule.reminder_days,
                group.sudo().user_ids.ids,
                check.inspector_id.id,
                self.env.user.sudo().company_ids.ids,
                check.company_id.id,
                self.env.user.active,
            ),
        )
        sent = self.env["matiamobility.qc.check"]._cron_stale_check_reminders()
        self.assertEqual(len(reminder_messages()), 1, "sent=%s" % sent)
        self.assertEqual(
            check.last_reminder_date, fields.Date.context_today(check)
        )
        # Same-day rerun does not spam a second reminder.
        self.env["matiamobility.qc.check"]._cron_stale_check_reminders()
        self.assertEqual(len(reminder_messages()), 1)
        # Past the last reminder it fires again.
        check.sudo().write(
            {
                "last_reminder_date": fields.Date.context_today(check)
                - timedelta(days=10)
            }
        )
        self.env["matiamobility.qc.check"]._cron_stale_check_reminders()
        self.assertEqual(len(reminder_messages()), 2)

    def test_stale_reminder_skips_inactive_rule_and_cancelled(self):
        """Inactive rule and cancelled-receipt drafts stay silent."""
        rule = (
            self.env["matiamobility.ncr.notify.rule"]
            .sudo()
            ._ensure_stage("qc_check_stale")
        )
        rule.write({"active": True, "reminder_days": 3})
        picking = self._receipt(self.product, qty=5.0)
        check = self._check_from_button(picking)
        self.env.cr.execute(
            "UPDATE matiamobility_qc_check "
            "SET create_date = CURRENT_TIMESTAMP - INTERVAL '8 days' "
            "WHERE id = %s",
            [check.id],
        )
        check.invalidate_recordset(["create_date", "last_reminder_date"])
        # Inactive rule: silent and unstamped.
        rule.write({"active": False})
        self.assertEqual(
            self.env["matiamobility.qc.check"]._cron_stale_check_reminders(),
            0,
        )
        self.assertFalse(check.last_reminder_date)
        # Cancelled receipt: excluded even with an active rule.
        rule.write({"active": True})
        picking.action_cancel()
        self.assertEqual(
            self.env["matiamobility.qc.check"]._cron_stale_check_reminders(),
            0,
        )
        self.assertFalse(
            self.env["mail.message"].search(
                [
                    ("model", "=", "matiamobility.qc.check"),
                    ("res_id", "=", check.id),
                    ("subject", "like", "Reminder: QC check waiting:%"),
                ]
            )
        )
