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

    def _salvage_dict(self, product=None, qty=1.0, dest=None):
        product = product or self.component
        return {
            "product_id": product.id,
            "product_uom_qty": qty,
            "uom_id": product.uom_id.id,
            "dest_location_id": (
                (dest or self.warehouse.lot_stock_id).id
            ),
        }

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

    def test_salvage_rejects_lot_tracked_product(self):
        """Lot/serial tracked components cannot be recovered (no lot field)."""
        ncr = self._submitted_ncr(qty=2.0)
        ncr.write(
            {"decision": "scrap", "decision_note": "Bodies usable."}
        )
        tracked = self.env["product.product"].create(
            {
                "name": "Salvage Tracked Body",
                "is_storable": True,
                "tracking": "lot",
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
        # The tracked product is a real BOM component here, so only
        # the lot rule can reject it.
        with self.assertRaisesRegex(UserError, "lot or serial tracked"):
            self.env["matiamobility.ncr.salvage.line"].create(
                dict(
                    self._salvage_dict(product=tracked, qty=1.0),
                    ncr_id=ncr.id,
                )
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

    def test_salvage_execution_failure_isolated_per_line(self):
        """One failing line neither blocks nor phantoms the other line.

        The failing line is created first (lowest id, executed
        first): its product becomes lot-tracked after saving, so
        the execution re-check rejects it inside its savepoint.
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
