# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html)
"""Scrap-decision salvage: recovered BOM components re-enter stock.

A scrap decision may name usable sub-parts (BOM components of the
scrapped product) recovered during repair. Validating the scrap order
returns them to stock (inventory adjustment + internal move); the
salvage never opens a repair job and never blocks scrap validation.
"""

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("standard", "at_install")
class TestNcrScrapSalvage(TransactionCase):
    """Recovered-parts lines on scrap decisions (lifecycle fixtures)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Salvage Test Warehouse", "code": "SALVWH"}
            )
        # Deciding non-scrap dispositions opens an internal transfer
        # through the warehouse internal operation type; a synthetic
        # CI warehouse can lack one (same ensure pattern as the
        # vendor-return lifecycle fixture).
        internal_type = cls.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", cls.warehouse.id),
            ],
            limit=1,
        )
        if not internal_type:
            stock = cls.warehouse.lot_stock_id
            cls.env["stock.picking.type"].create(
                {
                    "name": "Salvage Internal",
                    "code": "internal",
                    "sequence_code": "SALV-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Salvage Parent Unit", "is_storable": True}
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Salvage Recovered Body", "is_storable": True}
        )
        cls.outsider = cls.env["product.product"].create(
            {"name": "Salvage Outsider Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 20.0
        )
        # The recovered body is one per parent unit in the BOM.
        cls.env["mrp.bom"].create(
            {
                "product_tmpl_id": cls.product.product_tmpl_id.id,
                "product_qty": 1.0,
                "product_uom_id": cls.product.uom_id.id,
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": cls.component.id,
                            "product_qty": 1.0,
                            "product_uom_id": cls.component.uom_id.id,
                        },
                    )
                ],
            }
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Salvage Category", "code": "salvage_test"})

    def _ncr_values(self, qty=2.0, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Builders swapped the harness.",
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
        values.update(overrides)
        return values

    def _submitted_ncr(self, qty=2.0):
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values(qty=qty))
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def _salvage_dict(self, product=None, qty=1.0, dest=None, lot=None):
        product = product or self.component
        values = {
            "product_id": product.id,
            "product_uom_qty": qty,
            "uom_id": product.uom_id.id,
            "dest_location_id": (
                (dest or self.warehouse.lot_stock_id).id
            ),
        }
        if lot:
            values["lot_id"] = lot.id
        return values

    def _tracked_component(self, tracking="lot", name="Salvage Tracked Body"):
        """Add a tracked component to the parent BOM and return it."""
        tracked = self.env["product.product"].create(
            {
                "name": name,
                "is_storable": True,
                "tracking": tracking,
            }
        )
        bom = self.env["mrp.bom"].search(
            [("product_tmpl_id", "=", self.product.product_tmpl_id.id)],
            limit=1,
        )
        self.assertTrue(bom, "The parent BOM must exist.")
        bom.write(
            {
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": tracked.id,
                            "product_qty": 1.0,
                            "product_uom_id": tracked.uom_id.id,
                        },
                    )
                ]
            }
        )
        return tracked

    def _lot_dest_qty(self, product, lot):
        """On-hand quantity of one lot at the warehouse stock location."""
        return sum(
            quant.quantity
            for quant in self.env["stock.quant"].search(
                [
                    ("product_id", "=", product.id),
                    ("lot_id", "=", lot.id),
                    (
                        "location_id",
                        "=",
                        self.warehouse.lot_stock_id.id,
                    ),
                ]
            )
        )

    def _tag_containment(self, ncr):
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write({"containment_actions": [(6, 0, tag.ids)]})

    def _dest_qty(self, product=None):
        product = product or self.component
        return sum(
            quant.quantity
            for quant in self.env["stock.quant"].search(
                [
                    ("product_id", "=", product.id),
                    (
                        "location_id",
                        "=",
                        self.warehouse.lot_stock_id.id,
                    ),
                ]
            )
        )

    def test_salvage_rejects_non_bom_excess_zero_and_bad_dest(self):
        """Only BOM components up to the BOM ceiling, into Stock/Spare."""
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Donor bodies only."}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        with self.assertRaisesRegex(UserError, "bill of materials"):
            Salvage.create(
                dict(self._salvage_dict(product=self.outsider), ncr_id=ncr.id)
            )
        with self.assertRaisesRegex(UserError, "exceeds"):
            Salvage.create(
                dict(self._salvage_dict(qty=3.0), ncr_id=ncr.id)
            )
        with self.assertRaises(UserError):
            Salvage.create(dict(self._salvage_dict(qty=0.0), ncr_id=ncr.id))
        with self.assertRaisesRegex(UserError, "Stock"):
            Salvage.create(
                dict(
                    self._salvage_dict(dest=ncr.ncr_location_id),
                    ncr_id=ncr.id,
                )
            )
        line = Salvage.create(dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id))
        with self.assertRaisesRegex(UserError, "exceeds"):
            line.write({"product_uom_qty": 99.0})

    def test_salvage_tracked_requires_matching_lot(self):
        """Tracked recovery needs its own lot; untracked takes none.

        A tracked BOM component without a lot is rejected, a lot of
        another product is rejected, and an untracked product carrying
        a lot is rejected too (decided: reject, never silently drop).
        """
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        tracked = self._tracked_component()
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        # The tracked product is a real BOM component here, so only
        # the missing-lot rule can reject it.
        with self.assertRaisesRegex(
            UserError, "Lot or serial number is required"
        ):
            Salvage.create(
                dict(
                    self._salvage_dict(product=tracked, qty=1.0),
                    ncr_id=ncr.id,
                )
            )
        # A lot of a different product never matches the picker domain
        # server-side either.
        foreign_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-FOREIGN-LOT", "product_id": self.component.id}
        )
        with self.assertRaisesRegex(UserError, "does not belong to"):
            Salvage.create(
                dict(
                    self._salvage_dict(
                        product=tracked, qty=1.0, lot=foreign_lot
                    ),
                    ncr_id=ncr.id,
                )
            )
        # Untracked products cannot carry a lot.
        with self.assertRaisesRegex(UserError, "cannot carry a lot"):
            Salvage.create(
                dict(
                    self._salvage_dict(
                        product=self.component, qty=1.0, lot=foreign_lot
                    ),
                    ncr_id=ncr.id,
                )
            )
        # Writing a tracked line's lot away is rejected the same way.
        own_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-OWN-LOT", "product_id": tracked.id}
        )
        line = Salvage.create(
            dict(
                self._salvage_dict(product=tracked, qty=1.0, lot=own_lot),
                ncr_id=ncr.id,
            )
        )
        with self.assertRaisesRegex(
            UserError, "Lot or serial number is required"
        ):
            line.write({"lot_id": False})

    def test_salvage_lot_executes_under_lot_via_decide_wizard(self):
        """Lot-tracked recovery returns under its lot when scrap validates.

        Goes through the decide wizard Save/Submit path, so the lot
        must survive the wizard line, the saved NCR line, the resumed
        wizard defaults, and the execution quant + move line.
        """
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        tracked = self._tracked_component()
        lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-LOT-EXEC", "product_id": tracked.id}
        )
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "scrap",
                    "decision_note": "Bodies usable.",
                }
            )
        )
        self.env["matiamobility.ncr.decide.wizard.salvage.line"].create(
            dict(
                self._salvage_dict(product=tracked, qty=2.0, lot=lot),
                wizard_id=wizard.id,
            )
        )
        wizard.action_save_decision()
        self.assertEqual(ncr.salvage_line_ids.lot_id, lot)
        # Reopening resumes the saved lot.
        defaults = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .default_get(["salvage_line_ids"])
        )
        resumed = defaults.get("salvage_line_ids") or []
        self.assertEqual(len(resumed), 1)
        self.assertEqual(resumed[0][2].get("lot_id"), lot.id)
        wizard.action_submit_decision()
        self.assertEqual(ncr.salvage_line_ids.lot_id, lot)
        before = self._lot_dest_qty(tracked, lot)
        scrap = ncr.line_ids.mapped("scrap_id")
        scrap.action_validate()
        self.assertEqual(self._lot_dest_qty(tracked, lot) - before, 2.0)
        salvage = ncr.salvage_line_ids
        self.assertTrue(salvage.move_id.exists())
        self.assertEqual(
            salvage.move_id.move_line_ids.mapped("lot_id"), lot
        )

    def test_salvage_serial_requires_one_per_line(self):
        """Serial recovery is one unit per line, under the serial lot."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        serial = self._tracked_component(
            tracking="serial", name="Salvage Serial Body"
        )
        serial_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-SER-1", "product_id": serial.id}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        ncr.write(
            {"decision": "scrap", "decision_note": "Serial bodies usable."}
        )
        with self.assertRaisesRegex(UserError, "one unit at a time"):
            Salvage.create(
                dict(
                    self._salvage_dict(
                        product=serial, qty=2.0, lot=serial_lot
                    ),
                    ncr_id=ncr.id,
                )
            )
        line = Salvage.create(
            dict(
                self._salvage_dict(product=serial, qty=1.0, lot=serial_lot),
                ncr_id=ncr.id,
            )
        )
        ncr.action_decide()
        before = self._lot_dest_qty(serial, serial_lot)
        ncr.line_ids.mapped("scrap_id").action_validate()
        self.assertEqual(self._lot_dest_qty(serial, serial_lot) - before, 1.0)
        self.assertTrue(line.move_id.exists())
        self.assertEqual(
            line.move_id.move_line_ids.mapped("lot_id"), serial_lot
        )

    def test_salvage_serial_lot_unique_per_line(self):
        """One serial number, one recovered-parts line per NCR.

        The same serial lot is rejected on a second create (against
        an existing line and inside one batch) and on write (single
        and bulk), while two different serials are accepted. A
        lot-tracked product may split one lot over several lines.
        """
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Serial bodies usable."}
        )
        serial = self._tracked_component(
            tracking="serial", name="Salvage Unique Serial Body"
        )
        ser1 = self.env["stock.lot"].create(
            {"name": "SALVAGE-UNIQ-SER-1", "product_id": serial.id}
        )
        ser2 = self.env["stock.lot"].create(
            {"name": "SALVAGE-UNIQ-SER-2", "product_id": serial.id}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        first = Salvage.create(
            dict(
                self._salvage_dict(product=serial, qty=1.0, lot=ser1),
                ncr_id=ncr.id,
            )
        )
        with self.assertRaisesRegex(
            UserError, "one recovered-parts line per serial number"
        ):
            Salvage.create(
                dict(
                    self._salvage_dict(product=serial, qty=1.0, lot=ser1),
                    ncr_id=ncr.id,
                )
            )
        # Duplicate inside a single create batch: nothing is created.
        with self.assertRaisesRegex(
            UserError, "one recovered-parts line per serial number"
        ):
            Salvage.create(
                [
                    dict(
                        self._salvage_dict(
                            product=serial, qty=1.0, lot=ser2
                        ),
                        ncr_id=ncr.id,
                    ),
                    dict(
                        self._salvage_dict(
                            product=serial, qty=1.0, lot=ser2
                        ),
                        ncr_id=ncr.id,
                    ),
                ]
            )
        self.assertEqual(len(ncr.salvage_line_ids), 1)
        # A different serial number is fine.
        second = Salvage.create(
            dict(
                self._salvage_dict(product=serial, qty=1.0, lot=ser2),
                ncr_id=ncr.id,
            )
        )
        # Writing the first serial onto the second line is rejected.
        with self.assertRaisesRegex(
            UserError, "one recovered-parts line per serial number"
        ):
            second.write({"lot_id": ser1.id})
        self.assertEqual(second.lot_id, ser2)
        # Bulk write stamping one serial on both lines is rejected
        # and leaves both lines untouched.
        with self.assertRaisesRegex(
            UserError, "one recovered-parts line per serial number"
        ):
            (first | second).write({"lot_id": ser1.id})
        self.assertEqual(first.lot_id, ser1)
        self.assertEqual(second.lot_id, ser2)
        # Lot-tracked products may split one lot across lines.
        tracked = self._tracked_component(name="Salvage Split Lot Body")
        lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-SPLITABLE-LOT", "product_id": tracked.id}
        )
        Salvage.create(
            dict(
                self._salvage_dict(product=tracked, qty=1.0, lot=lot),
                ncr_id=ncr.id,
            )
        )
        Salvage.create(
            dict(
                self._salvage_dict(product=tracked, qty=1.0, lot=lot),
                ncr_id=ncr.id,
            )
        )

    def test_salvage_serial_qty_tolerance_and_dozen_execution(self):
        """Serial qty: tight 0.01 tolerance, quant lands as exactly 1.

        Fractional unit quantities are rejected; 0.0833 dozen
        (0.9996 units unrounded) counts as the one serial unit and
        executes as a quant of exactly 1.0 under the serial lot.
        """
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        serial = self._tracked_component(
            tracking="serial", name="Salvage Dozen Serial Body"
        )
        serial_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-DOZEN-SER", "product_id": serial.id}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        ncr.write(
            {"decision": "scrap", "decision_note": "Serial bodies usable."}
        )
        for bad_qty in (0.6, 1.4):
            with self.assertRaisesRegex(UserError, "one unit at a time"):
                Salvage.create(
                    dict(
                        self._salvage_dict(
                            product=serial, qty=bad_qty, lot=serial_lot
                        ),
                        ncr_id=ncr.id,
                    )
                )
        dozen = self.env.ref("uom.product_uom_dozen")
        line = Salvage.create(
            {
                "ncr_id": ncr.id,
                "product_id": serial.id,
                "lot_id": serial_lot.id,
                "product_uom_qty": 0.0833,
                "uom_id": dozen.id,
                "dest_location_id": self.warehouse.lot_stock_id.id,
            }
        )
        ncr.action_decide()
        before = self._lot_dest_qty(serial, serial_lot)
        ncr.line_ids.mapped("scrap_id").action_validate()
        self.assertEqual(self._lot_dest_qty(serial, serial_lot) - before, 1.0)
        self.assertTrue(line.move_id.exists())

    def test_salvage_lot_redecide_executes_on_validate(self):
        """A scrap re-decision after a cancelled repair carries its lot."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Try the harness swap.",
                "rework_instructions": "Swap the harness.",
                "rework_adverse_effect": "None expected.",
            }
        )
        ncr.action_decide()
        job = ncr.rework_job_ids.filtered(
            lambda rec: rec.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.action_cancel()
        tracked = self._tracked_component(name="Salvage Redecide Body")
        lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-REDECIDE-LOT", "product_id": tracked.id}
        )
        ncr.action_redecide(
            "scrap",
            {
                "decision_note": "Repair held; bodies scrapped.",
                "salvage_line_ids": [
                    self._salvage_dict(product=tracked, qty=2.0, lot=lot)
                ],
            },
        )
        self.assertEqual(ncr.salvage_line_ids.lot_id, lot)
        before = self._lot_dest_qty(tracked, lot)
        ncr.line_ids.mapped("scrap_id").action_validate()
        self.assertEqual(self._lot_dest_qty(tracked, lot) - before, 2.0)
        self.assertEqual(
            ncr.salvage_line_ids.move_id.move_line_ids.mapped("lot_id"), lot
        )

    def test_decide_scrap_salvage_executes_once_on_validate(self):
        """Decided salvage returns to stock when the scrap validates."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "scrap", "decision_note": "Beyond repair."}
        )
        ncr.action_decide(
            options={
                "salvage_line_ids": [self._salvage_dict(qty=2.0)]
            }
        )
        self.assertEqual(len(ncr.salvage_line_ids), 1)
        salvage = ncr.salvage_line_ids
        self.assertFalse(salvage.move_id)
        scrap = ncr.line_ids.mapped("scrap_id")
        self.assertEqual(len(scrap), 1)
        self.assertEqual(scrap.state, "draft")
        before = self._dest_qty()
        scrap.action_validate()
        self.assertEqual(scrap.state, "done")
        self.assertEqual(self._dest_qty() - before, 2.0)
        self.assertTrue(salvage.move_id.exists())
        self.assertEqual(salvage.move_id.state, "done")
        self.assertEqual(salvage.move_id.origin, ncr.name)
        self.assertEqual(
            salvage.move_id.location_dest_id, self.warehouse.lot_stock_id
        )
        # Idempotent: re-running the execution creates nothing twice
        # (the do_scrap hook itself only fires on the draft->done
        # transition, so the direct call is the re-run point here).
        moves = self.env["stock.move"].search(
            [("origin", "=", ncr.name), ("product_id", "=", self.component.id)]
        )
        ncr._execute_salvage_lines()
        self.assertEqual(
            self.env["stock.move"].search(
                [
                    ("origin", "=", ncr.name),
                    ("product_id", "=", self.component.id),
                ]
            ),
            moves,
        )
        self.assertEqual(self._dest_qty() - before, 2.0)
        # Locked after the scrap is done.
        with self.assertRaises(UserError):
            salvage.write({"product_uom_qty": 1.0})
        with self.assertRaises(UserError):
            self.env["matiamobility.ncr.salvage.line"].create(
                dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
            )

    def test_redecide_scrap_salvage_executes_on_validate(self):
        """A scrap re-decision after a cancelled repair carries salvage."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Try the harness swap.",
                "rework_instructions": "Swap the harness.",
                "rework_adverse_effect": "None expected.",
            }
        )
        ncr.action_decide()
        job = ncr.rework_job_ids.filtered(
            lambda rec: rec.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.action_cancel()
        ncr.action_redecide(
            "scrap",
            {
                "decision_note": "Repair held; bodies scrapped.",
                "salvage_line_ids": [self._salvage_dict(qty=2.0)],
            },
        )
        self.assertEqual(ncr.decision, "scrap")
        self.assertEqual(len(ncr.salvage_line_ids), 1)
        before = self._dest_qty()
        scrap = ncr.line_ids.mapped("scrap_id")
        scrap.action_validate()
        self.assertEqual(self._dest_qty() - before, 2.0)
        self.assertEqual(ncr.salvage_line_ids.move_id.state, "done")

    def test_non_scrap_decide_clears_saved_salvage(self):
        """Switching a saved scrap pick to another decision drops salvage."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        self.env["matiamobility.ncr.salvage.line"].create(
            dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
        )
        ncr.write({"decision": "return_stock"})
        ncr.action_decide()
        self.assertFalse(ncr.salvage_line_ids)

    def test_split_scrap_child_salvage_executes_return_child_clean(self):
        """Split 2 return + 2 scrap: only the scrap child returns bodies."""
        ncr = self._submitted_ncr(qty=4.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "split", "decision_note": "Split the batch."}
        )
        ncr.action_decide()
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        wizard.line_ids.qty_return_stock = 2.0
        wizard.line_ids.qty_scrap = 2.0
        self.env["matiamobility.ncr.split.wizard.salvage.line"].create(
            dict(self._salvage_dict(qty=2.0), wizard_id=wizard.id)
        )
        wizard.action_confirm_split()
        self.assertEqual(len(ncr.child_ids), 2)
        scrap_child = ncr.child_ids.filtered(
            lambda child: child.decision == "scrap"
        )
        return_child = ncr.child_ids.filtered(
            lambda child: child.decision == "return_stock"
        )
        self.assertEqual(len(scrap_child), 1)
        self.assertEqual(len(return_child), 1)
        self.assertEqual(len(scrap_child.salvage_line_ids), 1)
        self.assertFalse(return_child.salvage_line_ids)
        # Split children start submitted with no justification: each
        # child records its own decision note before it is decided
        # (same pattern as the lifecycle split tests).
        scrap_child.write({"decision_note": "Beyond repair."})
        scrap_child.action_decide()
        before = self._dest_qty()
        scrap_child.line_ids.mapped("scrap_id").action_validate()
        self.assertEqual(self._dest_qty() - before, 2.0)
        self.assertTrue(scrap_child.salvage_line_ids.move_id.exists())
        self.assertFalse(return_child.salvage_line_ids)

    def test_split_salvage_without_scrap_slice_is_rejected(self):
        """Salvage rows need a scrap distribution on the split wizard."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "split", "decision_note": "Split the batch."}
        )
        ncr.action_decide()
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        wizard.line_ids.qty_return_stock = 2.0
        self.env["matiamobility.ncr.split.wizard.salvage.line"].create(
            dict(self._salvage_dict(qty=1.0), wizard_id=wizard.id)
        )
        with self.assertRaisesRegex(UserError, "Recovered"):
            wizard.action_confirm_split()

    def test_salvageless_scrap_validates_as_before(self):
        """A scrap decision without recovered parts behaves as before."""
        ncr = self._submitted_ncr(qty=1.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "scrap", "decision_note": "Beyond repair."}
        )
        ncr.action_decide()
        self.assertFalse(ncr.salvage_line_ids)
        scrap = ncr.line_ids.mapped("scrap_id")
        scrap.action_validate()
        self.assertEqual(scrap.state, "done")

    def test_decide_wizard_save_persists_salvage_until_submit(self):
        """Wizard Save keeps salvage on the NCR; Submit records it."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "scrap",
                    "decision_note": "Bodies usable.",
                }
            )
        )
        self.env["matiamobility.ncr.decide.wizard.salvage.line"].create(
            dict(self._salvage_dict(qty=1.0), wizard_id=wizard.id)
        )
        wizard.action_save_decision()
        self.assertEqual(ncr.decision, "scrap")
        self.assertEqual(len(ncr.salvage_line_ids), 1)
        # Reopening resumes the saved recovered parts.
        defaults = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .default_get(["salvage_line_ids"])
        )
        self.assertEqual(len(defaults.get("salvage_line_ids") or []), 1)
        wizard.action_submit_decision()
        self.assertEqual(ncr.state, "decided")
        self.assertEqual(len(ncr.salvage_line_ids), 1)
        self.assertEqual(ncr.salvage_line_ids.product_uom_qty, 1.0)

    def test_salvage_bulk_write_cannot_exceed_ceiling(self):
        """Bulk write A=1,B=1 -> qty=2 against a ceiling of 3 is rejected.

        Each line alone would pass against the other's OLD value
        (1 + 2 <= 3); the grouped check must use the NEW values
        (2 + 2 > 3) and leave both lines untouched.
        """
        ncr = self._submitted_ncr(qty=3.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        first = Salvage.create(
            dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
        )
        second = Salvage.create(
            dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
        )
        with self.assertRaisesRegex(UserError, "exceeds"):
            (first | second).write({"product_uom_qty": 2.0})
        self.assertEqual(first.product_uom_qty, 1.0)
        self.assertEqual(second.product_uom_qty, 1.0)

    def test_salvage_ceiling_honors_bom_denominator_and_uom(self):
        """BOM yields 1 component per 2 units; dozen entry converts."""
        parent = self.env["product.product"].create(
            {"name": "Salvage Dozen Parent", "is_storable": True}
        )
        self.env["stock.quant"]._update_available_quantity(
            parent, self.warehouse.lot_stock_id, 10.0
        )
        self.env["mrp.bom"].create(
            {
                "product_tmpl_id": parent.product_tmpl_id.id,
                "product_qty": 2.0,
                "product_uom_id": parent.uom_id.id,
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.component.id,
                            "product_qty": 1.0,
                            "product_uom_id": self.component.uom_id.id,
                        },
                    )
                ],
            }
        )
        values = self._ncr_values(qty=4.0)
        values["line_ids"] = [
            (
                0,
                0,
                {
                    "product_id": parent.id,
                    "product_uom_qty": 4.0,
                    "uom_id": parent.uom_id.id,
                    "origin_location_id": (
                        self.warehouse.lot_stock_id.id
                    ),
                },
            )
        ]
        ncr = self.env["matiamobility.ncr"].create(values)
        ncr.action_submit()
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        dozen = self.env.ref("uom.product_uom_dozen")
        # Ceiling: 4 units / 2 per BOM * 1 component = 2 units.
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        with self.assertRaisesRegex(UserError, "exceeds"):
            Salvage.create(
                {
                    "ncr_id": ncr.id,
                    "product_id": self.component.id,
                    "product_uom_qty": 0.25,
                    "uom_id": dozen.id,
                    "dest_location_id": self.warehouse.lot_stock_id.id,
                }
            )
        # 0.16 dozen = 1.92 units <= 2 ceiling: admissible.
        line = Salvage.create(
            {
                "ncr_id": ncr.id,
                "product_id": self.component.id,
                "product_uom_qty": 0.16,
                "uom_id": dozen.id,
                "dest_location_id": self.warehouse.lot_stock_id.id,
            }
        )
        self.assertEqual(line.product_uom_qty, 0.16)
        # +0.02 dozen (0.24 units) would cross the ceiling.
        with self.assertRaisesRegex(UserError, "exceeds"):
            Salvage.create(
                {
                    "ncr_id": ncr.id,
                    "product_id": self.component.id,
                    "product_uom_qty": 0.02,
                    "uom_id": dozen.id,
                    "dest_location_id": self.warehouse.lot_stock_id.id,
                }
            )

    def test_salvage_lot_prefilled_from_rework_removed_lot(self):
        """A known removed lot is suggested; ambiguous lots stay blank.

        The suggestion comes from the NCR's rework consumption lines
        (removed product + removed lot), never from the parent batch
        lot. With one unique removed lot the product onchange fills
        it on the real line and both wizard lines; with two removed
        lots it stays empty for the user to pick.
        """
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Try the harness swap.",
                "rework_instructions": "Swap the harness.",
                "rework_adverse_effect": "None expected.",
            }
        )
        ncr.action_decide()
        job = ncr.rework_job_ids.filtered(
            lambda rec: rec.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        tracked = self._tracked_component()
        known_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-PREFILL-LOT", "product_id": tracked.id}
        )
        ReworkLine = self.env["matiamobility.ncr.rework.line"]

        def _removed_line(lot):
            return ReworkLine.with_context(ncr_migration=True).create(
                {
                    "job_id": job.id,
                    "product_id": tracked.id,
                    "product_uom_qty": 1.0,
                    "uom_id": tracked.uom_id.id,
                    "removed_mode": "scrap",
                    "removed_product_id": tracked.id,
                    "removed_product_uom_qty": 1.0,
                    "removed_uom_id": tracked.uom_id.id,
                    "removed_lot_id": lot.id,
                }
            )

        _removed_line(known_lot)
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        line = Salvage.new({"ncr_id": ncr.id})
        line.product_id = tracked
        line._onchange_product_id()
        self.assertEqual(line.lot_id, known_lot)
        decide_wizard = self.env["matiamobility.ncr.decide.wizard"].create(
            {"ncr_id": ncr.id}
        )
        decide_line = self.env[
            "matiamobility.ncr.decide.wizard.salvage.line"
        ].new({"wizard_id": decide_wizard.id})
        decide_line.product_id = tracked
        decide_line._onchange_product_id()
        self.assertEqual(decide_line.lot_id, known_lot)
        split_wizard = self.env["matiamobility.ncr.split.wizard"].create(
            {"ncr_id": ncr.id}
        )
        split_line = self.env[
            "matiamobility.ncr.split.wizard.salvage.line"
        ].new({"wizard_id": split_wizard.id})
        split_line.product_id = tracked
        split_line._onchange_product_id()
        self.assertEqual(split_line.lot_id, known_lot)
        # The same removed lot on several rework lines is still the
        # one unique value and keeps being suggested.
        _removed_line(known_lot)
        repeated = Salvage.new({"ncr_id": ncr.id})
        repeated.product_id = tracked
        repeated._onchange_product_id()
        self.assertEqual(repeated.lot_id, known_lot)
        # A second removed lot makes the suggestion ambiguous.
        other_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-PREFILL-LOT-2", "product_id": tracked.id}
        )
        _removed_line(other_lot)
        ambiguous = Salvage.new({"ncr_id": ncr.id})
        ambiguous.product_id = tracked
        ambiguous._onchange_product_id()
        self.assertFalse(ambiguous.lot_id)
        # The parent batch lot is never suggested: a filled parent
        # lot with no removed lot for this component stays blank.
        parent_lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-PARENT-LOT", "product_id": self.product.id}
        )
        ncr.line_ids.with_context(ncr_migration=True).write(
            {"lot_id": parent_lot.id}
        )
        other_tracked = self._tracked_component(
            name="Salvage Prefill Other Body"
        )
        self.assertFalse(ncr._salvage_lot_suggestion(other_tracked))
        # A removed lot belonging to another product never suggests.
        ReworkLine.with_context(ncr_migration=True).create(
            {
                "job_id": job.id,
                "product_id": other_tracked.id,
                "product_uom_qty": 1.0,
                "uom_id": other_tracked.uom_id.id,
                "removed_mode": "scrap",
                "removed_product_id": other_tracked.id,
                "removed_product_uom_qty": 1.0,
                "removed_uom_id": other_tracked.uom_id.id,
                "removed_lot_id": known_lot.id,
            }
        )
        self.assertFalse(ncr._salvage_lot_suggestion(other_tracked))

    def test_split_salvage_copies_lot_to_scrap_child(self):
        """Split confirm carries the wizard lot onto the scrap child."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "split", "decision_note": "Split the batch."}
        )
        ncr.action_decide()
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        wizard.line_ids.qty_scrap = 2.0
        tracked = self._tracked_component()
        lot = self.env["stock.lot"].create(
            {"name": "SALVAGE-SPLIT-LOT", "product_id": tracked.id}
        )
        self.env["matiamobility.ncr.split.wizard.salvage.line"].create(
            dict(
                self._salvage_dict(product=tracked, qty=1.0, lot=lot),
                wizard_id=wizard.id,
            )
        )
        wizard.action_confirm_split()
        scrap_child = ncr.child_ids.filtered(
            lambda child: child.decision == "scrap"
        )
        self.assertEqual(len(scrap_child), 1)
        self.assertEqual(len(scrap_child.salvage_line_ids), 1)
        self.assertEqual(scrap_child.salvage_line_ids.lot_id, lot)

    def test_salvage_execution_failure_isolated_per_line(self):
        """One failing line neither blocks nor phantoms the other line.

        The failing line is created first (lowest id, executed
        first): its product becomes lot-tracked after saving while
        the line carries no lot, so the execution re-check (tracked
        product without a lot) rejects it inside its savepoint.
        The healthy line still returns to stock, the failing line
        leaves no phantom quantity and no stamp, and nothing raises.
        """
        comp2 = self.env["product.product"].create(
            {"name": "Salvage Second Body", "is_storable": True}
        )
        bom = self.env["mrp.bom"].search(
            [("product_tmpl_id", "=", self.product.product_tmpl_id.id)],
            limit=1,
        )
        self.assertTrue(bom, "The parent BOM must exist.")
        bom.write(
            {
                "bom_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": comp2.id,
                            "product_qty": 1.0,
                            "product_uom_id": comp2.uom_id.id,
                        },
                    )
                ]
            }
        )
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        Salvage = self.env["matiamobility.ncr.salvage.line"]
        failing = Salvage.create(
            dict(
                self._salvage_dict(product=comp2, qty=1.0), ncr_id=ncr.id
            )
        )
        healthy = Salvage.create(
            dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
        )
        ncr.action_decide()
        comp2.write({"tracking": "lot"})
        before_ok = self._dest_qty()
        before_bad = self._dest_qty(comp2)
        ncr._execute_salvage_lines()
        self.assertEqual(self._dest_qty() - before_ok, 1.0)
        self.assertEqual(self._dest_qty(comp2) - before_bad, 0.0)
        self.assertTrue(healthy.move_id.exists())
        self.assertFalse(failing.move_id)

    def test_plain_write_leaving_scrap_clears_salvage(self):
        """Plain decision write away from scrap drops recovered parts."""
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        self.env["matiamobility.ncr.salvage.line"].create(
            dict(self._salvage_dict(qty=1.0), ncr_id=ncr.id)
        )
        ncr.write({"decision": "return_stock"})
        self.assertFalse(ncr.salvage_line_ids)

    def test_decide_wizard_prefill_resumes_decided_salvage(self):
        """Reopening the wizard after a scrap decide resumes saved parts."""
        ncr = self._submitted_ncr(qty=2.0)
        self._tag_containment(ncr)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        ncr.action_decide(
            options={"salvage_line_ids": [self._salvage_dict(qty=1.0)]}
        )
        defaults = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .default_get(["salvage_line_ids"])
        )
        self.assertEqual(len(defaults.get("salvage_line_ids") or []), 1)

    def test_wizard_salvage_available_products_are_bom_components(self):
        """Decide/split wizard pickers list only BOM components.

        Both transient salvage lines derive ``available_product_ids``
        from the parent NCR's batch products (the same helper as the
        real salvage line): a BOM component is listed, an outsider is
        not, and a BOM-less batch product yields an empty list.
        """
        ncr = self._submitted_ncr(qty=2.0)
        decide_wizard = self.env["matiamobility.ncr.decide.wizard"].create(
            {"ncr_id": ncr.id, "decision": "scrap"}
        )
        decide_line = self.env[
            "matiamobility.ncr.decide.wizard.salvage.line"
        ].create(dict(self._salvage_dict(qty=1.0), wizard_id=decide_wizard.id))
        self.assertEqual(
            set(decide_line.available_product_ids.ids), {self.component.id}
        )
        self.assertNotIn(
            self.outsider.id, decide_line.available_product_ids.ids
        )
        split_wizard = self.env["matiamobility.ncr.split.wizard"].create(
            {"ncr_id": ncr.id}
        )
        split_line = self.env[
            "matiamobility.ncr.split.wizard.salvage.line"
        ].create(dict(self._salvage_dict(qty=1.0), wizard_id=split_wizard.id))
        self.assertEqual(
            set(split_line.available_product_ids.ids), {self.component.id}
        )
        self.assertNotIn(self.outsider.id, split_line.available_product_ids.ids)
        # The real salvage line shares the same helper.
        real_line = self.env["matiamobility.ncr.salvage.line"].new(
            {"ncr_id": ncr.id}
        )
        self.assertEqual(
            set(real_line.available_product_ids.ids), {self.component.id}
        )
        # A BOM-less batch product yields no recoverable components.
        bomless = self.env["product.product"].create(
            {"name": "Salvage Bomless Unit", "is_storable": True}
        )
        values = self._ncr_values(qty=1.0)
        values["line_ids"] = [
            (
                0,
                0,
                {
                    "product_id": bomless.id,
                    "product_uom_qty": 1.0,
                    "uom_id": bomless.uom_id.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                },
            )
        ]
        draft = self.env["matiamobility.ncr"].create(values)
        bomless_decide = self.env[
            "matiamobility.ncr.decide.wizard"
        ].create({"ncr_id": draft.id, "decision": "scrap"})
        bomless_decide_line = self.env[
            "matiamobility.ncr.decide.wizard.salvage.line"
        ].create(
            dict(self._salvage_dict(qty=1.0), wizard_id=bomless_decide.id)
        )
        self.assertFalse(bomless_decide_line.available_product_ids)
        bomless_split = self.env["matiamobility.ncr.split.wizard"].create(
            {"ncr_id": draft.id}
        )
        bomless_split_line = self.env[
            "matiamobility.ncr.split.wizard.salvage.line"
        ].create(
            dict(self._salvage_dict(qty=1.0), wizard_id=bomless_split.id)
        )
        self.assertFalse(bomless_split_line.available_product_ids)
