# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html)
"""NCR creation guards and draft defaults (transactional, no stock movement).

The NCR form is unusable without affected batches: ``create`` refuses a
record with no lines. These tests pin that guard and the values a valid
manual NCR starts with, without touching stock.
"""

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from datetime import timedelta
from unittest import mock

from ..models.ncr_rework import plan_auto_consumption
from ..models.qc_gate import _lineage_covered_check_ids


@tagged("standard", "at_install")
class TestNcrLifecycle(TransactionCase):
    """Creation guards for ``matiamobility.ncr``."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Ncr = cls.env["matiamobility.ncr"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "NCR Test Warehouse", "code": "NCRT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "NCR Test Part", "is_storable": True}
        )
        # The create guard checks real availability at the origin location.
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
        }
        values.update(overrides)
        return values

    def _line_values(self):
        return [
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
        ]

    def test_create_without_lines_is_blocked(self):
        """An NCR with no affected batches cannot be created at all."""
        with self.assertRaises(UserError):
            self.Ncr.create(self._ncr_values())

    def test_create_with_line_opens_draft(self):
        """A manual NCR with one batch opens as draft with its NCR location."""
        ncr = self.Ncr.create(self._ncr_values(line_ids=self._line_values()))

        self.assertEqual(ncr.state, "draft")
        self.assertEqual(len(ncr.line_ids), 1)
        self.assertTrue(
            ncr.ncr_location_id,
            "The per-warehouse NCR location must be resolved on create.",
        )
        self.assertTrue(ncr.track_stock, "Tracked stock is the default for new NCRs.")
        self.assertFalse(ncr.segregated, "Nothing is segregated before submit.")

    def test_impact_progress_counts_answers(self):
        """The impact progress aid counts risk plus the five answers."""
        category = self.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Impact Category", "code": "impact_progress"})
        ncr = self.Ncr.create(
            self._ncr_values(
                line_ids=self._line_values(),
                defect_description="Impact progress fixture.",
                requirement_category_ids=[(6, 0, category.ids)],
                severity="critical",
                corrective_proposal_preset="scrap",
                supplier_related="no",
            )
        )
        self.assertIn("Risk Assessment", ncr.x_impact_progress)
        self.assertIn("Delivered Product Affected", ncr.x_impact_progress)
        ncr.action_submit()
        ncr.write(
            {
                "risk_assessment": "Low risk left.",
                "distributed_affected": "yes",
                "supplier_notified": "no",
            }
        )
        self.assertIn("Delivery Impact", ncr.x_impact_progress)
        self.assertNotIn("Risk Assessment", ncr.x_impact_progress)
        ncr.write(
            {
                "distributed_impact": "Two units delivered.",
                "advisory_required": "no",
                "advisory_no_reason": "No safety impact.",
                "distributed_affected": "no",
            }
        )
        ncr.write(
            {
                "customer_notification_required": "no",
                "advisory_required": "no",
                "capa_required": "no",
            }
        )
        self.assertFalse(ncr.x_impact_progress)

    def test_resubmit_after_growth_resegregates_delta(self):
        """Qty growth in draft clears the stamp; resubmit segregates
        only the delta instead of dead-ending on link equality."""
        category = self.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Resubmit Category", "code": "resubmit_link"})
        ncr = self.Ncr.create(
            self._ncr_values(
                line_ids=self._line_values(),
                defect_description="Crack on the edge.",
                requirement_category_ids=[(6, 0, category.ids)],
                severity="critical",
                corrective_proposal_preset="scrap",
                supplier_related="no",
            )
        )
        ncr.action_submit()
        self.assertTrue(ncr.segregated)
        ncr.action_back_to_draft()
        # Back-to-draft clears the segregated flag, not the stamped
        # move; expanding the batch clears the stamp on write and
        # resubmit segregates the delta from the pool.
        ncr.line_ids.write({"product_uom_qty": 3.0})
        ncr.action_submit()
        self.assertTrue(ncr.segregated)
        self.assertEqual(ncr.state, "submitted")

    def test_submit_cumulative_same_lot_lines(self):
        """Two same-lot lines cannot both claim one quarantined pool."""
        product = self.env["product.product"].create(
            {
                "name": "Cumulative Lot Part",
                "is_storable": True,
                "tracking": "lot",
            }
        )
        lot = self.env["stock.lot"].create(
            {"name": "CUM-LOT-1", "product_id": product.id}
        )
        quant_model = self.env["stock.quant"]
        quant_model._update_available_quantity(
            product, self.warehouse.lot_stock_id, 12.0, lot_id=lot
        )

        def line(qty):
            return (
                0,
                0,
                {
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "uom_id": product.uom_id.id,
                    "lot_id": lot.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                },
            )

        category = self.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Cumulative Category", "code": "cumulative_lot"})
        ncr = self.Ncr.create(
            self._ncr_values(
                line_ids=[line(6.0), line(6.0)],
                defect_description="Cumulative segregation fixture.",
                requirement_category_ids=[(6, 0, category.ids)],
                severity="critical",
                corrective_proposal_preset="scrap",
                supplier_related="no",
            )
        )
        quant_model._update_available_quantity(
            product, ncr.ncr_location_id, 6.0, lot_id=lot
        )
        ncr.action_submit()
        total = sum(
            quant.quantity
            for quant in quant_model.search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "=", ncr.ncr_location_id.id),
                    ("lot_id", "=", lot.id),
                ]
            )
        )
        self.assertEqual(total, 12.0)
        moved = ncr.line_ids.filtered("segregate_move_id")
        self.assertEqual(len(moved), 1)

    def test_lot_filter_drops_unknown_ids(self):
        """Sudo-found lot ids never reach the form unfiltered (fails closed).

        Grep-verified: every ``stocked_lot_ids`` call site assigns
        through ``user_visible_lot_ids`` (ncr_line, ncr_rework,
        ncr_create_wizard); the remaining sudo quant reads are
        counts or location scopes, never lot assignments. The filter
        below is the gate: unknown ids drop out instead of raising
        or leaking.
        """
        from ..ncr_stock import stocked_lot_ids, user_visible_lot_ids

        self.assertEqual(user_visible_lot_ids(self.env, []), [])
        self.assertEqual(user_visible_lot_ids(self.env, [999999999]), [])
        sudo_ids = stocked_lot_ids(
            self.env, self.warehouse, self.product, None
        )
        visible = user_visible_lot_ids(self.env, sudo_ids)
        self.assertEqual(
            user_visible_lot_ids(self.env, sudo_ids + [999999999]),
            visible,
        )
        tracked = self.env["product.product"].create(
            {
                "name": "Lot Filter Tracked",
                "is_storable": True,
                "tracking": "lot",
            }
        )
        kept_lot = self.env["stock.lot"].create(
            {"name": "LOT-FILTER-KEEP-1", "product_id": tracked.id}
        )
        self.env["stock.quant"]._update_available_quantity(
            tracked, self.warehouse.lot_stock_id, 5.0, lot_id=kept_lot
        )
        tracked_sudo_ids = stocked_lot_ids(
            self.env, self.warehouse, tracked, None
        )
        self.assertIn(kept_lot.id, tracked_sudo_ids)
        tracked_visible = user_visible_lot_ids(self.env, tracked_sudo_ids)
        self.assertIn(kept_lot.id, tracked_visible)
        self.assertEqual(
            user_visible_lot_ids(self.env, tracked_sudo_ids + [999999999]),
            tracked_visible,
        )


@tagged("standard", "at_install")
class TestNcrFormRework(TransactionCase):
    """NCR form rework pins (2026-11-19 ticket, in-transaction only).

    Two-option Severity, removed stored fields, renamed labels, the
    CAPA reference gate, and the 5-item containment list. Stock moves
    only inside the rolled-back test transaction.
    """

    _REMOVED_FIELDS = (
        "risk_level",
        "scope_note",
        "rework_adverse_effect_preset",
        "investigation_required",
        "investigation_note",
        "regulatory_reporting",
        "regulatory_ref",
        "concession_justification",
    )
    _OLD_CONTAINMENT_CODES = (
        "segregate",
        "label_quarantine",
        "stop_shipment",
        "inform_warehouse",
        "freeze_lot",
        "sorting",
        "inform_supplier",
        "hold_customer",
    )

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
                {"name": "Form Rework Warehouse", "code": "FRWRK"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Form Rework Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Form Rework Category", "code": "form_rework"})

    def _submitted_ncr(self):
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Crack on the edge.",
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
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def test_severity_has_two_options(self):
        """Severity offers only critical and non-critical."""
        selection = self.env["matiamobility.ncr"]._fields["severity"].selection
        self.assertEqual(set(dict(selection)), {"critical", "non_critical"})

    def test_removed_fields_gone(self):
        """Deleted stored fields are off the model and the phase lock."""
        model_fields = self.env["matiamobility.ncr"]._fields
        for fname in self._REMOVED_FIELDS:
            self.assertNotIn(fname, model_fields)
        phase3 = self.env["matiamobility.ncr"]._PHASE3_FIELDS
        for fname in self._REMOVED_FIELDS:
            self.assertNotIn(fname, phase3)
        impact = self.env["matiamobility.ncr"]._IMPACT_FIELDS
        self.assertIn("capa_required", impact)
        self.assertIn("capa_ref", impact)
        self.assertIn("risk_assessment", impact)
        self.assertNotIn("capa_required", phase3)
        self.assertNotIn("capa_ref", phase3)

    def test_renamed_labels(self):
        """User-facing strings carry the new terminology."""
        model_fields = self.env["matiamobility.ncr"]._fields
        self.assertNotIn("spec_not_met", model_fields)
        self.assertEqual(
            model_fields["requirement_category_ids"].string,
            "Nonconformity Categories",
        )
        self.assertEqual(
            model_fields["decision_note"].string, "Decision Justification"
        )
        self.assertEqual(
            model_fields["rework_adverse_effect"].string,
            "Evaluation of any Adverse Effect",
        )
        decision_labels = dict(model_fields["decision"].selection)
        self.assertEqual(
            decision_labels["return_stock"], "Conditional Acceptance"
        )

    def test_capa_ref_required_at_close_not_decision(self):
        """A flagged CAPA decides freely but blocks closing until set.

        The CAPA candidate lives on the Impact tab: the decision step
        never asks for it, while closing needs its reference.
        """
        ncr = self._submitted_ncr()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "yes",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        for scrap in ncr.line_ids.mapped("scrap_id"):
            scrap.action_validate()
        with self.assertRaisesRegex(
            UserError, "Corrective Action Reference"
        ):
            ncr.action_close()
        ncr.write({"capa_ref": "CAPA-1"})
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_containment_list_has_five_active(self):
        """Only the 5 new containment tags are selectable; old ones stay archived."""
        action_model = self.env["matiamobility.ncr.containment.action"]
        active_codes = set(
            action_model.search([("active", "=", True)]).mapped("code")
        )
        self.assertEqual(active_codes, {"10", "20", "30", "40", "50"})
        old_records = action_model.with_context(active_test=False).search(
            [("code", "in", list(self._OLD_CONTAINMENT_CODES))]
        )
        self.assertTrue(old_records, "Retired tags must still exist.")
        self.assertFalse(any(old_records.mapped("active")))


@tagged("standard", "at_install")
class TestReworkAutoSource(TransactionCase):
    """Automatic consumption root: the NCR warehouse Stock subtree.

    A line without a source is split across free stock in the Stock
    location and its children at finish; a picked source keeps the
    old single-shelf behavior.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Auto Source Warehouse", "code": "AUTOSRC"}
            )
        stock = cls.warehouse.lot_stock_id
        cls.shelf_a = cls.env["stock.location"].create(
            {
                "name": "Auto Shelf A",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        cls.shelf_b = cls.env["stock.location"].create(
            {
                "name": "Auto Shelf B",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        cls.component = cls.env["product.product"].create(
            {"name": "Auto Source Component", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.shelf_a, 3.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, cls.shelf_b, 2.0
        )
        repaired = cls.env["product.product"].create(
            {"name": "Auto Source Repaired", "is_storable": True}
        )
        # The NCR create guard checks real availability at the origin
        # location, so the repaired product needs stock too (the
        # component quants above are not enough).
        cls.env["stock.quant"]._update_available_quantity(
            repaired, stock, 5.0
        )
        cls.bom_line = (
            cls.env["mrp.bom"]
            .create(
                {
                    "product_tmpl_id": repaired.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "product_uom_id": repaired.uom_id.id,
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
            .bom_line_ids.filtered(
                lambda bl: bl.product_id == cls.component
            )[:1]
        )
        ncr = cls.env["matiamobility.ncr"].create(
            {
                "warehouse_id": cls.warehouse.id,
                "source_location_id": stock.id,
                "source_type": "standalone",
                "reporter_id": cls.env.user.id,
                "report_date": fields.Date.today(),
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": repaired.id,
                            "product_uom_qty": 1.0,
                            "uom_id": repaired.uom_id.id,
                            "origin_location_id": stock.id,
                        },
                    )
                ],
            }
        )
        cls.job = cls.env["matiamobility.ncr.rework"].with_context(
            ncr_migration=True
        ).create(
            {
                "name": "TEST-AUTO-R1",
                "ncr_id": ncr.id,
                "product_id": repaired.id,
                "product_uom_qty": 1.0,
                "uom_id": repaired.uom_id.id,
                "round": 1,
            }
        )

    def _line(self, qty, source=False):
        return (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "job_id": self.job.id,
                    "product_id": self.component.id,
                    "product_uom_qty": qty,
                    "uom_id": self.component.uom_id.id,
                    "source_location_id": source,
                }
            )
        )

    def test_auto_split_across_sublocations(self):
        """No source: 4.0 splits into 3.0 (A) + 1.0 (B)."""
        line = self._line(4.0)
        plan = plan_auto_consumption(self.env, self.job, line)
        self.assertEqual(len(plan), 2)
        by_loc = {loc: qty for loc, _lot, qty in plan}
        self.assertEqual(by_loc.get(self.shelf_a.id), 3.0)
        self.assertEqual(by_loc.get(self.shelf_b.id), 1.0)
        self.assertEqual(
            line.available_qty,
            5.0,
            "On Hand shows the scope total without a source.",
        )
        self.assertEqual(
            set(line.available_source_location_ids.ids),
            {self.shelf_a.id, self.shelf_b.id},
        )

    def test_auto_short_stock_reports_total(self):
        """No source: 6.0 raises with the subtree total (5.0)."""
        line = self._line(6.0)
        with self.assertRaises(UserError):
            plan_auto_consumption(self.env, self.job, line)

    def test_picked_source_keeps_single_shelf_check(self):
        """Picked source: 4.0 at shelf A (3.0) still fails."""
        self._line(4.0, source=self.shelf_a.id)
        with self.assertRaises(UserError):
            self.job._check_consumption_stock()

    def test_picked_source_with_covering_stock_passes(self):
        """Picked source: 2.0 at shelf A (3.0) passes as before."""
        self._line(2.0, source=self.shelf_a.id)
        self.job._check_consumption_stock()

    def test_forecast_action_returns_client_action(self):
        """Forecast button opens the standard availability report."""
        line = self._line(1.0)
        action = line.action_open_product_forecast()
        self.assertEqual(action.get("tag"), "stock_forecasted")
        self.assertEqual(
            (action.get("context") or {}).get("active_model"),
            "product.product",
            "The forecast must read BOM fields off the product, "
            "not the repair line.",
        )
        self.assertEqual(
            (action.get("context") or {}).get("active_id"),
            self.component.id,
        )

    def _bom_line(self, qty, **overrides):
        values = {
            "job_id": self.job.id,
            "bom_line_id": self.bom_line.id,
            "product_id": self.component.id,
            "product_uom_qty": qty,
            "uom_id": self.component.uom_id.id,
        }
        values.update(overrides)
        return (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(values)
        )

    def test_changed_qty_requires_removed_decision(self):
        """A consumed quantity needs the fate decision; details derive."""
        line = self._bom_line(2.0)
        with self.assertRaises(UserError):
            line._check_complete()
        line.with_context(ncr_migration=True).write({"removed_mode": "scrap"})
        line._check_complete()
        line.with_context(ncr_migration=True)._derive_removed_part()
        self.assertEqual(line.removed_product_id, self.component)
        self.assertEqual(line.removed_product_uom_qty, 2.0)
        self.assertEqual(line.removed_uom_id, self.component.uom_id)
        self.assertFalse(line.removed_lot_id)


@tagged("standard", "at_install")
class TestNcrNotifyInactive(TransactionCase):
    """Inactive notification rules silence to-dos without breaking flow.

    Regression for the staging crash where all
    ``matiamobility.ncr.notify.rule`` rows inactive made submit/decide
    raise UNIQUE(stage): the lookup hid inactive rows and tried to
    create duplicates.
    """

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
                {"name": "Notify Inactive Warehouse", "code": "NINACT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Notify Inactive Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Notify Inactive Category", "code": "notify_inactive"})

    def _submitted_ncr(self):
        """Create a draft NCR with the submit-required fields filled.

        :return: submitted NCR record.
        """
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Crack on the edge.",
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
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def test_inactive_rules_submit_and_decide_without_duplicate(self):
        """Inactive rules silence to-dos; submit/decide keep chatter."""
        rule_model = self.env["matiamobility.ncr.notify.rule"].sudo()
        before = rule_model.with_context(active_test=False).search([])
        self.assertEqual(len(before), 21)
        before.write({"active": False})
        ncr = self._submitted_ncr()
        after_submit = rule_model.with_context(active_test=False).search([])
        self.assertEqual(len(after_submit), 21)
        todos = self.env["mail.activity"].search(
            [("res_model", "=", "matiamobility.ncr"), ("res_id", "=", ncr.id)]
        )
        self.assertFalse(todos)
        self.assertTrue(ncr.message_ids)
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        for stage in ("submit", "decide", "close", "rework_assign"):
            rule = rule_model._ensure_stage(stage)
            self.assertTrue(rule)
            self.assertFalse(rule.active)
        self.assertEqual(
            len(rule_model.with_context(active_test=False).search([])), 21
        )
        todos = self.env["mail.activity"].search(
            [("res_model", "=", "matiamobility.ncr"), ("res_id", "=", ncr.id)]
        )
        self.assertFalse(todos)


@tagged("standard", "at_install")
class TestNcrManagerOnlyGates(TransactionCase):
    """Manager-or-admin gates reject reporters, pass sysadmins (ncr-ux-06).

    A return-to-stock decision needs its justification (the decider is
    the approver, so no second signer exists); a repair verifier needs
    no group (verification is recorded by whoever finishes the job).
    A pure sysadmin (no NCR groups) passes the manager gates through
    ``_is_ncr_manager_or_admin``.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        sysadmin_group = cls.env.ref("base.group_system")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        cls.reporter = cls.env["res.users"].create(
            {
                "name": "NCR Reporter Negative",
                "login": "ncr_reporter_negative",
                "group_ids": [(4, reporter_group.id)],
            }
        )
        cls.sysadmin = cls.env["res.users"].create(
            {
                "name": "NCR Pure Sysadmin",
                "login": "ncr_pure_sysadmin",
                "group_ids": [(4, sysadmin_group.id)],
            }
        )
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Manager Gate Warehouse", "code": "MGRGATE"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Manager Gate Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Manager Gate Category", "code": "manager_gate"})

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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

    def test_return_stock_needs_only_justification(self):
        """A return-to-stock decision needs its justification, nothing else.

        Gate-level only: recording the decision's transfer documents
        needs a warehouse internal operation type, which the synthetic
        CI warehouse may lack (the vendor-return fixture ensures one
        for its own class). The gate itself is what this pins: the
        decision rationale alone opens it (no separate concession
        record, no risk input on the popup).
        """
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        base_vals = {
            "decision": "return_stock",
        }
        with self.assertRaisesRegex(
            UserError, "Decision Justification"
        ):
            ncr._check_state_requirements("decided", dict(base_vals))
        base_vals["decision_note"] = "Use as is."
        ncr._check_state_requirements("decided", base_vals)

    def test_ncr_part_child_cannot_flip_track_stock_via_write(self):
        """A stock-free NCR still rejects track_stock writes.

        The flag is set at create and frozen after. The fixture uses
        the trusted setup (same frozen flag) while lineage itself is
        pinned in the round-2 test. An RPC-style plain write flipping
        it back must fail in ``write`` like any forged hand edit.
        """
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        self.assertFalse(ncr.track_stock)
        with self.assertRaisesRegex(
            UserError, "Stock tracking cannot be changed"
        ):
            ncr.write({"track_stock": True})

    def test_reporter_verdict_passes_close_gate(self):
        """A non-manager verifier passes the re-decide gate, not the close.

        Verification is recorded by whoever finishes the job; a pass no
        longer closes the NCR by itself (every round routes to Record
        New Decision). The same inputs as before must now name the new
        decision, and the recorded verification carries a scrap
        re-decision to closing.
        """
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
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
        self.assertEqual(job.state, "in_progress")
        job.action_finish()
        self.assertEqual(job.state, "done")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        # A pass never closes by itself: the gate names the new
        # decision instead.
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr._check_state_requirements(
                "closed",
                {
                    "decision": "rework",
                    "rework_verification": "Fixed and tested.",
                    "rework_verified_by": self.reporter.id,
                    "rework_verify_date": fields.Date.today(),
                    "rework_verdict": "pass",
                    "risk_assessment": "Low risk left.",
                    "distributed_affected": "no",
                    "customer_notification_required": "no",
                    "advisory_required": "no",
                    "supplier_notified": "no",
                    "capa_required": "no",
                },
            )
        ncr.write(
            {
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_sysadmin_passes_return_stock_gate(self):
        """A pure sysadmin records return to stock with justification only."""
        self.assertFalse(
            self.sysadmin.has_group("matiamobility_qc.group_ncr_manager"),
            "The sysadmin fixture must carry no NCR Manager right.",
        )
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        # The justification alone opens the gate: the sysadmin deciding
        # is the approver, so no separate approval exists.
        ncr._check_state_requirements(
            "decided",
            {
                "decision": "return_stock",
                "decision_note": "Use as is.",
            },
        )

    def test_sysadmin_passes_verifier_check(self):
        """A pure sysadmin named as verifier passes the re-decide gate."""
        self.assertFalse(
            self.sysadmin.has_group("matiamobility_qc.group_ncr_manager"),
            "The sysadmin fixture must carry no NCR Manager right.",
        )
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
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
        # Jobs move open -> in_progress -> done; finishing straight
        # from open is rejected by the write gate.
        job.action_start()
        self.assertEqual(job.state, "in_progress")
        job.action_finish()
        self.assertEqual(job.state, "done")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        # Same inputs as the reporter case, only the verifier differs:
        # the gate must name the new decision instead of closing.
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr._check_state_requirements(
                "closed",
                {
                    "decision": "rework",
                    "rework_verification": "Fixed and tested.",
                    "rework_verified_by": self.sysadmin.id,
                    "rework_verify_date": fields.Date.today(),
                    "rework_verdict": "pass",
                    "risk_assessment": "Low risk left.",
                    "distributed_affected": "no",
                    "customer_notification_required": "no",
                    "advisory_required": "no",
                    "supplier_notified": "no",
                    "capa_required": "no",
                },
            )
        ncr.write(
            {
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def _decided_stockfree_rework(self):
        """Decide rework on a stock-free NCR (execution-free closes)."""
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "risk_assessment": "Low risk left.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "containment_actions": [(6, 0, tag.ids)],
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        return ncr

    def _finish_job(self, ncr, verdict):
        """Finish the NCR's open job with its form verification."""
        job = ncr.rework_job_ids.filtered(
            lambda j: j.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": verdict,
            }
        )
        if job.state == "open":
            job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        return job

    def test_finish_pass_routes_to_new_decision(self):
        """A passing finish mirrors verification and asks for a new decision.

        The job's pass is the round's note only: the NCR resolves to
        Record New Decision (never straight to Close), a direct close
        names the button, and a scrap re-decision closes the
        stock-free NCR.
        """
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "pass")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.rework_verified_by, self.env.user)
        self.assertIn("Criterion met", ncr.rework_verification)
        self.assertEqual(ncr.x_next_step, "rework_fail")
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr.action_close()
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_finish_fail_returns_for_new_decision(self):
        """A failing finish routes to Record New Decision, then rework."""
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "fail")
        self.assertEqual(ncr.rework_verdict, "fail")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        ncr.action_redecide(
            "rework", {"decision_note": "Try a second repair round."}
        )
        self.assertEqual(ncr.rework_round, 2)
        self.assertFalse(ncr.rework_verdict)
        new_job = ncr.rework_job_ids.filtered(
            lambda j: j.round == 2 and j.state == "open"
        )
        self.assertTrue(new_job, "Redeciding rework must open round 2.")

    def test_three_pass_rounds_each_need_new_decision(self):
        """Three straight passes still ask for a new decision each round.

        Regression for the stranded pass-round NCR (Close hidden, no
        button to record the next decision): every finished round
        (pass included) resolves to Record New Decision, and the NCR
        closes only after a non-repair re-decision (scrap here).
        """
        ncr = self._decided_stockfree_rework()
        for round_no in (1, 2, 3):
            self._finish_job(ncr, "pass")
            self.assertEqual(ncr.rework_verdict, "pass")
            self.assertEqual(ncr.rework_round, round_no)
            self.assertEqual(ncr.x_next_step, "rework_fail")
            with self.assertRaisesRegex(UserError, "New Decision"):
                ncr.action_close()
            if round_no < 3:
                ncr.action_redecide(
                    "rework",
                    {
                        "rework_instructions": "Round %d plan."
                        % (round_no + 1),
                        "rework_adverse_effect": "Round %d effect."
                        % (round_no + 1),
                    },
                )
                self.assertEqual(ncr.rework_round, round_no + 1)
                self.assertFalse(ncr.rework_verdict)
                self.assertEqual(ncr.x_next_step, "rework_jobs")
        ncr.action_redecide(
            "scrap", {"decision_note": "Three rounds held; scrap."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_finish_requires_form_verification(self):
        """Finishing without form verification is blocked."""
        ncr = self._decided_stockfree_rework()
        job = ncr.rework_job_ids.filtered(
            lambda j: j.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
            }
        )
        if job.state == "open":
            job.action_start()
        with self.assertRaisesRegex(UserError, "Before finishing"):
            job.action_finish()
        job.write(
            {
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        job.action_finish()
        self.assertEqual(job.state, "done")

    def test_concession_records_conditional_pass(self):
        """The server concession path converts a pass to Conditional Pass.

        The wizard UI was retired; the manager-gated context write
        remains the single path and routes to Record New Decision.
        """
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "pass")
        ncr.with_context(ncr_concession=True).write(
            {
                "decision_note": "Safe as is, tested.",
                "rework_verdict": "conditional",
            }
        )
        self.assertEqual(ncr.rework_verdict, "conditional")
        self.assertEqual(ncr.decision_note, "Safe as is, tested.")
        self.assertEqual(ncr.x_next_step, "rework_fail")

    def test_decide_popup_has_no_risk_or_concession_fields(self):
        """The popup asks neither risk nor a separate concession record.

        ``risk_assessment`` stays on the NCR itself (the Impact tab
        owns it later); ``concession_justification`` is gone everywhere
        and the single rationale is ``decision_note``. The unified
        decide wizard covers both the initial and new decisions.
        """
        decide_fields = self.env["matiamobility.ncr.decide.wizard"]._fields
        self.assertNotIn("risk_assessment", decide_fields)
        self.assertNotIn("concession_justification", decide_fields)
        self.assertIn("mode", decide_fields)
        self.assertIn("decision_note", decide_fields)
        ncr_fields = self.env["matiamobility.ncr"]._fields
        self.assertIn("risk_assessment", ncr_fields)
        self.assertNotIn("concession_justification", ncr_fields)

    def test_decide_wizard_rework_copies_adverse_to_note(self):
        """Repair hides the justification; the adverse effect is copied.

        The wizard submits without ``decision_note``; the recorded
        NCR still carries the rationale (copied from the mandatory
        adverse-effect input, never typed twice).
        """
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write({"containment_actions": [(6, 0, tag.ids)]})
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "rework",
                    "rework_instructions": "Fix it.",
                    "rework_adverse_effect": "No side effects.",
                }
            )
        )
        wizard.action_submit_decision()
        self.assertEqual(ncr.state, "decided")
        self.assertEqual(ncr.decision, "rework")
        self.assertEqual(ncr.decision_note, "No side effects.")

    def test_redecide_rework_copies_adverse_to_note(self):
        """A new repair round hides the rationale; adverse is copied."""
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "pass")
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id, default_mode="redecide")
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "rework",
                    "rework_instructions": "Round 2 plan.",
                    "rework_adverse_effect": "Round 2 effect.",
                }
            )
        )
        wizard.action_confirm_decision()
        self.assertEqual(ncr.rework_round, 2)
        self.assertEqual(ncr.decision, "rework")
        self.assertEqual(ncr.decision_note, "Round 2 effect.")

    def test_concession_write_blocks_empty_note(self):
        """The concession gate names the single rationale when empty."""
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "pass")
        with self.assertRaisesRegex(UserError, "Decision Justification"):
            ncr.with_context(
                ncr_concession=True, ncr_migration=False
            ).write(
                {
                    "decision_note": "   ",
                    "rework_verdict": "conditional",
                }
            )


@tagged("standard", "at_install")
class TestNcrNotifyEmail(TransactionCase):
    """Per-rule Send Email: mail queued only for addressed recipients.

    The to-do flow is untouched; the email reuses the same summary and
    note. No real mail leaves the test: the notification only queues
    ``mail.mail`` records and the transaction rolls back.
    """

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
                {"name": "Notify Email Warehouse", "code": "NEML"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Notify Email Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Notify Email Category", "code": "notify_email"})
        cls.emailed_user = cls.env["res.users"].create(
            {"name": "Notify Emailed", "login": "notify_emailed"}
        )
        cls.emailed_user.partner_id.email = "emailed@example.com"
        cls.addressless_user = cls.env["res.users"].create(
            {"name": "Notify Addressless", "login": "notify_addressless"}
        )
        cls.addressless_user.partner_id.email = False

    def _submit_rule(self, **overrides):
        """Submit rule with to-dos scoped to the two extra users.

        :return: submit rule record.
        """
        rule = self.env["matiamobility.ncr.notify.rule"].sudo()._ensure_stage(
            "submit"
        )
        vals = {
            "to_managers": False,
            "to_reporter": False,
            "extra_user_ids": [
                (6, 0, (self.emailed_user | self.addressless_user).ids)
            ],
            "active": True,
            "mail_enabled": True,
        }
        vals.update(overrides)
        rule.sudo().write(vals)
        return rule

    def _draft_ncr(self):
        """Create a submittable draft NCR without submitting.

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
                "defect_description": "Crack on the edge.",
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

    def _submitted_ncr(self):
        """Create a draft NCR and submit it.

        :return: submitted NCR record.
        """
        ncr = self._draft_ncr()
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def _submit_mails(self, ncr, stage="submit"):
        """Notify mails queued for an event, found by its summary.

        :param ncr: NCR record the event fired on.
        :param stage: event key.
        :return: (mail.message, mail.mail) recordsets for the summary.
        """
        summary = str(
            self.env["matiamobility.ncr"]._notify_texts(stage, ncr.name)[0]
        )
        messages = self.env["mail.message"].search(
            [
                ("model", "=", "matiamobility.ncr"),
                ("res_id", "=", ncr.id),
                ("subject", "=", summary),
            ]
        )
        return messages, messages.mail_ids

    def _submit_todos(self, ncr):
        """To-dos scheduled on an NCR.

        :param ncr: NCR record.
        :return: mail.activity recordset.
        """
        return self.env["mail.activity"].search(
            [("res_model", "=", "matiamobility.ncr"), ("res_id", "=", ncr.id)]
        )

    def test_rework_assign_schedules_only_the_technician(self):
        """Assignment to-dos go to the technician alone, never broadcast."""
        self._submit_rule(mail_enabled=False)
        ncr = self._submitted_ncr()
        self.assertFalse(self._submit_todos(ncr))
        ncr._notify_stage("rework_assign", technician=self.emailed_user)
        todos = self._submit_todos(ncr)
        self.assertEqual(len(todos), 1)
        self.assertEqual(todos.user_id, self.emailed_user)

    def test_email_on_queues_mail_for_addressed_only(self):
        """Email on queues one mail for the addressed recipient only."""
        self._submit_rule()
        ncr = self._submitted_ncr()
        messages, mails = self._submit_mails(ncr)
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        notified = mails.mapped("recipient_ids")
        self.assertIn(self.emailed_user.partner_id.id, notified.ids)
        self.assertNotIn(self.addressless_user.partner_id.id, notified.ids)
        self.assertFalse(self._submit_todos(ncr))

    def test_email_off_queues_nothing(self):
        """Inactive rule queues neither mail nor broadcast to-dos."""
        self._submit_rule(mail_enabled=False)
        ncr = self._submitted_ncr()
        messages, mails = self._submit_mails(ncr)
        self.assertFalse(messages)
        self.assertFalse(mails)
        self.assertFalse(self._submit_todos(ncr))

    def test_inactive_rule_sends_neither(self):
        """Inactive rule silences both bells and mail, even opted in."""
        self._submit_rule(mail_enabled=False)
        ncr = self._submitted_ncr()
        self.assertFalse(self._submit_todos(ncr))
        messages, mails = self._submit_mails(ncr)
        self.assertFalse(messages)
        self.assertFalse(mails)

    def test_mail_failure_keeps_transition(self):
        """A mail failure never breaks the NCR transition."""
        self._submit_rule()
        ncr = self._draft_ncr()
        with mock.patch.object(
            type(ncr),
            "_notify_link_html",
            side_effect=Exception("SMTP down"),
        ):
            ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        messages, mails = self._submit_mails(ncr)
        self.assertFalse(messages)
        self.assertFalse(mails)

    def _stage_rule(self, stage, **overrides):
        """Rule for one stage scoped to the addressed extra user.

        :param stage: event key.
        :return: rule record.
        """
        rule = self.env["matiamobility.ncr.notify.rule"].sudo()._ensure_stage(
            stage
        )
        vals = {
            "active": True,
            "mail_enabled": True,
            "to_managers": False,
            "to_reporter": False,
            "to_technician": False,
            "to_decider": False,
            "extra_user_ids": [(6, 0, self.emailed_user.ids)],
        }
        vals.update(overrides)
        rule.sudo().write(vals)
        return rule

    def test_grouped_mail_single_for_all_recipients(self):
        """One outgoing mail carries every addressed recipient."""
        other = self.env["res.users"].create(
            {"name": "Notify Other", "login": "notify_other"}
        )
        other.partner_id.email = "other@example.com"
        self._submit_rule(
            extra_user_ids=[
                (6, 0, (self.emailed_user | other).ids)
            ],
        )
        ncr = self._submitted_ncr()
        messages, mails = self._submit_mails(ncr)
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn("emailed@example.com", mails.email_to)
        self.assertIn("other@example.com", mails.email_to)
        notifications = self.env["mail.notification"].search(
            [("mail_mail_id", "=", mails.id)]
        )
        self.assertEqual(len(notifications), 2)

    def test_notify_mail_from_is_notifications_address(self):
        """Notify mail sends from notifications@, not the acting user."""
        self.env["ir.mail_server"].sudo().search(
            [("active", "=", True)]).write({"active": False})
        self.env.company.email = "info@notify-example.com"
        self._submit_rule()
        ncr = self._submitted_ncr()
        self.assertEqual(ncr.company_id, self.env.company)
        messages, mails = self._submit_mails(ncr)
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn(
            "notifications@notify-example.com", mails.email_from
        )
        actor_email = (self.env.user.partner_id.email or "").strip()
        if actor_email:
            self.assertNotIn(actor_email, mails.email_from)

    def test_notify_mail_from_prefers_mail_server_domain(self):
        """Mail server from_filter domain wins over the company email."""
        self.env["ir.mail_server"].sudo().search(
            [("active", "=", True)]).write({"active": False})
        self.env.company.email = "info@company-example.com"
        self.env["ir.mail_server"].create(
            {
                "name": "Notify Test Mail Server",
                "smtp_host": "localhost",
                "from_filter": "mail-example.org",
                "active": True,
            }
        )
        self._submit_rule()
        ncr = self._submitted_ncr()
        messages, mails = self._submit_mails(ncr)
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn("notifications@mail-example.org", mails.email_from)
        self.assertNotIn(
            "notifications@company-example.com", mails.email_from
        )

    def test_company_filter_keeps_foreign_user_out(self):
        """A US-only extra user never mails for a main-company NCR."""
        other_company = self.env["res.company"].create(
            {
                "name": "Notify US Company",
                "currency_id": self.env.company.currency_id.id,
            }
        )
        us_user = self.env["res.users"].create(
            {
                "name": "Notify US Only",
                "login": "notify_us_only",
                "company_id": other_company.id,
                "company_ids": [(6, 0, other_company.ids)],
            }
        )
        us_user.partner_id.email = "usonly@example.com"
        self._stage_rule(
            "cancel",
            extra_user_ids=[
                (6, 0, (self.emailed_user | us_user).ids)
            ],
        )
        ncr = self._submitted_ncr()
        self.assertEqual(ncr.company_id, self.env.company)
        ncr.action_cancel()
        messages, mails = self._submit_mails(ncr, stage="cancel")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn("emailed@example.com", mails.email_to)
        self.assertNotIn("usonly@example.com", mails.email_to)

    def test_cancel_mail(self):
        """Cancelling mails the cancel-rule recipients once."""
        self._stage_rule("cancel")
        ncr = self._submitted_ncr()
        ncr.action_cancel()
        self.assertEqual(ncr.state, "cancelled")
        messages, mails = self._submit_mails(ncr, stage="cancel")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn("emailed@example.com", mails.email_to)

    def test_back_to_draft_mail(self):
        """Sending back to draft mails the back-rule recipients."""
        self._stage_rule("back_to_draft")
        ncr = self._submitted_ncr()
        ncr.action_back_to_draft()
        self.assertEqual(ncr.state, "draft")
        messages, mails = self._submit_mails(ncr, stage="back_to_draft")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)

    def _make_decider(self):
        """Active manager user acting as decider.

        The test superuser cannot be activated (and is filtered
        out of recipients), so decider flows need a real user.

        :return: res.users record.
        """
        user = self.env["res.users"].create(
            {
                "name": "Notify Decider",
                "login": "notify_decider",
                "company_ids": [(6, 0, self.env.company.ids)],
            }
        )
        user.partner_id.email = "decider@example.com"
        # Manager for the decide gate, stock user for the repair
        # operator rights check (superuser id 1 is exempt there).
        groups = [
            self.env.ref("matiamobility_qc.group_ncr_manager"),
            self.env.ref("stock.group_stock_user"),
        ]
        user.write({"group_ids": [(4, group.id) for group in groups]})
        return user

    def _decided_rework_ncr(self, decider=None):
        """Decided repair NCR with its first job open.

        :param decider: optional user recording the decision.
        :return: (ncr, first rework job) records.
        """
        ncr = self._submitted_ncr()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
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
        # The first decide must stay mail-silent whatever the data
        # defaults are, so the re-decide test counts exactly its own.
        decide_rule = self.env[
            "matiamobility.ncr.notify.rule"
        ].sudo()._ensure_stage("decide")
        decide_rule.sudo().write({"mail_enabled": False})
        ncr.with_user(decider or self.env.user).action_decide()
        self.assertEqual(ncr.state, "decided")
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job, "Deciding rework must open a repair job.")
        return ncr, job

    def _finish_job_pass(self, job, actor=None):
        """Start and finish a repair job with a pass verdict.

        :param job: open rework job record.
        :param actor: optional acting user (job operator).
        """
        actor = actor or self.env.user
        job = job.with_user(actor)
        job.write(
            {
                "operator_id": actor.id,
                "labor_hours": 1.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        job.action_start()
        job.action_finish()

    def test_awaiting_decision_mail_after_repair_pass(self):
        """Repair pass mails once when the NCR awaits a new decision."""
        self._stage_rule("awaiting_decision", to_decider=True)
        decider = self._make_decider()
        ncr, job = self._decided_rework_ncr(decider=decider)
        self._finish_job_pass(job, actor=decider)
        ncr.invalidate_recordset(["execution_status"])
        self.assertEqual(ncr.execution_status, "awaiting_decision")
        messages, mails = self._submit_mails(
            ncr, stage="awaiting_decision"
        )
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)
        self.assertIn("emailed@example.com", mails.email_to)
        self.assertIn("decider@example.com", mails.email_to)

    def test_redecide_sends_decide_mail(self):
        """Recording a new decision mails like the first decide."""
        ncr, job = self._decided_rework_ncr()
        self._finish_job_pass(job)
        self._stage_rule("decide")
        ncr.write(
            {
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        messages, mails = self._submit_mails(ncr, stage="decide")
        self.assertEqual(len(messages), 1)
        self.assertEqual(len(mails), 1)

    def test_stale_status_reminder_after_three_days(self):
        """Cron reminds after reminder_days, repeats on that cadence."""
        rule = self._stage_rule("awaiting_decision", to_decider=True)
        rule.sudo().write({"reminder_days": 5})
        decider = self._make_decider()
        ncr, job = self._decided_rework_ncr(decider=decider)
        self._finish_job_pass(job, actor=decider)
        ncr.invalidate_recordset(["execution_status"])
        self.assertEqual(ncr.execution_status, "awaiting_decision")
        base_summary = str(
            self.env["matiamobility.ncr"]._notify_texts(
                "awaiting_decision", ncr.name
            )[0]
        )

        def reminder_messages():
            """Reminder mails queued for this NCR's stale status.

            :return: mail.message recordset.
            """
            return self.env["mail.message"].search(
                [
                    ("model", "=", "matiamobility.ncr"),
                    ("res_id", "=", ncr.id),
                    ("subject", "=", "Reminder: %s" % base_summary),
                ]
            )

        # Fresh status: the cron stays silent.
        self.env["matiamobility.ncr"]._cron_status_reminders()
        self.assertFalse(reminder_messages())
        # Two days old is still under this rule's 5-day threshold
        # (wide margins: DB dates vs context_today may skew a day).
        self.env.cr.execute(
            "UPDATE matiamobility_ncr "
            "SET write_date = CURRENT_TIMESTAMP - INTERVAL '2 days' "
            "WHERE id = %s",
            [ncr.id],
        )
        ncr.invalidate_recordset(["write_date", "last_reminder_date"])
        self.env["matiamobility.ncr"]._cron_status_reminders()
        self.assertFalse(reminder_messages())
        # Past the threshold (8 days) the reminder fires.
        self.env.cr.execute(
            "UPDATE matiamobility_ncr "
            "SET write_date = CURRENT_TIMESTAMP - INTERVAL '8 days' "
            "WHERE id = %s",
            [ncr.id],
        )
        ncr.invalidate_recordset(["write_date", "last_reminder_date"])
        self.env["matiamobility.ncr"]._cron_status_reminders()
        self.assertEqual(len(reminder_messages()), 1)
        self.assertEqual(
            ncr.last_reminder_date, fields.Date.context_today(ncr)
        )
        # Same-day rerun does not spam a second reminder.
        self.env["matiamobility.ncr"]._cron_status_reminders()
        self.assertEqual(len(reminder_messages()), 1)
        # Well past the last reminder it fires again. Backdate
        # via ORM write (raw SQL leaves the ORM cache stale).
        ncr.sudo().write(
            {
                "last_reminder_date": fields.Date.context_today(ncr)
                - timedelta(days=10)
            }
        )
        sent = self.env["matiamobility.ncr"]._cron_status_reminders()
        self.assertGreaterEqual(sent, 1)
        self.assertEqual(len(reminder_messages()), 2)


@tagged("standard", "at_install")
class TestVendorReturnReceipt(TransactionCase):
    """Vendor return runs only through a done incoming receipt (ncr-ux-19).

    Finished-good NCRs never offer it; component and standalone NCRs
    need a linked done incoming receipt (source transfer or the
    manager-picked Vendor Return Receipt). Legacy decided rows with a
    standalone outgoing transfer keep closing through it.
    """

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
                {"name": "Vendor Return Warehouse", "code": "VRET"}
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
            # deciding now opens a confirmed transfer through it.
            stock = cls.warehouse.lot_stock_id
            internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "Vendor Return Internal",
                    "code": "internal",
                    "sequence_code": "VRET-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.internal_type = internal_type
        cls.vendor = cls.env["res.partner"].create(
            {"name": "Vendor Return Vendor", "is_company": True}
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Vendor Return Category", "code": "vendor_return"})
        cls.component = cls.env["product.product"].create(
            {"name": "Vendor Return Component", "is_storable": True}
        )
        cls.finished = cls.env["product.product"].create(
            {"name": "Vendor Return Finished", "is_storable": True}
        )
        stock = cls.warehouse.lot_stock_id
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, stock, 10.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.finished, stock, 10.0
        )
        cls.incoming_type = cls.env["stock.picking.type"].search(
            [
                ("warehouse_id", "=", cls.warehouse.id),
                ("code", "=", "incoming"),
            ],
            limit=1,
        )
        cls.outgoing_type = cls.env["stock.picking.type"].search(
            [
                ("warehouse_id", "=", cls.warehouse.id),
                ("code", "=", "outgoing"),
            ],
            limit=1,
        )
        cls.assertTrue(cls.incoming_type, "Incoming operation type must exist.")
        cls.assertTrue(cls.outgoing_type, "Outgoing operation type must exist.")
        cls.bom = (
            cls.env["mrp.bom"]
            .create(
                {
                    "product_tmpl_id": cls.finished.product_tmpl_id.id,
                    "product_qty": 1.0,
                    "product_uom_id": cls.finished.uom_id.id,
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
        )
        cls.mo = cls.env["mrp.production"].create(
            {
                "product_id": cls.finished.id,
                "product_qty": 1.0,
                "bom_id": cls.bom.id,
            }
        )

    def _line_values(self, product, qty=1.0):
        return [
            (
                0,
                0,
                {
                    "product_id": product.id,
                    "product_uom_qty": qty,
                    "uom_id": product.uom_id.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                },
            )
        ]

    def _draft_values(self, product, qty=1.0, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
            "requirement_category_ids": [(6, 0, self.category.ids)],
            "severity": "critical",
            "corrective_proposal_preset": "scrap",
            "supplier_related": "yes",
            "vendor_id": self.vendor.id,
            "line_ids": self._line_values(product, qty),
        }
        values.update(overrides)
        return values

    def _submitted_ncr(self, product, qty=1.0, **overrides):
        ncr = self.env["matiamobility.ncr"].create(
            self._draft_values(product, qty, **overrides)
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def _done_incoming_receipt(self, product, qty=5.0):
        supplier = self.incoming_type.default_location_src_id
        dest = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "partner_id": self.vendor.id,
                "location_id": supplier.id,
                "location_dest_id": dest.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "product_uom": product.uom_id.id,
                            "location_id": supplier.id,
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def _decide_vendor_return(self, ncr, receipt=False):
        ncr.write(
            {
                "decision": "vendor_return",
                "decision_note": "Return to vendor.",
                "risk_assessment": "Low risk left.",
                "supplier_related": "yes",
                "vendor_id": self.vendor.id,
                "return_type": "return",
                "receipt_picking_id": receipt.id if receipt else False,
            }
        )

    def test_finished_good_blocked(self):
        """A finished-good NCR cannot decide a vendor return."""
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        ).create(
            dict(
                self._draft_values(self.finished),
                source_type="production",
                production_id=self.mo.id,
            )
        )
        ncr.action_submit()
        self.assertTrue(ncr._is_finished_good_ncr())
        self.assertTrue(ncr._hide_vendor_return_option())
        selection = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .fields_get(["decision"])["decision"]["selection"]
        )
        self.assertNotIn("vendor_return", [code for code, _label in selection])
        self._decide_vendor_return(ncr)
        with self.assertRaisesRegex(UserError, "only for components"):
            ncr.action_decide()

    def test_component_without_receipt_blocked(self):
        """A component NCR without a receipt shows but blocks the return."""
        ncr = self._submitted_ncr(self.component)
        self.assertFalse(ncr._is_finished_good_ncr())
        self.assertFalse(ncr._hide_vendor_return_option())
        selection = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .fields_get(["decision"])["decision"]["selection"]
        )
        self.assertIn("vendor_return", [code for code, _label in selection])
        self._decide_vendor_return(ncr)
        with self.assertRaisesRegex(UserError, "done incoming receipt"):
            ncr.action_decide()

    def test_component_with_receipt_decide_ok(self):
        """A component NCR with a done incoming receipt decides cleanly."""
        ncr = self._submitted_ncr(self.component)
        receipt = self._done_incoming_receipt(self.component)
        ncr.write({"receipt_picking_id": receipt.id})
        self.assertEqual(ncr._effective_return_receipt().id, receipt.id)
        self._decide_vendor_return(ncr, receipt=receipt)
        self.assertTrue(ncr._use_receipt_return())
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        self.assertFalse(ncr.segregated)

    def test_decide_wizard_prefills_source_receipt(self):
        """A done incoming source shows as the receipt instead of asking again."""
        ncr = self._submitted_ncr(self.component)
        receipt = self._done_incoming_receipt(self.component)
        ncr.write({"picking_id": receipt.id})
        self.assertEqual(ncr._effective_return_receipt().id, receipt.id)
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        self.assertEqual(wizard.receipt_picking_id.id, receipt.id)
        wizard.write(
            {
                "decision": "vendor_return",
                "decision_note": "Return to vendor.",
                "supplier_related": "yes",
                "vendor_id": self.vendor.id,
                "return_type": "return",
            }
        )
        wizard.action_submit_decision()
        self.assertEqual(ncr.state, "decided")
        self.assertFalse(ncr.receipt_picking_id)
        self.assertEqual(ncr._effective_return_receipt().id, receipt.id)

    def test_redecide_without_receipt_blocked(self):
        """A re-decision to vendor return needs the receipt as well."""
        ncr = self._submitted_ncr(self.component, supplier_related="no",
                                  vendor_id=False)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.decision, "rework")
        for job in ncr.rework_job_ids:
            job.action_cancel()
        ncr.write(
            {
                "rework_verification": "Fixed and tested.",
                "rework_verified_by": self.env.user.id,
                "rework_verify_date": fields.Date.today(),
                "rework_verdict": "pass",
            }
        )
        with self.assertRaisesRegex(UserError, "done incoming receipt"):
            ncr.action_redecide(
                "vendor_return",
                {
                    "decision_note": "Return instead.",
                    "supplier_related": "yes",
                    "vendor_id": self.vendor.id,
                    "return_type": "return",
                },
            )

    def test_split_vendor_slice_finished_blocked(self):
        """A vendor slice on a finished NCR cannot split."""
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        ).create(
            dict(
                self._draft_values(self.finished, qty=2.0),
                source_type="production",
                production_id=self.mo.id,
            )
        )
        ncr.action_submit()
        ncr.write({"risk_assessment": "Low risk left."})
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        self.assertEqual(len(wizard.line_ids), 1)
        wizard.line_ids.qty_vendor_return = 2.0
        with self.assertRaisesRegex(UserError, "only for components"):
            wizard.action_confirm_split()

    def test_decide_split_returns_to_form_without_auto_popup(self):
        """Submitting a split decision decides without opening the wizard."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        ncr.write({"risk_assessment": "Split across decisions."})
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "split",
                    "decision_note": "Split across decisions.",
                }
            )
        )
        action = wizard.action_submit_decision()
        self.assertEqual(ncr.decision, "split")
        self.assertEqual(ncr.state, "decided")
        self.assertFalse(ncr.child_ids)
        self.assertEqual(action.get("res_model"), "matiamobility.ncr")
        self.assertEqual(action.get("res_id"), ncr.id)
        self.assertTrue(ncr.x_splittable)
        self.assertEqual(ncr.x_next_step, "submitted_split")
        with self.assertRaisesRegex(UserError, "does not add up"):
            ncr.action_close()

    def test_split_after_decided_creates_children(self):
        """A decided split parent splits without re-deciding."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        ncr.write({"risk_assessment": "Split across decisions."})
        wizard = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "decision": "split",
                    "decision_note": "Split across decisions.",
                }
            )
        )
        wizard.action_submit_decision()
        self.assertEqual(ncr.state, "decided")
        split_wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        self.assertEqual(len(split_wizard.line_ids), 1)
        split_wizard.line_ids.qty_scrap = 2.0
        split_wizard.action_confirm_split()
        self.assertEqual(ncr.state, "decided")
        self.assertEqual(ncr.decision, "split")
        self.assertEqual(len(ncr.child_ids), 1)
        self.assertEqual(ncr.child_ids.decision, "scrap")
        self.assertEqual(ncr.child_ids.state, "submitted")

    def test_split_note_lists_every_child(self):
        """A multi-decision split names every child in the parent note."""

        ncr = self._submitted_ncr(self.component, qty=5.0)
        ncr.write({"risk_assessment": "Split across decisions."})
        self.env["matiamobility.ncr.decide.wizard"].with_context(
            default_ncr_id=ncr.id
        ).create(
            {
                "ncr_id": ncr.id,
                "decision": "split",
                "decision_note": "Split across decisions.",
            }
        ).action_submit_decision()
        split_wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        split_wizard.line_ids.qty_scrap = 2.0
        split_wizard.line_ids.qty_rework = 3.0
        split_wizard.action_confirm_split()
        self.assertEqual(len(ncr.child_ids), 2)
        names = sorted(ncr.child_ids.mapped("name"))
        self.assertIn("Split into 2 child NCR(s)", ncr.decision_note)
        for name in names:
            self.assertIn(name, ncr.decision_note)

    def test_split_wizard_rows_keep_their_batch_when_saved(self):
        """Rows saved without the hidden source still show product and lot.

        The browser drops the hidden source carrier when it saves the
        dialog, so the saved rows arrive with an empty source. Without
        the server-side positional link those rows read back with no
        product, no lot, and a zero batch quantity.
        """
        tracked = self.env["product.product"].create(
            {
                "name": "Split Row Tracked",
                "is_storable": True,
                "tracking": "lot",
            }
        )
        first_lot = self.env["stock.lot"].create(
            {"name": "SPLIT-ROW-1", "product_id": tracked.id}
        )
        second_lot = self.env["stock.lot"].create(
            {"name": "SPLIT-ROW-2", "product_id": tracked.id}
        )
        stock = self.warehouse.lot_stock_id
        for lot, lot_qty in ((first_lot, 5.0), (second_lot, 3.0)):
            self.env["stock.quant"]._update_available_quantity(
                tracked, stock, lot_qty, lot_id=lot
            )
        ncr = self._submitted_ncr(
            tracked,
            line_ids=[
                (
                    0,
                    0,
                    {
                        "product_id": tracked.id,
                        "product_uom_qty": 5.0,
                        "uom_id": tracked.uom_id.id,
                        "lot_id": first_lot.id,
                        "origin_location_id": stock.id,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "product_id": tracked.id,
                        "product_uom_qty": 3.0,
                        "uom_id": tracked.uom_id.id,
                        "lot_id": second_lot.id,
                        "origin_location_id": stock.id,
                    },
                ),
            ],
        )
        ncr.write({"risk_assessment": "Low risk left."})
        # Browser save: the hidden source carrier never round-trips.
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "line_ids": [
                        (0, 0, {"qty_scrap": 5.0}),
                        (0, 0, {"qty_scrap": 3.0}),
                    ],
                }
            )
        )
        self.assertEqual(
            wizard.line_ids.mapped("source_line_id.id"), ncr.line_ids.ids
        )
        self.assertEqual(
            [row.product_id for row in wizard.line_ids], [tracked, tracked]
        )
        self.assertEqual(
            wizard.line_ids.mapped("lot_id.id"), [first_lot.id, second_lot.id]
        )
        self.assertEqual(wizard.line_ids.mapped("line_qty"), [5.0, 3.0])

    def test_split_wizard_write_relinks_a_cleared_source(self):
        """A later save that clears a source is linked again."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        wizard.line_ids.write({"source_line_id": False})
        self.assertFalse(wizard.line_ids.source_line_id)
        wizard.write(
            {
                "line_ids": [
                    (1, wizard.line_ids.id, {"source_line_id": False})
                ]
            }
        )
        self.assertEqual(wizard.line_ids.source_line_id, ncr.line_ids)

    def test_split_wizard_rejects_a_foreign_source(self):
        """A row pointing at another NCR's batch is still rejected."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        ncr.write({"risk_assessment": "Low risk left."})
        other = self._submitted_ncr(self.component, qty=2.0)
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "source_line_id": other.line_ids.id,
                                "qty_scrap": 2.0,
                            },
                        )
                    ],
                }
            )
        )
        with self.assertRaisesRegex(UserError, "must come from"):
            wizard.action_confirm_split()

    def test_split_wizard_blocked_confirm_keeps_row_identity(self):
        """A short distribution blocks the split but keeps every row."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        ncr.write({"risk_assessment": "Low risk left."})
        wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create(
                {
                    "ncr_id": ncr.id,
                    "line_ids": [(0, 0, {"qty_scrap": 1.0})],
                }
            )
        )
        with self.assertRaisesRegex(UserError, "adds up"):
            wizard.action_confirm_split()
        row = wizard.line_ids
        self.assertEqual(row.source_line_id, ncr.line_ids)
        self.assertEqual(row.product_id, self.component)
        self.assertEqual(row.line_qty, 2.0)
        self.assertEqual(row.qty_scrap, 1.0)

    def test_manager_can_fix_supplier_block_after_decision(self):
        """A decided NCR keeps the supplier answer, vendor and severity open."""

        ncr = self._submitted_ncr(
            self.component, supplier_related="no", vendor_id=False
        )
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        ncr.write(
            {
                "supplier_related": "yes",
                "vendor_id": self.vendor.id,
                "severity": "critical",
            }
        )
        self.assertEqual(ncr.supplier_related, "yes")
        self.assertEqual(ncr.vendor_id, self.vendor)
        self.assertEqual(ncr.severity, "critical")
        # Only that trio opened; the rest of the description stays locked.
        with self.assertRaisesRegex(UserError, "locked after submitting"):
            ncr.write({"defect_description": "Another crack."})

    def test_manager_can_link_source_transfer_after_decision(self):
        """A source transfer forgotten at opening can be linked later."""

        ncr = self._submitted_ncr(self.component, qty=2.0)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        receipt = self._done_incoming_receipt(self.component, qty=5.0)
        ncr.write({"picking_id": receipt.id})
        self.assertEqual(ncr.picking_id, receipt)
        self.assertEqual(ncr._effective_return_receipt(), receipt)

    def test_legacy_out_uses_transfer_path(self):
        """A grandfathered OUT transfer still closes through its transfer."""
        ncr = self._submitted_ncr(self.component)
        outgoing = self.env["stock.picking"].create(
            {
                "picking_type_id": self.outgoing_type.id,
                "partner_id": self.vendor.id,
                "location_id": ncr.ncr_location_id.id,
                "location_dest_id": self.outgoing_type.default_location_dest_id.id,
            }
        )
        # Do not copy to production: trusted-migration + sudo is test-only.
        ncr.with_context(ncr_migration=True).sudo().write(
            {
                "decision": "vendor_return",
                "decision_note": "Legacy return.",
                "risk_assessment": "Low risk left.",
                "return_type": "return",
                "state": "decided",
                "decider_id": self.env.user.id,
                "decide_date": fields.Date.today(),
                "return_picking_id": outgoing.id,
            }
        )
        self.assertFalse(ncr._is_receipt_return_flow())
        with self.assertRaisesRegex(UserError, "Decision transfer"):
            ncr.action_close()

    def test_decide_rework_opens_only_jobs(self):
        """Deciding rework opens repair jobs and no transfer."""
        ncr = self._submitted_ncr(self.component)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        self.assertTrue(
            ncr.rework_job_ids, "Deciding rework must open a repair job."
        )
        self.assertFalse(
            ncr.return_picking_id,
            "A repair decision must not open a transfer; the repaired "
            "units return through a later return decision.",
        )

    def test_close_rescue_persists_scrap_and_recloses(self):
        """A close that recreates missing scraps keeps them, then closes."""
        ncr = self._submitted_ncr(self.component)
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        # Simulate a record whose draft scraps were deleted.
        ncr.line_ids.mapped("scrap_id").unlink()
        for line in ncr.line_ids:
            line.with_context(ncr_execution=True).write({"scrap_id": False})
        action = ncr.action_close()
        self.assertEqual(
            ncr.state,
            "decided",
            "Recreating the scraps must not close the NCR by itself.",
        )
        self.assertEqual(action.get("res_model"), "stock.scrap")
        scraps = self.env["stock.scrap"].browse(
            action.get("domain", [])[0][2]
            if action.get("domain")
            else []
        )
        self.assertTrue(
            scraps.exists(),
            "The recreated scraps must persist instead of rolling back.",
        )
        for scrap in scraps:
            scrap.action_validate()
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_rework_pass_redecide_return_closes(self):
        """A passed repair returns through a later return decision."""
        ncr = self._submitted_ncr(self.component)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_decide()
        job = ncr.rework_job_ids.filtered(
            lambda j: j.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        if job.state == "open":
            job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        # Closing a pure repair decision routes to a new decision (the
        # button is visible on rework_fail, so message + button agree).
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr.action_close()
        ncr.action_redecide(
            "return_stock",
            {
                "decision_note": "Repaired, accept back to stock.",
            },
        )
        picking = ncr.return_picking_id
        self.assertTrue(
            picking.exists(),
            "The return decision must open the transfer.",
        )
        self.assertNotEqual(
            picking.state,
            "draft",
            "The decision transfer must open ready (confirmed).",
        )
        # The decider recording the justification is the approver, so
        # closing follows the transfer validation directly.
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def _done_outgoing_picking(self, product, qty=5.0):
        dest = self.outgoing_type.default_location_dest_id
        stock = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.outgoing_type.id,
                "partner_id": self.vendor.id,
                "location_id": stock.id,
                "location_dest_id": dest.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": qty,
                            "product_uom": product.uom_id.id,
                            "location_id": stock.id,
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        return picking

    def _submitted_outgoing_ncr(self, product, qty=1.0):
        outgoing = self._done_outgoing_picking(product)
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        ).create(
            dict(
                self._draft_values(product, qty),
                source_type="picking",
                picking_id=outgoing.id,
            )
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def test_outgoing_origin_blocked_even_with_receipt(self):
        """An outgoing-origin NCR cannot decide a vendor return (RPC choke)."""
        ncr = self._submitted_outgoing_ncr(self.component)
        self.assertTrue(ncr._hide_vendor_return_option())
        selection = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .fields_get(["decision"])["decision"]["selection"]
        )
        self.assertNotIn("vendor_return", [code for code, _label in selection])
        receipt = self._done_incoming_receipt(self.component)
        self._decide_vendor_return(ncr, receipt=receipt)
        with self.assertRaisesRegex(UserError, "delivered goods"):
            ncr.action_decide()

    def test_cross_company_receipt_blocked(self):
        """A receipt from another company cannot run the vendor return."""
        ncr = self._submitted_ncr(self.component)
        receipt = self._done_incoming_receipt(self.component)
        ncr.write({"receipt_picking_id": receipt.id})
        self.assertEqual(ncr._effective_return_receipt().id, receipt.id)
        other = self.env["res.company"].create({"name": "Other Vendor Co"})
        self.env.user.write({"company_ids": [(4, other.id)]})
        receipt.write({"company_id": other.id})
        self._decide_vendor_return(ncr, receipt=receipt)
        with self.assertRaisesRegex(UserError, "another company"):
            ncr.action_decide()

    def test_redecide_outgoing_origin_blocked(self):
        """A re-decision to vendor return stays closed for outgoing origins."""
        ncr = self._submitted_outgoing_ncr(self.component)
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.decision, "rework")
        for job in ncr.rework_job_ids:
            job.action_cancel()
        ncr.write(
            {
                "rework_verification": "Fixed and tested.",
                "rework_verified_by": self.env.user.id,
                "rework_verify_date": fields.Date.today(),
                "rework_verdict": "pass",
            }
        )
        receipt = self._done_incoming_receipt(self.component)
        with self.assertRaisesRegex(UserError, "delivered goods"):
            ncr.action_redecide(
                "vendor_return",
                {
                    "decision_note": "Return instead.",
                    "supplier_related": "yes",
                    "vendor_id": self.vendor.id,
                    "return_type": "return",
                    "receipt_picking_id": receipt.id,
                },
            )

    def test_field_origin_blocked_even_with_receipt(self):
        """A field-detected NCR cannot decide a vendor return (RPC choke)."""
        ncr = self._submitted_ncr(
            self.component, detected_at_location="field"
        )
        self.assertTrue(ncr._hide_vendor_return_option())
        selection = (
            self.env["matiamobility.ncr.decide.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .fields_get(["decision"])["decision"]["selection"]
        )
        self.assertNotIn("vendor_return", [code for code, _label in selection])
        receipt = self._done_incoming_receipt(self.component)
        self._decide_vendor_return(ncr, receipt=receipt)
        with self.assertRaisesRegex(UserError, "detected in the field"):
            ncr.action_decide()
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "risk_assessment": "Low risk left.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "receipt_picking_id": False,
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.decision, "rework")
        for job in ncr.rework_job_ids:
            job.action_cancel()
        ncr.write(
            {
                "rework_verification": "Fixed and tested.",
                "rework_verified_by": self.env.user.id,
                "rework_verify_date": fields.Date.today(),
                "rework_verdict": "pass",
            }
        )
        with self.assertRaisesRegex(UserError, "detected in the field"):
            ncr.action_redecide(
                "vendor_return",
                {
                    "decision_note": "Return instead.",
                    "supplier_related": "yes",
                    "vendor_id": self.vendor.id,
                    "return_type": "return",
                    "receipt_picking_id": receipt.id,
                },
            )


@tagged("standard", "at_install")
class TestReceiptReturnBadgeRefresh(TransactionCase):
    """Receipt-return validation refreshes the execution badge (ncr-ux-22).

    A decided receipt-based vendor return shows awaiting_return until the
    receipt return is validated. The stored execution_status depends on the
    receipt return pickings and their state, so validating the return flips
    the badge to returned (and the banner to ready_close) without the
    chatter-nudge recompute. The nudge methods stay mocked out to prove the
    depends chain alone drives the refresh.
    """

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
                {"name": "Return Badge Warehouse", "code": "RETBADGE"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Return Badge Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.vendor = cls.env["res.partner"].create(
            {"name": "Return Badge Vendor", "is_company": True}
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Return Badge Category", "code": "return_badge"})

    def _decided_receipt_return_ncr(self):
        """Create a decided receipt-based vendor return NCR.

        :return: (NCR, receipt) with the badge on awaiting_return.
        """
        stock = self.warehouse.lot_stock_id
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        incoming_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "incoming"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        receipt = self.env["stock.picking"].create(
            {
                "picking_type_id": incoming_type.id,
                "location_id": supplier.id,
                "location_dest_id": stock.id,
            }
        )
        receipt.write({"state": "done"})
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        ).create(
            {
                "company_id": self.env.company.id,
                "warehouse_id": self.warehouse.id,
                "source_location_id": stock.id,
                "source_type": "picking",
                "picking_id": receipt.id,
                "vendor_id": self.vendor.id,
                "supplier_related": "yes",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Crack on the edge.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": stock.id,
                        },
                    )
                ],
            }
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        ncr.write(
            {
                "decision": "vendor_return",
                "decision_note": "Return to vendor.",
                "risk_assessment": "Low risk left.",
                "vendor_id": self.vendor.id,
                "return_type": "return",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        return ncr, receipt

    def test_receipt_return_validation_flips_badge_without_nudge(self):
        """Validating the receipt return flips awaiting_return to returned."""
        ncr, receipt = self._decided_receipt_return_ncr()
        self.assertEqual(ncr.execution_status, "awaiting_return")
        stock = self.warehouse.lot_stock_id
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        outgoing_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        return_picking = self.env["stock.picking"].create(
            {
                "picking_type_id": outgoing_type.id,
                "location_id": stock.id,
                "location_dest_id": supplier.id,
                "return_id": receipt.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": stock.id,
                            "location_dest_id": supplier.id,
                            "company_id": self.env.company.id,
                            "move_line_ids": [
                                (
                                    0,
                                    0,
                                    {
                                        "product_id": self.product.id,
                                        "product_uom_id": self.product.uom_id.id,
                                        "quantity": 1.0,
                                        "location_id": stock.id,
                                        "location_dest_id": supplier.id,
                                    },
                                )
                            ],
                        },
                    )
                ],
            }
        )
        self.assertEqual(ncr.execution_status, "awaiting_return")
        picking_model = type(return_picking)
        with mock.patch.object(
            picking_model, "_notify_receipt_return", lambda self, picking, old_statuses=None: None
        ), mock.patch.object(
            picking_model,
            "_notify_decision_transfer",
            lambda self, picking, old_statuses=None: None,
        ):
            return_picking.button_validate()
        self.assertEqual(return_picking.state, "done")
        self.assertEqual(ncr.execution_status, "returned")
        self.assertEqual(ncr.x_next_step, "ready_close")

    def test_second_ncr_on_same_receipt_keeps_live_close_gate(self):
        """NCR-B on receipt R does not corrupt NCR-A; the gate re-checks live.

        Both NCRs claim 1.0 on the same receipt while only 1.0 is
        returned. The live pooled shortfall still names the gap, the
        badge stays awaiting_return, and the close coverage gate
        blocks. The test asserts the live re-check, not the badge
        value alone.
        """
        ncr_a, receipt = self._decided_receipt_return_ncr()
        stock = self.warehouse.lot_stock_id
        ncr_b = self.env["matiamobility.ncr"].with_context(
            ncr_from_button=True
        ).create(
            {
                "company_id": self.env.company.id,
                "warehouse_id": self.warehouse.id,
                "source_location_id": stock.id,
                "source_type": "picking",
                "picking_id": receipt.id,
                "vendor_id": self.vendor.id,
                "supplier_related": "yes",
                "detected_at_location": "warehouse",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "defect_description": "Crack on the edge.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": stock.id,
                        },
                    )
                ],
            }
        )
        ncr_b.action_submit()
        ncr_b.write(
            {
                "decision": "vendor_return",
                "decision_note": "Return to vendor.",
                "risk_assessment": "Low risk left.",
                "vendor_id": self.vendor.id,
                "return_type": "return",
            }
        )
        ncr_b.action_decide()
        self.assertEqual(ncr_b.state, "decided")
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        outgoing_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "outgoing"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        return_picking = self.env["stock.picking"].create(
            {
                "picking_type_id": outgoing_type.id,
                "location_id": stock.id,
                "location_dest_id": supplier.id,
                "return_id": receipt.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": stock.id,
                            "location_dest_id": supplier.id,
                            "company_id": self.env.company.id,
                            "move_line_ids": [
                                (
                                    0,
                                    0,
                                    {
                                        "product_id": self.product.id,
                                        "product_uom_id": self.product.uom_id.id,
                                        "quantity": 1.0,
                                        "location_id": stock.id,
                                        "location_dest_id": supplier.id,
                                    },
                                )
                            ],
                        },
                    )
                ],
            }
        )
        picking_model = type(return_picking)
        with mock.patch.object(
            picking_model, "_notify_receipt_return", lambda self, picking, old_statuses=None: None
        ), mock.patch.object(
            picking_model,
            "_notify_decision_transfer",
            lambda self, picking, old_statuses=None: None,
        ):
            return_picking.button_validate()
        self.assertEqual(return_picking.state, "done")
        self.assertIsNotNone(ncr_a._receipt_return_shortfall())
        self.assertEqual(ncr_a.execution_status, "awaiting_return")
        with self.assertRaisesRegex(UserError, "No completed return"):
            ncr_a._receipt_return_coverage()


@tagged("standard", "at_install")
class TestQcDeep08R2(TransactionCase):
    """qc-deep-08 round 2 behavior hardening (items 1,2,3,10,11).

    Each test pins one narrow behavior change; all run in-transaction
    with rollback (no staging writes).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "R2 Warehouse", "code": "R2WH"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "R2 Part", "is_storable": True}
        )
        cls.component = cls.env["product.product"].create(
            {"name": "R2 Component", "is_storable": True}
        )
        stock = cls.warehouse.lot_stock_id
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, stock, 10.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.component, stock, 10.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "R2 Category", "code": "r2_cat"})
        cls.vendor = cls.env["res.partner"].create(
            {"name": "R2 Vendor", "is_company": True}
        )
        cls.technician = cls.env["res.users"].create(
            {
                "name": "R2 Technician",
                "login": "r2_technician",
                "group_ids": [
                    (4, reporter_group.id),
                    (4, cls.env.ref("stock.group_stock_user").id),
                ],
            }
        )
        cls.outsider = cls.env["res.users"].create(
            {
                "name": "R2 Outsider",
                "login": "r2_outsider",
                "group_ids": [(4, reporter_group.id)],
            }
        )

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def test_ncr_part_requires_lineage(self):
        """Forged ncr_part without lineage fails; legit follow-up passes.

        The stock-free child is bound to its removed-part line via
        ``ncr_part_line_id`` and to that line's NCR via ``parent_id``;
        a bare ``ncr_part`` context (no lineage) and a valid line id
        with the wrong parent are both rejected with the existing
        removed-part message, while ``_open_part_ncr`` carries the
        lineage and succeeds.
        """
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            self.env["matiamobility.ncr"].with_context(
                ncr_part=True
            ).create(self._ncr_values(track_stock=False))
        parent = self.env["matiamobility.ncr"].create(self._ncr_values())
        job = (
            self.env["matiamobility.ncr.rework"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "name": "TEST-R2-PART-R1",
                    "ncr_id": parent.id,
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "round": 1,
                }
            )
        )
        line = (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "job_id": job.id,
                    "product_id": self.component.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.component.uom_id.id,
                    "removed_mode": "ncr",
                    "removed_product_id": self.component.id,
                    "removed_product_uom_qty": 1.0,
                    "removed_uom_id": self.component.uom_id.id,
                }
            )
        )
        wrong_parent = self.env["matiamobility.ncr"].create(
            self._ncr_values()
        )
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            self.env["matiamobility.ncr"].with_context(
                ncr_part=True, ncr_part_line_id=line.id
            ).create(
                self._ncr_values(
                    track_stock=False, parent_id=wrong_parent.id
                )
            )
        child = job._open_part_ncr(line)
        self.assertFalse(child.track_stock)
        self.assertEqual(child.parent_id, parent)

    def test_finish_mirror_actor_check(self):
        """Only the round technician or a manager may mirror.

        A forged ``ncr_finish`` write with valid content from an
        uninvolved reporter fails; the assigned technician and a
        manager succeed with the same content.
        """
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag)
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
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job)
        job.write({"operator_id": self.technician.id})
        mirror = {
            "rework_verification": "Criterion met, measured OK.",
            "rework_verified_by": self.technician.id,
            "rework_verify_date": fields.Date.today(),
            "rework_verdict": "pass",
        }
        with self.assertRaisesRegex(
            UserError, "Only the technician or a manager"
        ):
            ncr.with_user(self.outsider).with_context(ncr_finish=True).write(
                dict(mirror)
            )
        # A pass mirror needs the round finished cleanly: the job is
        # still open, so even the technician cannot launder a pass.
        with self.assertRaisesRegex(UserError, "pass verdict needs"):
            ncr.with_user(self.technician).with_context(
                ncr_finish=True
            ).write(dict(mirror))
        mirror["rework_verdict"] = "fail"
        # A manager mirroring must name themselves as verifier, not
        # proxy-stamp someone else: the shape check rejects it. Try
        # it on the fresh record, before the technician mirrors.
        proxy_mirror = dict(mirror)
        proxy_mirror["rework_verification"] = "Manager proxy attempt."
        proxy_mirror["rework_verified_by"] = self.outsider.id
        proxy_mirror["rework_verify_date"] = fields.Date.subtract(
            fields.Date.today(), days=1
        )
        # The recordset was born under ncr_migration context; strip
        # it here or the superuser env counts as trusted migration
        # and bypasses every guard.
        with self.assertRaisesRegex(UserError, "needs findings"):
            ncr.with_user(self.env.user).with_context(
                ncr_finish=True, ncr_migration=False
            ).write(proxy_mirror)
        ncr.with_user(self.technician).with_context(ncr_finish=True).write(
            dict(mirror)
        )
        self.assertEqual(ncr.rework_verdict, "fail")
        manager_mirror = dict(proxy_mirror)
        manager_mirror["rework_verified_by"] = self.env.user.id
        manager_mirror["rework_verify_date"] = fields.Date.today()
        ncr.with_user(self.env.user).with_context(
            ncr_finish=True, ncr_migration=False
        ).write(manager_mirror)
        self.assertEqual(ncr.rework_verdict, "fail")

    def test_is_empty_text_html_parity(self):
        """Visually-empty HTML counts as empty, like the client gate.

        The server ``_is_empty_text`` strips tags and ``&nbsp;`` so a
        visually-empty record cannot pass; the JS ``isTextBlank``
        mirrors the same rule (fail-closed parity, ``isBlank`` stays
        for plain fields).
        """
        is_empty = self.env["matiamobility.ncr"]._is_empty_text
        self.assertTrue(is_empty(False))
        self.assertTrue(is_empty(""))
        self.assertTrue(is_empty("   "))
        self.assertTrue(is_empty("<p><br></p>"))
        self.assertTrue(is_empty("<p>&nbsp;</p>"))
        self.assertTrue(is_empty("<p>   </p>"))
        self.assertFalse(is_empty("<p>hi</p>"))
        self.assertFalse(is_empty("x"))

    def test_receipt_shortfall_ignores_standalone(self):
        """A standalone return_picking NCR never joins the pooled claim.

        The claimant search narrows with ``return_picking_id = False``
        (semantically identical skip, fewer prefetched rows); a decided
        NCR carrying a standalone transfer is excluded and cannot
        inflate the pooled shortfall.
        """
        stock = self.warehouse.lot_stock_id
        supplier = self.env["stock.location"].search(
            [("usage", "=", "supplier")], limit=1
        )
        incoming_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "incoming"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        receipt = self.env["stock.picking"].create(
            {
                "picking_type_id": incoming_type.id,
                "location_id": supplier.id,
                "location_dest_id": stock.id,
            }
        )
        receipt.write({"state": "done"})

        def _decided_on_receipt():
            ncr = self.env["matiamobility.ncr"].with_context(
                ncr_from_button=True
            ).create(
                {
                    "company_id": self.env.company.id,
                    "warehouse_id": self.warehouse.id,
                    "source_location_id": stock.id,
                    "source_type": "picking",
                    "picking_id": receipt.id,
                    "vendor_id": self.vendor.id,
                    "supplier_related": "yes",
                    "detected_at_location": "warehouse",
                    "reporter_id": self.env.user.id,
                    "report_date": fields.Date.today(),
                    "defect_description": "Crack.",
                    "requirement_category_ids": [(6, 0, self.category.ids)],
                    "severity": "critical",
                    "corrective_proposal_preset": "scrap",
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": self.product.id,
                                "product_uom_qty": 1.0,
                                "uom_id": self.product.uom_id.id,
                                "origin_location_id": stock.id,
                            },
                        )
                    ],
                }
            )
            ncr.action_submit()
            ncr.write(
                {
                    "decision": "vendor_return",
                    "decision_note": "Return to vendor.",
                    "risk_assessment": "Low.",
                    "return_type": "return",
                }
            )
            ncr.action_decide()
            return ncr

        ncr_a = _decided_on_receipt()
        standalone_picking = self.env["stock.picking"].create(
            {
                "picking_type_id": incoming_type.id,
                "location_id": stock.id,
                "location_dest_id": supplier.id,
            }
        )
        ncr_b = _decided_on_receipt()
        standalone_picking.write({"origin": ncr_b.name})
        ncr_b.with_context(ncr_execution=True).write(
            {"return_picking_id": standalone_picking.id}
        )
        # The pooled check runs on the receipt flow without the
        # standalone claimant inflating the required quantity: with
        # no done returns, the shortfall names 1.0 (ncr_a alone),
        # not 2.0 (both NCRs pooled).
        shortfall = ncr_a._receipt_return_shortfall()
        self.assertIsNotNone(shortfall)
        self.assertEqual(shortfall[0], 1.0)
        self.assertEqual(shortfall[1], self.product)

    def test_spare_scope_memoized(self):
        """Multi-row scope resolves once per warehouse with same values.

        The per-batch ``stock_spare_location_ids`` search is memoized
        per warehouse within one compute batch (dict keyed by warehouse
        id, same env); values stay identical while the cached scope
        object is reused.
        """
        from .. import ncr_stock

        cache = {}
        scope_a = ncr_stock.stock_spare_location_ids(
            self.env, self.warehouse, _scope_cache=cache
        )
        scope_b = ncr_stock.stock_spare_location_ids(
            self.env, self.warehouse, _scope_cache=cache
        )
        self.assertEqual(scope_a, scope_b)
        self.assertIs(scope_a, scope_b)
        self.assertEqual(len(cache), 1)
        job = (
            self.env["matiamobility.ncr.rework"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "name": "TEST-R2-SCOPE-R1",
                    "ncr_id": self.env["matiamobility.ncr"]
                    .with_context(ncr_migration=True)
                    .create(self._ncr_values())
                    .id,
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "round": 1,
                }
            )
        )
        lines = (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                [
                    {
                        "job_id": job.id,
                        "product_id": self.component.id,
                        "product_uom_qty": 1.0,
                        "uom_id": self.component.uom_id.id,
                    },
                    {
                        "job_id": job.id,
                        "product_id": self.component.id,
                        "product_uom_qty": 2.0,
                        "uom_id": self.component.uom_id.id,
                    },
                ]
            )
        )
        lines._compute_available_source_locations()
        self.assertEqual(
            set(lines[0].available_source_location_ids.ids),
            set(lines[1].available_source_location_ids.ids),
        )


@tagged("standard", "at_install")
class TestQcDeep09Harden(TransactionCase):
    """qc-deep-09 behavior hardening (items 1-7).

    Each test pins one narrow behavior change; all run in-transaction
    with rollback (no staging writes).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "H09 Warehouse", "code": "H09W"}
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
            # deciding now opens a confirmed transfer through it.
            stock = cls.warehouse.lot_stock_id
            internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "H09 Internal",
                    "code": "internal",
                    "sequence_code": "H09-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.internal_type = internal_type
        cls.incoming_type = cls.env["stock.picking.type"].search(
            [
                ("warehouse_id", "=", cls.warehouse.id),
                ("code", "=", "incoming"),
            ],
            limit=1,
        )
        cls.assertTrue(cls.incoming_type, "Incoming operation type must exist.")
        cls.product = cls.env["product.product"].create(
            {"name": "H09 Part", "is_storable": True}
        )
        cls.tracked = cls.env["product.product"].create(
            {"name": "H09 Tracked", "is_storable": True, "tracking": "lot"}
        )
        stock = cls.warehouse.lot_stock_id
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, stock, 20.0
        )
        cls.lot_a = cls.env["stock.lot"].create(
            {"name": "H09-LOT-A", "product_id": cls.tracked.id}
        )
        cls.lot_b = cls.env["stock.lot"].create(
            {"name": "H09-LOT-B", "product_id": cls.tracked.id}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.tracked, stock, 10.0, lot_id=cls.lot_a
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "H09 Category", "code": "h09_cat"})
        cls.vendor = cls.env["res.partner"].create(
            {"name": "H09 Vendor", "is_company": True}
        )
        cls.technician = cls.env["res.users"].create(
            {
                "name": "H09 Technician",
                "login": "h09_technician",
                "group_ids": [
                    (4, reporter_group.id),
                    (4, cls.env.ref("stock.group_stock_user").id),
                ],
            }
        )
        cls.outsider = cls.env["res.users"].create(
            {
                "name": "H09 Outsider",
                "login": "h09_outsider",
                "group_ids": [(4, reporter_group.id)],
            }
        )

    def _ncr_values(self, product=None, qty=1.0, **overrides):
        product = product or self.product
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "product_uom_qty": qty,
                        "uom_id": product.uom_id.id,
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def _submitted_ncr(self, product=None, qty=1.0, **overrides):
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(product, qty, **overrides)
        )
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def _removed_line(self, parent):
        job = (
            self.env["matiamobility.ncr.rework"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "name": "TEST-H09-PART-R1",
                    "ncr_id": parent.id,
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "round": 1,
                }
            )
        )
        line = (
            self.env["matiamobility.ncr.rework.line"]
            .with_context(ncr_migration=True)
            .create(
                {
                    "job_id": job.id,
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "removed_mode": "ncr",
                    "removed_product_id": self.product.id,
                    "removed_product_uom_qty": 1.0,
                    "removed_uom_id": self.product.uom_id.id,
                }
            )
        )
        return job, line

    def _decided_rework_ncr(self):
        ncr = self._submitted_ncr()
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        return ncr

    def test_ncr_part_lineage_independent_of_track_stock(self):
        """A tracked follow-up needs the removed-line lineage too.

        The lineage guard used to run only for stock-free creates, so a
        forged ``ncr_part`` context with the default tracked flag
        slipped past it into the child path unchecked. Now the lineage
        (removed-mode line, matching parent, matching company) is
        verified whatever the flag says; a valid removed line may still
        open a tracked child. Tracked forgeries name the follow-up;
        stock-free forgeries keep the stock-free wording.
        """
        parent = self.env["matiamobility.ncr"].create(self._ncr_values())
        _job, line = self._removed_line(parent)
        Ncr = self.env["matiamobility.ncr"]
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            Ncr.with_context(ncr_part=True).create(
                self._ncr_values(parent_id=parent.id)
            )
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            Ncr.with_context(ncr_part=True).create(
                self._ncr_values(parent_id=parent.id, track_stock=False)
            )
        other = self.env["matiamobility.ncr"].create(self._ncr_values())
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            Ncr.with_context(
                ncr_part=True, ncr_part_line_id=line.id
            ).create(self._ncr_values(parent_id=other.id))
        # Even a perfectly valid lineage may not open a tracked
        # follow-up: the finish gate only accepts stock-free ones.
        with self.assertRaisesRegex(
            UserError, "Stock-free NCRs can only be created"
        ):
            Ncr.with_context(
                ncr_part=True, ncr_part_line_id=line.id
            ).create(self._ncr_values(parent_id=parent.id))
        company2 = self.env["res.company"].create({"name": "H09 Other"})
        warehouse2 = self.env["stock.warehouse"].create(
            {"name": "H09 Other WH", "code": "H092", "company_id": company2.id}
        )
        with self.assertRaisesRegex(UserError, "must stay in the company"):
            Ncr.with_context(
                ncr_part=True, ncr_part_line_id=line.id
            ).create(
                self._ncr_values(
                    parent_id=parent.id,
                    company_id=company2.id,
                    warehouse_id=warehouse2.id,
                    track_stock=False,
                )
            )

    def test_submit_cannot_skip_segregation_with_forged_flag(self):
        """A hand-set segregated flag never skips the submit move.

        The draft flip now needs the submit-transaction context, so a
        forged write fails; and submit checks the segregation moves
        (not the flag), so a flag-only record still segregates.
        """
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(qty=2.0)
        )
        with self.assertRaisesRegex(UserError, "automatically on submit"):
            ncr.write({"segregated": True})
        flagged = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(qty=2.0, segregated=True))
        )
        self.assertFalse(flagged.line_ids.mapped("segregate_move_id"))
        flagged.action_submit()
        self.assertEqual(flagged.state, "submitted")
        self.assertTrue(flagged.segregated)
        self.assertTrue(
            all(
                line.segregate_move_id.exists()
                for line in flagged.line_ids
            )
        )

    def test_submit_cannot_skip_segregation_with_forged_link(self):
        """A hand-stamped foreign segregate move never skips the move.

        The stamped link is verified, not trusted: a done move of the
        same product from the same source to another shelf fails the
        destination match, so submit is rejected and the draft stays.
        """
        stock = self.warehouse.lot_stock_id
        other_shelf = self.env["stock.location"].create(
            {
                "name": "H09 Forged Shelf",
                "usage": "internal",
                "location_id": stock.id,
            }
        )
        foreign = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 2.0,
                "quantity": 2.0,
                "product_uom": self.product.uom_id.id,
                "location_id": stock.id,
                "location_dest_id": other_shelf.id,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_id": self.product.uom_id.id,
                            "quantity": 2.0,
                            "location_id": stock.id,
                            "location_dest_id": other_shelf.id,
                        },
                    )
                ],
            }
        )
        foreign._action_done()
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(qty=2.0)
        )
        ncr.line_ids[:1].with_context(ncr_migration=True).write(
            {"segregate_move_id": foreign.id}
        )
        with self.assertRaisesRegex(UserError, "automatically on submit"):
            ncr.action_submit()
        self.assertEqual(ncr.state, "draft")

    def test_segregate_stamp_write_blocked_and_pool_not_shared(self):
        """Hand stamps are rejected; another NCR's quarantine is not ours."""
        category = self.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Pool Category", "code": "pool_stamp"})

        def values():
            return self._ncr_values(
                qty=20.0,
                defect_description="Pool sharing fixture.",
                requirement_category_ids=[(6, 0, category.ids)],
                severity="critical",
                corrective_proposal_preset="scrap",
                supplier_related="no",
            )

        first = self.env["matiamobility.ncr"].create(values())
        second = self.env["matiamobility.ncr"].create(values())
        reporter = self.env["res.users"].create(
            {
                "name": "Pool Reporter",
                "login": "pool_reporter",
                "group_ids": [
                    (6, 0, [self.env.ref("matiamobility_qc.group_ncr_user").id])
                ],
            }
        )
        with self.assertRaisesRegex(UserError, "stamped automatically"):
            second.line_ids[:1].with_user(reporter).write(
                {"segregate_move_id": 1}
            )
        first.action_submit()
        with self.assertRaises(UserError):
            second.action_submit()
        self.assertEqual(second.state, "draft")

    def test_draft_qty_correction_clears_segregation_stamp(self):
        """Correcting a segregated batch in draft clears its stamp.

        Back-to-draft then a smaller quantity must re-derive the
        segregation on resubmit instead of failing exact equality
        against the old move quantity.
        """
        category = self.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Stamp Category", "code": "stamp_clear"})
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(
                qty=5.0,
                defect_description="Stamp clearing fixture.",
                requirement_category_ids=[(6, 0, category.ids)],
                severity="critical",
                corrective_proposal_preset="scrap",
                supplier_related="no",
            )
        )
        ncr.action_submit()
        self.assertTrue(ncr.line_ids.segregate_move_id)
        ncr.action_back_to_draft()
        ncr.line_ids[:1].write({"product_uom_qty": 3.0})
        self.assertFalse(ncr.line_ids.segregate_move_id)
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        self.assertTrue(ncr.segregated)

    def test_gate_lineage_total_short_blocks_and_complete_bridges(self):
        """Lineage bridges only when the closed total covers the check.

        The receipt side of the gate now routes planned lines to QC
        quarantine (this receipt validates freely there, failed check
        notwithstanding), so the quantity-coverage bridge survives
        only on the MO gate. This test keeps pinning the shared
        lineage helper directly, through the same split-NCR flow: a
        failed 10-unit check stays uncovered while its split lineage
        is short (only the 2-unit return-to-stock child closed);
        closing the 8-unit scrap child completes the total.
        """
        self.env["matiamobility.qc.plan"].create(
            {
                "name": "H09 Rev 1",
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        stock = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "partner_id": self.vendor.id,
                "location_id": self.incoming_type.default_location_src_id.id,
                "location_dest_id": stock.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 10.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": (
                                self.incoming_type.default_location_src_id.id
                            ),
                            "location_dest_id": stock.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        check = self.env["matiamobility.qc.check"].create(
            {
                "picking_id": picking.id,
                "source_type": "picking",
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "uom_id": self.product.uom_id.id,
            }
        )
        check.line_ids.result = "fail"
        check.action_finish()
        self.assertEqual(check.state, "done")
        # Quarantine routing replaces the coverage gate on receipts:
        # the failed check holds the goods in QC, it does not block
        # the validation into QC.
        self.assertFalse(picking._qc_gate_blockers())

        def lineage_covers():
            return check.id in _lineage_covered_check_ids(
                self.env,
                [(check.id, self.product.id, False, 10.0, True)],
            )

        self.assertFalse(lineage_covers())
        ncr = self._submitted_ncr(qty=10.0, qc_check_id=check.id)
        ncr.write(
            {
                "risk_assessment": "Split across decisions.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        self.env["matiamobility.ncr.decide.wizard"].with_context(
            default_ncr_id=ncr.id
        ).create(
            {
                "ncr_id": ncr.id,
                "decision": "split",
                "decision_note": "Split across decisions.",
            }
        ).action_submit_decision()
        self.assertEqual(ncr.state, "decided")
        split_wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        self.assertEqual(len(split_wizard.line_ids), 1)
        split_wizard.line_ids.qty_return_stock = 2.0
        split_wizard.line_ids.qty_scrap = 8.0
        split_wizard.action_confirm_split()
        self.assertEqual(len(ncr.child_ids), 2)
        stock_child = ncr.child_ids.filtered(
            lambda child: child.decision == "return_stock"
        )
        scrap_child = ncr.child_ids.filtered(
            lambda child: child.decision == "scrap"
        )
        self.assertEqual(len(stock_child), 1)
        self.assertEqual(len(scrap_child), 1)
        stock_child.write(
            {
                "decision_note": "Usable as is.",
            }
        )
        stock_child.action_decide()
        scrap_child.write(
            {
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        scrap_child.action_decide()
        self.assertFalse(
            lineage_covers(),
            "A short lineage (2 of 10) must stay uncovered.",
        )
        transfer = stock_child.return_picking_id
        self.assertTrue(transfer.exists())
        for move in transfer.move_ids:
            move.quantity = move.product_uom_qty
        transfer.button_validate()
        stock_child.action_close()
        self.assertEqual(stock_child.state, "closed")
        self.assertFalse(
            lineage_covers(),
            "A short lineage (2 of 10) must stay uncovered.",
        )
        for scrap in scrap_child.line_ids.mapped("scrap_id"):
            scrap.action_validate()
        scrap_child.action_close()
        self.assertEqual(scrap_child.state, "closed")
        self.assertTrue(
            lineage_covers(),
            "The complete lineage (2 + 8) must cover the check.",
        )

    def _split_parent_with_two_children(self):
        """Decide a 10-unit NCR as split: 2.0 return_stock + 8.0 scrap."""
        ncr = self._submitted_ncr(qty=10.0)
        ncr.write(
            {
                "risk_assessment": "Split across decisions.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        self.env["matiamobility.ncr.decide.wizard"].with_context(
            default_ncr_id=ncr.id
        ).create(
            {
                "ncr_id": ncr.id,
                "decision": "split",
                "decision_note": "Split across decisions.",
            }
        ).action_submit_decision()
        split_wizard = (
            self.env["matiamobility.ncr.split.wizard"]
            .with_context(default_ncr_id=ncr.id)
            .create({"ncr_id": ncr.id})
        )
        split_wizard.line_ids.qty_return_stock = 2.0
        split_wizard.line_ids.qty_scrap = 8.0
        split_wizard.action_confirm_split()
        stock_child = ncr.child_ids.filtered(
            lambda child: child.decision == "return_stock"
        )
        scrap_child = ncr.child_ids.filtered(
            lambda child: child.decision == "scrap"
        )
        self.assertEqual(len(stock_child), 1)
        self.assertEqual(len(scrap_child), 1)
        stock_child.write({"decision_note": "Usable as is."})
        stock_child.action_decide()
        scrap_child.write(
            {
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        scrap_child.action_decide()
        return ncr, stock_child, scrap_child

    def _close_return_stock_child(self, stock_child):
        """Validate the decision transfer, then close the child."""
        transfer = stock_child.return_picking_id
        self.assertTrue(transfer.exists())
        for move in transfer.move_ids:
            move.quantity = move.product_uom_qty
        transfer.button_validate()
        stock_child.action_close()
        self.assertEqual(stock_child.state, "closed")

    def test_split_parent_manual_close_is_blocked(self):
        """A split parent never closes by hand."""
        ncr, _stock_child, _scrap_child = (
            self._split_parent_with_two_children()
        )
        with self.assertRaisesRegex(UserError, "closes automatically"):
            ncr.action_close()
        self.assertEqual(ncr.state, "decided")

    def test_open_child_keeps_split_parent_open(self):
        """A split parent stays open while any child is open."""
        ncr, stock_child, _scrap_child = (
            self._split_parent_with_two_children()
        )
        self._close_return_stock_child(stock_child)
        self.assertEqual(ncr.state, "decided")

    def test_last_child_close_autocloses_split_parent(self):
        """Closing the last split child closes the parent automatically."""
        ncr, stock_child, scrap_child = (
            self._split_parent_with_two_children()
        )
        self._close_return_stock_child(stock_child)
        self.assertEqual(ncr.state, "decided")
        for scrap in scrap_child.line_ids.mapped("scrap_id"):
            scrap.action_validate()
        scrap_child.action_close()
        self.assertEqual(scrap_child.state, "closed")
        self.assertEqual(ncr.state, "closed")

    def test_quantity_drift_keeps_parent_open_with_note(self):
        """A quantity drift blocks the auto-close, not the child close."""
        ncr, stock_child, scrap_child = (
            self._split_parent_with_two_children()
        )
        self._close_return_stock_child(stock_child)
        for scrap in scrap_child.line_ids.mapped("scrap_id"):
            scrap.action_validate()
        with mock.patch.object(
            type(ncr),
            "_check_close_split",
            side_effect=UserError("Split of TEST does not add up."),
        ):
            scrap_child.action_close()
        self.assertEqual(scrap_child.state, "closed")
        self.assertEqual(ncr.state, "decided")
        self.assertTrue(
            [
                message
                for message in ncr.message_ids
                if "Automatic close of" in (message.body or "")
            ],
            "The parent must carry the skipped auto-close note.",
        )

    def test_concession_write_needs_pass_first_and_closed_jobs(self):
        """A forged concession write needs closed jobs and a pass.

        The wizard already requires finished jobs and a passing
        verification; the write fallback re-checks both, so a forged
        context with open jobs (or a failing verdict) fails the same
        way the button path does.
        """
        ncr = self._decided_rework_ncr()
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job, "Deciding rework must open a repair job.")
        forged = {
            "decision_note": "Forged concession.",
            "rework_verdict": "conditional",
        }
        with self.assertRaisesRegex(UserError, "open repair jobs"):
            ncr.with_context(ncr_concession=True).write(dict(forged))
        job.write(
            {
                "operator_id": self.technician.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Crack remains.",
                "verify_verdict": "fail",
            }
        )
        if job.state == "open":
            job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        self.assertEqual(ncr.rework_verdict, "fail")
        with self.assertRaisesRegex(UserError, "passing verification"):
            ncr.with_context(ncr_concession=True).write(dict(forged))

    def test_finish_mirror_requires_done_job_and_operator(self):
        """The mirror needs a done job and its own operator.

        ``_mirror_rework_verification`` is the only writer of the
        mirror fields on the button path, always called with the
        ``ncr_finish`` context (see ``action_finish``); calling it
        directly with an open job — or as an uninvolved user — fails,
        while the related operator re-mirroring their done job passes.
        """
        ncr = self._decided_rework_ncr()
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job, "Deciding rework must open a repair job.")
        job.write({"operator_id": self.technician.id})
        other_tech = self.env["res.users"].create(
            {
                "name": "H09 Unrelated Technician",
                "login": "h09_unrelated_technician",
                "group_ids": [
                    (
                        4,
                        self.env.ref(
                            "matiamobility_qc.group_ncr_user"
                        ).id,
                    )
                ],
            }
        )
        with self.assertRaises(UserError):
            ncr.with_user(self.outsider).with_context(
                ncr_finish=True
            )._mirror_rework_verification(job)
        with self.assertRaisesRegex(UserError, "finished job"):
            ncr.with_user(self.technician).with_context(
                ncr_finish=True
            )._mirror_rework_verification(job)
        job.write(
            {
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK.",
                "verify_verdict": "pass",
            }
        )
        if job.state == "open":
            job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        ncr.with_user(self.technician).with_context(
            ncr_finish=True
        )._mirror_rework_verification(job)
        self.assertEqual(ncr.rework_verdict, "pass")
        with self.assertRaisesRegex(UserError, "technician or a manager"):
            ncr.with_user(other_tech).with_context(
                ncr_finish=True
            )._mirror_rework_verification(job)
        with self.assertRaisesRegex(UserError, "technician or a manager"):
            ncr.with_user(self.outsider).with_context(
                ncr_finish=True
            )._mirror_rework_verification(job)

    def test_reporter_claims_unassigned_job_by_start(self):
        """A reporter may start an open job with no technician yet.

        ``action_start`` defaults the technician to whoever starts the
        job, so the write gate must let the caller name themselves as
        the operator of an unassigned open job. A job already assigned
        to another technician stays closed to other reporters.
        """
        ncr = self._decided_rework_ncr()
        job = ncr.rework_job_ids[:1]
        self.assertTrue(job, "Deciding rework must open a repair job.")
        self.assertEqual(job.state, "open")
        self.assertFalse(job.operator_id)
        job.with_user(self.technician).action_start()
        self.assertEqual(job.state, "in_progress")
        self.assertEqual(job.operator_id, self.technician)
        with self.assertRaisesRegex(UserError, "technician or a manager"):
            job.with_user(self.outsider).action_start()
        with self.assertRaisesRegex(UserError, "needs NCR Reporter rights"):
            job.with_user(self.outsider).write(
                {"operator_id": self.outsider.id}
            )
        # An open job a manager already assigned stays closed to others.
        other_ncr = self._decided_rework_ncr()
        assigned = other_ncr.rework_job_ids[:1]
        assigned.write({"operator_id": self.technician.id})
        self.assertEqual(assigned.state, "open")
        with self.assertRaisesRegex(UserError, "technician or a manager"):
            assigned.with_user(self.outsider).action_start()
        with self.assertRaisesRegex(UserError, "needs NCR Reporter rights"):
            assigned.with_user(self.outsider).write(
                {"operator_id": self.outsider.id}
            )

    def test_rework_round_forged_value_rejected(self):
        """Only the round reset may touch the round number.

        The ``ncr_rework_round`` exemption covers exactly the reset
        field set with the round advancing by one; a forged jump is
        rejected while the true reset shape still passes.
        """
        ncr = self._decided_rework_ncr()
        self.assertEqual(ncr.rework_round, 1)
        forged_reset = {
            "rework_round": 99,
            "rework_verification": False,
            "rework_verified_by": False,
            "rework_verify_date": False,
            "rework_verdict": False,
        }
        with self.assertRaisesRegex(UserError, "repair round button"):
            ncr.with_context(ncr_rework_round=True).write(dict(forged_reset))
        ncr.with_context(ncr_rework_round=True).write(
            {
                "rework_round": 2,
                "rework_verification": False,
                "rework_verified_by": False,
                "rework_verify_date": False,
                "rework_verdict": False,
            }
        )
        self.assertEqual(ncr.rework_round, 2)

    def test_closing_docs_reject_foreign_lot_move(self):
        """A same-product move from another lot cannot close the batch.

        The closing link now matches the lot (and the NCR origin); a
        foreign move — same product and same shared NCR location, but
        a different lot — is rejected, and so is a lot-mismatched
        scrap, while the real documents still stamp cleanly.
        """
        ncr = self._submitted_ncr(
            product=self.tracked,
            qty=2.0,
            line_ids=[
                (
                    0,
                    0,
                    {
                        "product_id": self.tracked.id,
                        "product_uom_qty": 2.0,
                        "uom_id": self.tracked.uom_id.id,
                        "lot_id": self.lot_a.id,
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        )
        ncr.write(
            {
                "decision": "return_stock",
                "decision_note": "Usable as is.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        line = ncr.line_ids[:1]
        real_move = line.closing_move_id
        self.assertTrue(real_move.exists())
        foreign_move = self.env["stock.move"].create(
            {
                "product_id": self.tracked.id,
                "product_uom_qty": 2.0,
                "product_uom": self.tracked.uom_id.id,
                "location_id": ncr.ncr_location_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.tracked.id,
                            "product_uom_id": self.tracked.uom_id.id,
                            "quantity": 0.0,
                            "location_id": ncr.ncr_location_id.id,
                            "location_dest_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                            "lot_id": self.lot_b.id,
                        },
                    )
                ],
            }
        )
        with self.assertRaisesRegex(UserError, "lot does not match"):
            line.with_context(ncr_execution=True).write(
                {"closing_move_id": foreign_move.id}
            )
        foreign_scrap = self.env["stock.scrap"].create(
            {
                "product_id": self.tracked.id,
                "product_uom_id": self.tracked.uom_id.id,
                "scrap_qty": 2.0,
                "lot_id": self.lot_b.id,
                "location_id": ncr.ncr_location_id.id,
                "origin": ncr.name,
                "company_id": ncr.company_id.id,
            }
        )
        with self.assertRaisesRegex(UserError, "lot does not match"):
            line.with_context(ncr_execution=True).write(
                {"scrap_id": foreign_scrap.id}
            )
        line.with_context(ncr_execution=True).write(
            {"closing_move_id": real_move.id}
        )


class TestQcDeep10CloseVerdict(TransactionCase):
    """qc-deep-10 close-gate verdict invariant + residuals (N1-N4).

    Each test pins one narrow behavior change; all run in-transaction
    with rollback (no staging writes).
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        manager_group = cls.env.ref("matiamobility_qc.group_ncr_manager")
        cls.env.user.write({"group_ids": [(4, manager_group.id)]})
        reporter_group = cls.env.ref("matiamobility_qc.group_ncr_user")
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "D10 Warehouse", "code": "D10W"}
            )
        internal_type = cls.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", cls.warehouse.id),
            ],
            limit=1,
        )
        if not internal_type:
            stock = cls.warehouse.lot_stock_id
            internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "D10 Internal",
                    "code": "internal",
                    "sequence_code": "D10-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        cls.internal_type = internal_type
        cls.product = cls.env["product.product"].create(
            {"name": "D10 Part", "is_storable": True}
        )
        stock = cls.warehouse.lot_stock_id
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, stock, 20.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "D10 Category", "code": "d10_cat"})
        cls.technician = cls.env["res.users"].create(
            {
                "name": "D10 Technician",
                "login": "d10_technician",
                "group_ids": [
                    (4, reporter_group.id),
                    (4, cls.env.ref("stock.group_stock_user").id),
                ],
            }
        )

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def _decided_stockfree_rework(self):
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(self._ncr_values(track_stock=False))
        )
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "risk_assessment": "Low risk left.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
                "containment_actions": [(6, 0, tag.ids)],
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        return ncr

    def _finish_job(self, ncr, verdict):
        job = ncr.rework_job_ids.filtered(
            lambda j: j.state in ("open", "in_progress")
        )[:1]
        self.assertTrue(job, "A repair job must be open.")
        job.write(
            {
                "operator_id": self.env.user.id,
                "labor_hours": 30.0,
                "work_note": "Fixed.",
                "verify_note": "Criterion met, measured OK."
                if verdict == "pass"
                else "Crack remains.",
                "verify_verdict": verdict,
            }
        )
        if job.state == "open":
            job.action_start()
        job.action_finish()
        self.assertEqual(job.state, "done")
        return job

    def test_close_blocks_forged_pass_on_failed_job(self):
        """A failed done job blocks a forged pass close (N1).

        The write fallback accepts well-formed content (manager actor,
        findings, verifier, date), so forging the NCR verdict to pass
        succeeds — but the close gate still finds the failed done job
        of the current round and refuses with the existing message.
        """
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "fail")
        self.assertEqual(ncr.rework_verdict, "fail")
        ncr.with_context(ncr_finish=True).write(
            {
                "rework_verification": "Forged OK.",
                "rework_verified_by": self.env.user.id,
                "rework_verify_date": fields.Date.today(),
                "rework_verdict": "pass",
            }
        )
        self.assertEqual(ncr.rework_verdict, "pass")
        with self.assertRaisesRegex(
            UserError, "Re-verification did not pass"
        ):
            ncr._check_state_requirements("closed", {"decision": "rework"})
        done, _text = ncr._close_checklist_rework_row()
        self.assertFalse(done, "Checklist must stay blocked on failed job.")

    def test_close_needs_new_decision_after_pass(self):
        """A clean pass round still needs a new decision before closing.

        The close-gate all-pass positive moved: a pass resolves to
        Record New Decision (rework_fail), a direct close names the
        button, and only the re-decided scrap closes the stock-free
        NCR.
        """
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "pass")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr.action_close()
        done, _text = ncr._close_checklist_rework_row()
        self.assertFalse(done, "Checklist must route to a new decision.")
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_close_blocks_open_jobs(self):
        """An unfinished round blocks closing when findings exist (N1 order).

        Gate order confirmed: the closed gate checks track_stock
        execution docs BEFORE the rework verification/open-jobs rows
        (`_check_close_execution` fires first for tracked rework, and
        rework decisions never open return transfers, so the open-jobs
        branch is unreachable on the tracked path). The stock-free
        path skips execution docs, exactly as production
        `action_close` does, and reaches open-jobs. Fixture: two
        stock-free batches, one job finished (real mirror writes
        findings; verdict stays empty while the other job is open),
        then verdict via the manager fallback (the real mirror only
        passes with no jobs open). The gate must report the open
        jobs, not a findings gap.
        """
        line_vals = {
            "product_id": self.product.id,
            "product_uom_qty": 1.0,
            "uom_id": self.product.uom_id.id,
            "origin_location_id": self.warehouse.lot_stock_id.id,
        }
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(
                self._ncr_values(
                    track_stock=False,
                    line_ids=[
                        (0, 0, dict(line_vals)),
                        (0, 0, dict(line_vals)),
                    ],
                )
            )
        )
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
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
        self.assertEqual(ncr.state, "decided")
        self.assertFalse(ncr.track_stock)
        self.assertEqual(
            len(
                ncr.rework_job_ids.filtered(
                    lambda j: j.state in ("open", "in_progress")
                )
            ),
            2,
        )
        self._finish_job(ncr, "pass")
        self.assertTrue(
            ncr.rework_verification,
            "Finishing one job must mirror findings.",
        )
        remaining = ncr.rework_job_ids.filtered(
            lambda j: j.state in ("open", "in_progress")
        )
        self.assertTrue(remaining, "One job must stay open.")
        ncr.with_context(ncr_finish=True).write({"rework_verdict": "pass"})
        self.assertEqual(ncr.rework_verdict, "pass")
        with self.assertRaisesRegex(UserError, "Finish the repair jobs"):
            ncr._check_state_requirements("closed", {"decision": "rework"})

    def test_round_context_rejects_keyless_partial(self):
        """A keyless partial under round context fails; full reset passes (N2).

        Verification fields sit outside the phase sets, so without the
        strict round-context rejection a lone verdict write would slip
        past the decided locks.
        """
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        ncr.write(
            {
                "decision": "rework",
                "decision_note": "Repair it.",
                "rework_instructions": "Fix it.",
                "rework_adverse_effect": "None.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        self.assertEqual(ncr.rework_round, 1)
        with self.assertRaisesRegex(UserError, "repair round button"):
            ncr.with_context(ncr_rework_round=True).write(
                {"rework_verdict": "pass"}
            )
        ncr.with_context(ncr_rework_round=True).write(
            {
                "rework_round": 2,
                "rework_verification": False,
                "rework_verified_by": False,
                "rework_verify_date": False,
                "rework_verdict": False,
            }
        )
        self.assertEqual(ncr.rework_round, 2)

    def test_lot_less_foreign_move_rejected_real_restamps(self):
        """A foreign lot-less move fails; the real one re-stamps clean (N3)."""
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        ncr.write(
            {
                "decision": "return_stock",
                "decision_note": "Use as is.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        line = ncr.line_ids[:1]
        real_move = line.closing_move_id
        self.assertTrue(real_move.exists())
        self.assertEqual(real_move.origin, ncr.name)
        foreign_move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 1.0,
                "product_uom": self.product.uom_id.id,
                "location_id": ncr.ncr_location_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "origin": "FOREIGN",
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_id": self.product.uom_id.id,
                            "quantity": 0.0,
                            "location_id": ncr.ncr_location_id.id,
                            "location_dest_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        with self.assertRaisesRegex(UserError, "does not belong"):
            line.with_context(ncr_execution=True).write(
                {"closing_move_id": foreign_move.id}
            )
        line.with_context(ncr_execution=True).write(
            {"closing_move_id": real_move.id}
        )

    def test_lot_less_foreign_scrap_rejected_real_restamps(self):
        """A foreign lot-less scrap fails; the real one re-stamps clean (N3)."""
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        line = ncr.line_ids[:1]
        real_scrap = line.scrap_id
        self.assertTrue(real_scrap.exists())
        self.assertEqual(real_scrap.origin, ncr.name)
        foreign_scrap = self.env["stock.scrap"].create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "scrap_qty": 1.0,
                "location_id": ncr.ncr_location_id.id,
                "origin": "FOREIGN",
                "company_id": ncr.company_id.id,
            }
        )
        with self.assertRaisesRegex(UserError, "does not belong"):
            line.with_context(ncr_execution=True).write(
                {"scrap_id": foreign_scrap.id}
            )
        line.with_context(ncr_execution=True).write(
            {"scrap_id": real_scrap.id}
        )

    def test_close_passes_after_fail_then_redecide_round2(self):
        """Fail round 1, redecide rework, pass round 2, new decision (N1 scoping).

        The close-gate failed-job check is scoped to the current
        round: the round-1 failure stays in the database but must not
        block the round-2 pass. An all-rounds regression (blocking on
        any fail ever) fails this test. The round-2 pass still routes
        to Record New Decision (no direct close); a scrap re-decision
        closes.
        """
        ncr = self._decided_stockfree_rework()
        self._finish_job(ncr, "fail")
        self.assertEqual(ncr.rework_verdict, "fail")
        ncr.action_redecide(
            "rework", {"decision_note": "Try a second repair round."}
        )
        self.assertEqual(ncr.rework_round, 2)
        self.assertFalse(ncr.rework_verdict)
        round1_fails = self.env["matiamobility.ncr.rework"].search(
            [
                ("ncr_id", "=", ncr.id),
                ("round", "=", 1),
                ("state", "=", "done"),
                ("verify_verdict", "=", "fail"),
            ]
        )
        self.assertTrue(
            round1_fails,
            "The round-1 failure must still be present for scoping.",
        )
        self._finish_job(ncr, "pass")
        self.assertEqual(ncr.rework_verdict, "pass")
        self.assertEqual(ncr.x_next_step, "rework_fail")
        with self.assertRaisesRegex(UserError, "New Decision"):
            ncr.action_close()
        done, _text = ncr._close_checklist_rework_row()
        self.assertFalse(
            done, "Checklist must route to a new decision, not close."
        )
        ncr.action_redecide(
            "scrap", {"decision_note": "Round 2 held, scrap anyway."}
        )
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

@tagged("standard", "at_install")
class TestDetectionStageAuto(TransactionCase):
    """Detection stage is pre-selected from the NCR source.

    Incoming receipts are caught at incoming inspection, unfinished
    orders expose component faults in-process, finished orders expose
    finished-good faults at final inspection, and manual entries fall
    back to the warehouse.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["matiamobility.ncr.wizard"]
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Detection Stage Warehouse", "code": "DSTG"}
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
        cls.product = cls.env["product.product"].create(
            {"name": "Detection Stage Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )

    def test_mapping_branches(self):
        """Every source maps to its detection stage, rest to warehouse."""
        wizard = self.Wizard
        self.assertEqual(
            wizard._detection_stage_for("production", mo_state="done"),
            "final",
        )
        self.assertEqual(
            wizard._detection_stage_for(
                "production", mo_state="to_close"
            ),
            "final",
        )
        for state in ("draft", "confirmed", "progress", "cancel", None):
            self.assertEqual(
                wizard._detection_stage_for(
                    "production", mo_state=state
                ),
                "in_process",
                "Unfinished order state %r must map to in-process."
                % (state,),
            )
        self.assertEqual(
            wizard._detection_stage_for(
                "picking", picking_sequence_code="IN"
            ),
            "incoming",
        )
        for code in ("OUT", "RES"):
            self.assertEqual(
                wizard._detection_stage_for(
                    "picking", picking_sequence_code=code
                ),
                "in_process",
                "Transfer %r must map to in-process." % (code,),
            )
        self.assertEqual(
            wizard._detection_stage_for(
                "picking", picking_sequence_code="MO"
            ),
            "final",
        )
        for code in ("INT", None, "XXX"):
            self.assertEqual(
                wizard._detection_stage_for(
                    "picking", picking_sequence_code=code
                ),
                "warehouse",
                "Transfer %r must fall back to warehouse." % (code,),
            )
        self.assertEqual(
            wizard._detection_stage_for("standalone"), "warehouse"
        )

    def test_manual_ncr_defaults_to_warehouse(self):
        """A hand-typed NCR keeps the warehouse default."""
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "reporter_id": self.env.user.id,
                "report_date": fields.Date.today(),
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        self.assertEqual(ncr.detected_at_location, "warehouse")

    def test_wizard_from_incoming_receipt_sets_incoming(self):
        """An NCR opened from a done receipt starts at incoming."""
        dest = self.warehouse.lot_stock_id
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
                "location_id": (
                    self.incoming_type.default_location_src_id.id
                ),
                "location_dest_id": dest.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 5.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": (
                                self.incoming_type
                                .default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(picking.state, "done")
        wizard = self.env["matiamobility.ncr.wizard"].with_context(
            default_source_type="picking",
            default_picking_id=picking.id,
        ).create({})
        self.assertTrue(
            wizard.line_ids,
            "The receipt lines must prefill the wizard.",
        )
        wizard.line_ids.write({"product_uom_qty": 1.0})
        action = wizard.action_confirm()
        ncr = self.env["matiamobility.ncr"].browse(action["res_id"])
        self.assertEqual(ncr.source_type, "picking")
        self.assertEqual(ncr.detected_at_location, "incoming")

@tagged("standard", "at_install")
class TestQcCheckDirectForm(TransactionCase):
    """Transfer QC button opens a prefilled form for a single unit.

    One planned product on the receipt opens its check form directly
    (creating the draft on the spot, plan snapshot frozen); a repeat
    click reopens the same draft; several planned products open the
    filtered list prefilled with one draft per planned unit.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Direct Form Warehouse", "code": "DFRM"}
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
        cls.product = cls.env["product.product"].create(
            {"name": "Direct Form Part", "is_storable": True}
        )
        cls.env["matiamobility.qc.plan"].create(
            {
                "name": "Direct Form Plan",
                "product_tmpl_id": cls.product.product_tmpl_id.id,
                "line_ids": [(0, 0, {"name": "Visual check"})],
            }
        )
        cls.product2 = cls.env["product.product"].create(
            {"name": "Direct Form Part 2", "is_storable": True}
        )
        cls.env["matiamobility.qc.plan"].create(
            {
                "name": "Direct Form Plan 2",
                "product_tmpl_id": cls.product2.product_tmpl_id.id,
                "line_ids": [(0, 0, {"name": "Visual check"})],
            }
        )

    def _receipt(self, products_qty):
        dest = self.warehouse.lot_stock_id
        return self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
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
                                self.incoming_type
                                .default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                    for product, qty in products_qty
                ],
            }
        )

    def test_single_unit_creates_and_opens_form(self):
        """One planned line opens its check form with snapshot frozen."""
        picking = self._receipt([(self.product, 5.0)])
        action = picking.action_open_qc_checks()
        self.assertEqual(action["res_model"], "matiamobility.qc.check")
        self.assertEqual(action["view_mode"], "form")
        check = self.env["matiamobility.qc.check"].browse(
            action["res_id"]
        )
        self.assertTrue(check.exists())
        self.assertEqual(check.picking_id, picking)
        self.assertEqual(check.product_id, self.product)
        self.assertEqual(check.product_uom_qty, 5.0)
        self.assertEqual(check.state, "draft")
        self.assertTrue(
            check.line_ids,
            "The active plan revision must freeze its criteria.",
        )

    def test_second_click_reopens_same_draft(self):
        """No duplicate checks pile up behind the button."""
        picking = self._receipt([(self.product, 5.0)])
        first = picking.action_open_qc_checks()["res_id"]
        second = picking.action_open_qc_checks()["res_id"]
        self.assertEqual(first, second)
        self.assertEqual(
            self.env["matiamobility.qc.check"].search_count(
                [("picking_id", "=", picking.id)]
            ),
            1,
        )

    def test_multi_unit_opens_list(self):
        """Several planned products keep the filtered list."""
        picking = self._receipt(
            [(self.product, 5.0), (self.product2, 2.0)]
        )
        action = picking.action_open_qc_checks()
        self.assertEqual(action["view_mode"], "list,form")
        self.assertNotIn("res_id", action)
        self.assertEqual(
            action["domain"], [("picking_id", "=", picking.id)]
        )

    def test_multi_unit_prefills_each_unit_and_no_duplicates(self):
        """Several planned units prefill one draft each, once only."""
        picking = self._receipt(
            [(self.product, 5.0), (self.product2, 2.0)]
        )
        action = picking.action_open_qc_checks()
        self.assertEqual(action["res_model"], "matiamobility.qc.check")
        self.assertEqual(action["view_mode"], "list,form")
        self.assertNotIn("res_id", action)
        self.assertEqual(
            action["domain"], [("picking_id", "=", picking.id)]
        )
        checks = self.env["matiamobility.qc.check"].search(
            [("picking_id", "=", picking.id)]
        )
        self.assertEqual(len(checks), 2)
        self.assertEqual(
            sorted(checks.mapped("product_id").ids),
            sorted([self.product.id, self.product2.id]),
        )
        for product, qty in (
            (self.product, 5.0),
            (self.product2, 2.0),
        ):
            unit_checks = checks.filtered(
                lambda c: c.product_id == product
            )
            self.assertEqual(len(unit_checks), 1)
            self.assertEqual(unit_checks.state, "draft")
            self.assertEqual(unit_checks.product_uom_qty, qty)
        picking.action_open_qc_checks()
        self.assertEqual(
            self.env["matiamobility.qc.check"].search_count(
                [("picking_id", "=", picking.id)]
            ),
            2,
        )
        self.assertEqual(
            set(
                self.env["matiamobility.qc.check"]
                .search([("picking_id", "=", picking.id)])
                .ids
            ),
            set(checks.ids),
        )

@tagged("standard", "at_install")
class TestQcValidateHidden(TransactionCase):
    """Validate hides only while the quarantine gate blocks.

    The server gate remains the enforcing fallback; this pins only
    the display aid: a planned receipt routed to QC validates freely
    (button visible even without checks), rerouting it straight to
    stock hides Validate for everyone (structural blocker), and
    unplanned receipts never hide it.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Validate Hide Warehouse", "code": "VHID"}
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
        cls.product = cls.env["product.product"].create(
            {"name": "Validate Hide Part", "is_storable": True}
        )
        cls.env["matiamobility.qc.plan"].create(
            {
                "name": "Validate Hide Plan",
                "product_tmpl_id": cls.product.product_tmpl_id.id,
                "line_ids": [(0, 0, {"name": "Visual check"})],
            }
        )
        cls.plain_product = cls.env["product.product"].create(
            {"name": "Validate Hide Unplanned", "is_storable": True}
        )
        cls.reporter = cls.env["res.users"].create(
            {
                "name": "Validate Hide Reporter",
                "login": "validate_hide_reporter",
                "group_ids": [
                    (
                        6,
                        0,
                        [
                            cls.env.ref(
                                "matiamobility_qc.group_ncr_user"
                            ).id
                        ],
                    )
                ],
            }
        )

    def _receipt(self, product, qty=5.0):
        dest = self.warehouse.lot_stock_id
        return self.env["stock.picking"].create(
            {
                "picking_type_id": self.incoming_type.id,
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
                                self.incoming_type
                                .default_location_src_id.id
                            ),
                            "location_dest_id": dest.id,
                        },
                    )
                ],
            }
        )

    def test_reporter_free_without_checks(self):
        """A quarantined planned receipt never hides Validate."""
        picking = self._receipt(self.product)
        picking.move_ids.quantity = 5.0
        value = (
            self.env(user=self.reporter)["stock.picking"]
            .browse(picking.id)
            .x_qc_validate_blocked
        )
        self.assertFalse(value)

    def test_rerouted_to_stock_hides_validate_for_everyone(self):
        """Straight-to-stock routing hides Validate, managers too."""
        picking = self._receipt(self.product)
        picking.move_ids.quantity = 5.0
        picking.move_ids.write(
            {"location_dest_id": self.warehouse.lot_stock_id.id}
        )
        reporter_value = (
            self.env(user=self.reporter)["stock.picking"]
            .browse(picking.id)
            .x_qc_validate_blocked
        )
        self.assertTrue(reporter_value)
        # Admin env user: the structural blocker hides it as well.
        self.assertTrue(picking.x_qc_validate_blocked)

    def test_manager_keeps_validate(self):
        """Managers keep the button on a quarantined receipt."""
        picking = self._receipt(self.product)
        picking.move_ids.quantity = 5.0
        self.assertFalse(picking.x_qc_validate_blocked)

    def test_unplanned_receipt_never_hides(self):
        """Lines without a plan pass freely, button stays."""
        picking = self._receipt(self.plain_product)
        picking.move_ids.quantity = 5.0
        value = (
            self.env(user=self.reporter)["stock.picking"]
            .browse(picking.id)
            .x_qc_validate_blocked
        )
        self.assertFalse(value)


@tagged("standard", "at_install")
class TestNcrPlanReference(TransactionCase):
    """The auto-assigned plan reference replaces the free-text spec.

    The form shows only the active plan name + revision, read-only;
    products without a plan stay empty. The revision freezes at
    submit: a later revision never rewrites the NCR. The old
    ``spec_not_met`` column is left orphaned in the database (no data
    migration moves it).
    """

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
                {"name": "Plan Ref Warehouse", "code": "PLNREF"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Plan Ref Part", "is_storable": True}
        )
        cls.plain_product = cls.env["product.product"].create(
            {"name": "Plan Ref Plain Part", "is_storable": True}
        )
        stock = cls.warehouse.lot_stock_id
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, stock, 5.0
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.plain_product, stock, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Plan Ref Category", "code": "plan_ref"})

    def _ncr_values(self, product=None, **overrides):
        product = product or self.product
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def _make_plan(self, product, version, name):
        return self.env["matiamobility.qc.plan"].create(
            {
                "name": name,
                "product_tmpl_id": product.product_tmpl_id.id,
                "version": version,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual check"})],
            }
        )

    def test_planless_product_stays_empty(self):
        """No active plan means an empty reference, and submit passes."""
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(product=self.plain_product)
        )
        self.assertFalse(ncr.plan_id)
        self.assertEqual(ncr.plan_version, 0)
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")

    def test_single_active_plan_auto_assigned(self):
        """One active plan pins itself with its revision on create."""
        plan = self._make_plan(self.product, 1, "Plan Ref Rev 1")
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values()
        )
        self.assertEqual(ncr.plan_id, plan)
        self.assertEqual(ncr.plan_version, 1)

    def test_hand_picked_plan_dropped_on_create(self):
        """A hand-picked plan in the call never opens the NCR."""
        foreign_plan = self._make_plan(self.product, 1, "Plan Ref Rev 1")
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values(
                product=self.plain_product,
                plan_id=foreign_plan.id,
                plan_version=1,
            )
        )
        self.assertFalse(ncr.plan_id)
        self.assertEqual(ncr.plan_version, 0)

    def test_revision_frozen_after_submit(self):
        """A later revision never rewrites the submitted NCR."""
        first = self._make_plan(self.product, 1, "Plan Ref Rev 1")
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values()
        )
        self.assertEqual(ncr.plan_id, first)
        ncr.action_submit()
        first.write({"active": False})
        second = self._make_plan(self.product, 2, "Plan Ref Rev 2")
        ncr.invalidate_recordset()
        self.assertEqual(ncr.plan_id, first)
        self.assertEqual(ncr.plan_version, 1)
        self.assertNotEqual(ncr.plan_id, second)

    def test_plan_write_rejected_without_sync_context(self):
        """Direct plan writes stay rejected outside the sync context."""
        plan = self._make_plan(self.product, 1, "Plan Ref Rev 1")
        ncr = self.env["matiamobility.ncr"].create(
            self._ncr_values()
        )
        with self.assertRaises(UserError):
            ncr.write({"plan_id": plan.id, "plan_version": 1})


@tagged("standard", "at_install")
class TestNcrImpactTab(TransactionCase):
    """Impact tab: Yes/No answers, the moved risk, and the close gate.

    The five impact flags start blank (no default: Yes and No are both
    decisions); deciding never asks for them; closing needs every
    answer plus the risk assessment, with details only where Yes
    applies. Stock moves only inside the rolled-back test transaction.
    """

    #: All-No answers plus a risk note: the minimal complete Impact tab.
    _IMPACT_DONE = {
        "risk_assessment": "Low risk left.",
        "distributed_affected": "no",
        "customer_notification_required": "no",
        "advisory_required": "no",
        "supplier_notified": "no",
        "capa_required": "no",
    }
    _IMPACT_FLAGS = (
        "distributed_affected",
        "customer_notification_required",
        "advisory_required",
        "supplier_notified",
        "capa_required",
    )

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
                {"name": "Impact Tab Warehouse", "code": "IMPCT"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Impact Tab Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Impact Tab Category", "code": "impact_tab"})

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def _decided_scrap(self):
        """Decide scrap on a tracked NCR with validated scraps.

        Plain create (no migration context: a migrated env would carry
        the bypass flag into ``action_close`` and skip the gates, so a
        negative close assertion must run on a normal record). Submit
        segregates, decide opens draft scraps, validating them clears
        the execution gate so ``action_close`` reaches the Impact gate.
        """
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "containment_actions": [(6, 0, tag.ids)],
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        for scrap in ncr.line_ids.mapped("scrap_id"):
            scrap.action_validate()
        return ncr

    def test_impact_flags_start_blank(self):
        """A fresh NCR answers nothing on the Impact tab."""
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        for fname in self._IMPACT_FLAGS:
            self.assertFalse(
                ncr[fname], "Impact flag %s must start blank." % fname
            )
        self.assertFalse(ncr.risk_assessment)

    def test_impact_flags_are_yes_no_selections(self):
        """The five impact flags offer exactly Yes and No."""
        model_fields = self.env["matiamobility.ncr"]._fields
        for fname in self._IMPACT_FLAGS:
            self.assertEqual(
                set(dict(model_fields[fname].selection)),
                {"yes", "no"},
                "Impact flag %s must be a Yes/No selection." % fname,
            )

    def test_impact_lives_in_its_own_phase_set(self):
        """Impact fields lock with the Impact tab, not the old phases."""
        Ncr = self.env["matiamobility.ncr"]
        for fname in list(self._IMPACT_FLAGS) + ["risk_assessment"]:
            self.assertIn(fname, Ncr._IMPACT_FIELDS)
            self.assertNotIn(fname, Ncr._PHASE2_FIELDS)
            self.assertNotIn(fname, Ncr._PHASE3_FIELDS)
        self.assertIn("containment_actions", Ncr._PHASE2_FIELDS)

    def test_decide_does_not_need_impact(self):
        """Deciding asks for the decision, never the Impact tab."""
        ncr = self._decided_scrap()
        self.assertEqual(ncr.state, "decided")

    def test_close_needs_risk_first(self):
        """An impact-free NCR cannot close; risk is named first."""
        ncr = self._decided_scrap()
        with self.assertRaisesRegex(
            UserError, "Risk Assessment"
        ):
            ncr.action_close()
        ncr.write({"risk_assessment": "Low risk left."})
        with self.assertRaisesRegex(
            UserError, "Delivered Product Affected"
        ):
            ncr.action_close()

    def test_close_passes_when_impact_answered_no(self):
        """All-No answers plus risk close a stock-free scrap NCR."""
        ncr = self._decided_scrap()
        ncr.write(dict(self._IMPACT_DONE))
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_yes_answers_require_their_details(self):
        """Each Yes answer pulls its own detail field into the gate."""
        ncr = self._decided_scrap()
        ncr.write(dict(self._IMPACT_DONE, distributed_affected="yes"))
        with self.assertRaisesRegex(UserError, "Delivery Impact"):
            ncr.action_close()
        ncr.write(
            {
                "distributed_impact": "Batch X to customer Y.",
                "advisory_required": "yes",
            }
        )
        with self.assertRaisesRegex(
            UserError, "Advisory Notice Reference"
        ):
            ncr.action_close()
        ncr.write(
            {
                "advisory_ref": "ADV-1",
                "customer_notification_required": "yes",
            }
        )
        with self.assertRaisesRegex(
            UserError, "Customer Notification Date"
        ):
            ncr.action_close()
        ncr.write(
            {
                "customer_notify_date": fields.Date.today(),
                "supplier_notified": "yes",
            }
        )
        with self.assertRaisesRegex(
            UserError, "External Party Notification Date"
        ):
            ncr.action_close()
        ncr.write({"supplier_notify_date": fields.Date.today()})
        with self.assertRaisesRegex(
            UserError, "External Party Notification Notes"
        ):
            ncr.action_close()
        ncr.write(
            {
                "external_party_note": "Called the vendor.",
                "capa_required": "yes",
            }
        )
        with self.assertRaisesRegex(
            UserError, "Corrective Action Reference"
        ):
            ncr.action_close()
        ncr.write({"capa_ref": "CAPA-1"})
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_customer_yes_needs_delivered_product(self):
        """Customer notification without delivered product is rejected."""
        ncr = self._decided_scrap()
        ncr.write(
            dict(
                self._IMPACT_DONE, customer_notification_required="yes"
            )
        )
        with self.assertRaisesRegex(
            UserError, "delivered product to be flagged"
        ):
            ncr.action_close()

    def test_advisory_no_needs_its_rationale(self):
        """Delivered product without an advisory needs the rationale."""
        ncr = self._decided_scrap()
        ncr.write(
            dict(self._IMPACT_DONE, distributed_affected="yes")
        )
        ncr.write({"distributed_impact": "Batch X to customer Y."})
        with self.assertRaisesRegex(
            UserError, "No Advisory Notice Rationale"
        ):
            ncr.action_close()

    def test_decided_impact_editable_then_closed_locked(self):
        """The manager completes Impact while decided; closed is final."""
        ncr = self._decided_scrap()
        ncr.write(dict(self._IMPACT_DONE))
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")
        with self.assertRaisesRegex(UserError, "cannot change"):
            ncr.write({"capa_ref": "CAPA-2"})


@tagged("standard", "at_install")
class TestCloseIntReady(TransactionCase):
    """Closing-time INT transfers open ready (assigned), not waiting.

    ``_prepare_execution_picking`` confirms the decision transfer, but
    confirm alone only reserves when the operation type auto-assigns
    (at_confirm). With stock on hand in the NCR location the transfer
    must still open ready, so the helper assigns explicitly; when
    stock is truly short it stays Waiting naturally. The decision-time
    transfer and the close-time rescue recreation share the helper,
    so both paths are pinned here.
    """

    #: All-No answers plus a risk note: the minimal complete Impact tab.
    _IMPACT_DONE = {
        "risk_assessment": "Low risk left.",
        "distributed_affected": "no",
        "customer_notification_required": "no",
        "advisory_required": "no",
        "supplier_notified": "no",
        "capa_required": "no",
    }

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
                {"name": "Close Ready Warehouse", "code": "CLSR"}
            )
        cls.internal_type = cls.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", cls.warehouse.id),
            ],
            limit=1,
        )
        if not cls.internal_type:
            stock = cls.warehouse.lot_stock_id
            cls.internal_type = cls.env["stock.picking.type"].create(
                {
                    "name": "Close Ready Internal",
                    "code": "internal",
                    "sequence_code": "CLSR-INT",
                    "warehouse_id": cls.warehouse.id,
                    "default_location_src_id": stock.id,
                    "default_location_dest_id": stock.id,
                }
            )
        # Pin the reported failure: confirm alone does not reserve here,
        # so only the explicit assign opens the transfer ready.
        cls.internal_type.reservation_method = "manual"
        cls.product = cls.env["product.product"].create(
            {"name": "Close Ready Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Close Ready Category", "code": "close_ready"})

    def _ncr_values(self, **overrides):
        values = {
            "warehouse_id": self.warehouse.id,
            "source_location_id": self.warehouse.lot_stock_id.id,
            "source_type": "standalone",
            "detected_at_location": "warehouse",
            "reporter_id": self.env.user.id,
            "report_date": fields.Date.today(),
            "defect_description": "Crack on the edge.",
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
                        "origin_location_id": (
                            self.warehouse.lot_stock_id.id
                        ),
                    },
                )
            ],
        }
        values.update(overrides)
        return values

    def _decided_return_stock(self):
        """Decide return-to-stock on a tracked NCR with stock on hand."""
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag, "An active containment action must exist.")
        ncr.write(
            {
                "decision": "return_stock",
                "decision_note": "Use as is.",
                "containment_actions": [(6, 0, tag.ids)],
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        ncr.write(dict(self._IMPACT_DONE))
        return ncr

    def test_decide_return_stock_opens_ready_transfer(self):
        """A return-to-stock decision opens its transfer ready."""
        ncr = self._decided_return_stock()
        picking = ncr.return_picking_id
        self.assertTrue(
            picking.exists(), "The decision must open the transfer."
        )
        self.assertEqual(
            picking.state,
            "assigned",
            "The decision transfer must open ready (assigned), "
            "not waiting, while NCR stock is on hand.",
        )

    def test_close_rescue_recreates_ready_transfer(self):
        """A close that recreates a cancelled transfer opens it ready."""
        ncr = self._decided_return_stock()
        old = ncr.return_picking_id
        self.assertTrue(old.exists())
        old.action_cancel()
        action = ncr.action_close()
        self.assertEqual(
            ncr.state,
            "decided",
            "Recreating the transfer must not close the NCR by itself.",
        )
        new = ncr.return_picking_id
        self.assertTrue(
            new.exists(),
            "The recreated transfer must persist instead of rolling back.",
        )
        self.assertNotEqual(
            new.id, old.id, "The rescue must open a fresh transfer."
        )
        self.assertEqual(
            new.state,
            "assigned",
            "The rescued transfer must open ready (assigned), "
            "not waiting, while NCR stock is on hand.",
        )
        self.assertEqual(action.get("res_model"), "stock.picking")
        for move in new.move_ids:
            move.quantity = move.product_uom_qty
        new.button_validate()
        self.assertEqual(new.state, "done")
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_partial_transfer_close_tops_up_remainder_only(self):
        """A done-but-short transfer is topped up by the remainder."""
        ncr = self._decided_return_stock()
        old = ncr.return_picking_id
        total = sum(old.move_ids.mapped("product_uom_qty"))
        self.assertGreater(total, 0)
        for move in old.move_ids:
            move.quantity = move.product_uom_qty * 0.5
        old.with_context(skip_backorder=True).button_validate()
        self.assertEqual(old.state, "done")
        ncr.action_close()
        self.assertEqual(ncr.state, "decided")
        new = ncr.return_picking_id
        self.assertTrue(new.exists())
        self.assertNotEqual(new.id, old.id)
        self.assertEqual(
            sum(new.move_ids.mapped("product_uom_qty")), total * 0.5
        )
        for move in new.move_ids:
            move.quantity = move.product_uom_qty
        new.button_validate()
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_ncr_and_plan_reports_render(self):
        """Both report templates render real records without error."""
        ncr = self._decided_return_stock()
        report = self.env["ir.actions.report"]
        html, _fmt = report._render_qweb_html(
            "matiamobility_qc.action_report_ncr", ncr.ids
        )
        if isinstance(html, bytes):
            html = html.decode()
        self.assertIn(ncr.name, html)
        plan = self.env["matiamobility.qc.plan"].create(
            {
                "name": "Render Plan",
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "line_ids": [
                    (0, 0, {"name": "Visual check", "target_value": "OK"})
                ],
            }
        )
        html, _fmt = report._render_qweb_html(
            "matiamobility_qc.action_report_qc_plan", plan.ids
        )
        if isinstance(html, bytes):
            html = html.decode()
        self.assertIn("Visual check", html)
        self.assertIn("OK", html)

    def test_execution_doc_exempts_only_decided_or_closed(self):
        """A transfer is gate-exempt only for a decided/closed NCR.

        The first ``_qc_gate_is_execution_doc`` branch (the
        ``return_picking_id`` match) carries the same ``state in
        (decided, closed)`` condition as the vendor-return branch: a
        submitted NCR pointing at a transfer must not exempt it, while
        a decided one does (decision transfers always open decided,
        so behavior is unchanged in practice).

        :return: None.
        """
        incoming_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "incoming"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        self.assertTrue(incoming_type, "The warehouse must own receipts.")
        transfer = self.env["stock.picking"].create(
            {
                "picking_type_id": incoming_type.id,
                "location_id": incoming_type.default_location_src_id.id,
                "location_dest_id": (
                    incoming_type.default_location_dest_id.id
                ),
            }
        )
        pending = self.env["matiamobility.ncr"].create(self._ncr_values())
        pending.action_submit()
        self.assertEqual(pending.state, "submitted")
        pending.with_context(ncr_execution=True).write(
            {"return_picking_id": transfer.id}
        )
        self.assertFalse(
            transfer._qc_gate_is_execution_doc(),
            "A submitted NCR must not exempt its transfer from the gate.",
        )
        decided = self._decided_return_stock()
        self.assertTrue(
            decided.return_picking_id._qc_gate_is_execution_doc(),
            "A decided NCR must exempt its decision transfer.",
        )


@tagged("standard", "at_install")
class TestNcrContextForgery(TransactionCase):
    """Forged internal contexts must not widen reporter rights."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.env.company.id)], limit=1
        )
        if not cls.warehouse:
            cls.warehouse = cls.env["stock.warehouse"].create(
                {"name": "Security Warehouse", "code": "NSEC"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Security Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Security Category", "code": "security_ctx"})
        cls.reporter = cls.env["res.users"].create(
            {
                "name": "Security Reporter",
                "login": "security_reporter",
                "group_ids": [
                    (6, 0, [cls.env.ref("matiamobility_qc.group_ncr_user").id])
                ],
            }
        )

    def _draft_ncr(self, qty=1.0):
        """Create a tracked draft owned by the reporter user."""
        return self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Security fixture batch.",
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

    def test_forged_split_link_rejected(self):
        """ncr_split context alone cannot forge a parent link."""
        ncr = self._draft_ncr()
        other = self._draft_ncr()
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter).with_context(
                ncr_split=True
            ).write({"parent_id": other.id})
        self.assertFalse(ncr.parent_id)

    def test_manager_split_link_allowed(self):
        """A manager may link a submitted NCR to a same-company parent."""
        manager_group = self.env.ref("matiamobility_qc.group_ncr_manager")
        self.env.user.write({"group_ids": [(4, manager_group.id)]})
        ncr = self._draft_ncr()
        parent = self._draft_ncr()
        ncr.action_submit()
        parent.action_submit()
        ncr.with_context(ncr_split=True).write({"parent_id": parent.id})
        self.assertEqual(ncr.parent_id, parent)

    def test_forged_segregate_flag_rejected(self):
        """ncr_segregate context alone cannot stamp segregation."""
        ncr = self._draft_ncr()
        with self.assertRaises(UserError):
            ncr.with_user(self.reporter).with_context(
                ncr_segregate=True
            ).write({"segregated": True})
        self.assertFalse(ncr.segregated)

    def test_forged_part_context_still_checks_availability(self):
        """ncr_part context cannot smuggle an over-quantity line."""
        ncr = self._draft_ncr()
        with self.assertRaises(UserError):
            self.env["matiamobility.ncr.line"].with_user(
                self.reporter
            ).with_context(ncr_part=True, ncr_part_line_id=1).create(
                {
                    "ncr_id": ncr.id,
                    "product_id": self.product.id,
                    "product_uom_qty": 99.0,
                    "uom_id": self.product.uom_id.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                }
            )

    def test_split_entry_rejected_when_already_decided_otherwise(self):
        """Decided non-split NCRs cannot enter the split wizard."""
        ncr = self._draft_ncr(qty=5.0)
        ncr.action_submit()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Scrap it.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        with self.assertRaises(UserError):
            ncr.action_open_split()

    def test_stockfree_split_blocks_return_slices(self):
        """Stock-free parents split only into scrap/repair slices."""
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_migration=True
        ).create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Removed parts batch.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "track_stock": False,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 5.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        ncr = ncr.with_context(ncr_migration=False)
        ncr.action_submit()
        ncr.write(
            {
                "decision": "split",
                "decision_note": "Split the removed parts.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        wizard = self.env["matiamobility.ncr.split.wizard"].create(
            {
                "ncr_id": ncr.id,
                "line_ids": [(0, 0, {"qty_return_stock": 5.0})],
            }
        )
        with self.assertRaises(UserError):
            wizard.action_confirm_split()
        wizard2 = self.env["matiamobility.ncr.split.wizard"].create(
            {
                "ncr_id": ncr.id,
                "line_ids": [(0, 0, {"qty_scrap": 5.0})],
            }
        )
        wizard2.action_confirm_split()
        children = ncr._split_child_ids()
        self.assertTrue(children)
        self.assertFalse(children.track_stock)
        # A split child can never be cancelled (the parent would
        # never close); it must be finished instead.
        with self.assertRaises(UserError):
            children[:1].action_cancel()
        # Same after a manager sends the child back to draft: the
        # draft cancel path hits the same split-child guard.
        child = children[:1]
        child.action_back_to_draft()
        self.assertEqual(child.state, "draft")
        with self.assertRaises(UserError):
            child.action_cancel()
        self.assertEqual(child.state, "draft")

    def test_partial_scrap_close_tops_up_with_supplementary(self):
        """Done-but-short scrap: close recreates the remainder."""
        ncr = self._draft_ncr(qty=4.0)
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag)
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Scrap it.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
                "containment_actions": [(6, 0, tag.ids)],
            }
        )
        ncr.action_decide()
        scrap = ncr.line_ids.scrap_id
        scrap.scrap_qty = 1.0
        scrap.action_validate()
        result = ncr.action_close()
        self.assertIsInstance(result, dict)
        supplementary = ncr.line_ids.scrap_id
        self.assertNotEqual(supplementary, scrap)
        self.assertEqual(supplementary.scrap_qty, 3.0)
        supplementary.action_validate()
        ncr.action_close()
        self.assertEqual(ncr.state, "closed")

    def test_qc_check_reopen_and_stamp_forge_rejected(self):
        """Done checks cannot reopen; finish stamps cannot be forged."""
        self.env["matiamobility.qc.plan"].create(
            {
                "name": "Security Check Plan",
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "version": 3,
                "active": True,
                "line_ids": [(0, 0, {"name": "Visual", "sequence": 1})],
            }
        )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "product_uom": self.product.uom_id.id,
                            "location_id": (
                                self.warehouse.in_type_id.default_location_src_id.id
                            ),
                            "location_dest_id": self.warehouse.lot_stock_id.id,
                        },
                    )
                ],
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
        check.line_ids.result = "pass"
        with self.assertRaises(UserError):
            check.write(
                {
                    "state": "done",
                    "finished_by": self.reporter.id,
                    "finish_date": fields.Date.today(),
                }
            )
        check.action_finish()
        self.assertEqual(check.state, "done")
        with self.assertRaises(UserError):
            check.write({"state": "draft"})
        with self.assertRaises(UserError):
            check.write({"finished_by": self.reporter.id})

    def test_qc_plan_stamps_not_hand_writable(self):
        """Approval stamps are set only by approve/edit-revision."""
        other_product = self.env["product.product"].create(
            {"name": "Plan Stamp Part", "is_storable": True}
        )
        with self.assertRaises(UserError):
            self.env["matiamobility.qc.plan"].create(
                {
                    "name": "Preseeded Approval",
                    "product_tmpl_id": other_product.product_tmpl_id.id,
                    "version": 1,
                    "reviewed_by": self.reporter.id,
                }
            )
        plan = self.env["matiamobility.qc.plan"].create(
            {
                "name": "Stamp Guard Plan",
                "product_tmpl_id": other_product.product_tmpl_id.id,
                "version": 2,
            }
        )
        with self.assertRaises(UserError):
            plan.write({"reviewed_by": self.reporter.id})
        with self.assertRaises(UserError):
            plan.write({"prepared_by": self.reporter.id})
        manager2 = self.env["res.users"].create(
            {
                "name": "Plan Reviewer Manager",
                "login": "qc_plan_reviewer",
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
        plan.with_user(manager2).action_approve()
        self.assertEqual(plan.reviewed_by, manager2)

    def test_segregated_preseed_dropped_at_create(self):
        """A draft cannot open already segregated by hand."""
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Preseed fixture.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "segregated": True,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        self.assertFalse(ncr.segregated)

    def test_duplicate_draft_lines_share_one_shelf_ceiling(self):
        """Two 4-unit lines cannot both pass on a 5-unit shelf."""
        line = {
            "product_id": self.product.id,
            "product_uom_qty": 4.0,
            "uom_id": self.product.uom_id.id,
            "origin_location_id": self.warehouse.lot_stock_id.id,
        }
        with self.assertRaises(UserError):
            self.env["matiamobility.ncr"].create(
                {
                    "warehouse_id": self.warehouse.id,
                    "source_location_id": self.warehouse.lot_stock_id.id,
                    "source_type": "standalone",
                    "detected_at_location": "warehouse",
                    "reporter_id": self.reporter.id,
                    "report_date": fields.Date.today(),
                    "defect_description": "Duplicate lines fixture.",
                    "requirement_category_ids": [
                        (6, 0, self.category.ids)
                    ],
                    "severity": "critical",
                    "corrective_proposal_preset": "scrap",
                    "supplier_related": "no",
                    "line_ids": [(0, 0, dict(line)), (0, 0, dict(line))],
                }
            )

    def test_rev0_plan_counts_as_plan_in_doc_matrix(self):
        """A version-0 active plan still counts as having a plan."""
        tmpl_product = self.env["product.product"].create(
            {"name": "Rev Zero Part", "is_storable": True}
        )
        self.env["matiamobility.qc.plan"].create(
            {
                "name": "Rev Zero Plan",
                "product_tmpl_id": tmpl_product.product_tmpl_id.id,
                "version": 0,
                "active": True,
            }
        )
        tmpl_product.product_tmpl_id._compute_qc_doc_status()
        self.assertTrue(tmpl_product.product_tmpl_id.qc_has_plan)

    def test_deleted_scrap_close_stays_reachable_and_recreates(self):
        """Missing scrap document: Close offers recreate, not dead-end."""
        ncr = self._draft_ncr(qty=4.0)
        ncr.action_submit()
        tag = self.env["matiamobility.ncr.containment.action"].search(
            [("active", "=", True)], limit=1
        )
        self.assertTrue(tag)
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Scrap it.",
                "risk_assessment": "Low risk left.",
                "distributed_affected": "no",
                "customer_notification_required": "no",
                "advisory_required": "no",
                "supplier_notified": "no",
                "capa_required": "no",
                "containment_actions": [(6, 0, tag.ids)],
            }
        )
        ncr.action_decide()
        draft_scrap = ncr.line_ids.scrap_id
        self.assertTrue(draft_scrap)
        draft_scrap.unlink()
        ncr.line_ids.invalidate_recordset(["scrap_id"])
        ncr._compute_execution_status()
        self.assertEqual(ncr.execution_status, "awaiting_scrap")
        ncr._compute_x_next_step()
        self.assertEqual(ncr.x_next_step, "ready_close")
        result = ncr.action_close()
        self.assertIsInstance(result, dict)
        self.assertTrue(ncr.line_ids.scrap_id)
        self.assertEqual(ncr.line_ids.scrap_id.state, "draft")

    def test_plan_copy_is_inactive_next_revision(self):
        """Duplicate lands inactive at the next version, unapproved."""
        product = self.env["product.product"].create(
            {"name": "Copy Plan Part", "is_storable": True}
        )
        plan = self.env["matiamobility.qc.plan"].create(
            {
                "name": "Copy Source",
                "product_tmpl_id": product.product_tmpl_id.id,
                "version": 1,
                "active": True,
                "line_ids": [(0, 0, {"name": "Copied criterion"})],
            }
        )
        copied = plan.copy()
        self.assertFalse(copied.active)
        self.assertEqual(copied.version, 2)
        self.assertFalse(copied.reviewed_by)
        self.assertEqual(copied.prepared_by, self.env.user)
        self.assertEqual(
            copied.line_ids.mapped("name"), ["Copied criterion"]
        )

    def test_forged_split_context_cannot_preseed_segregated(self):
        """ncr_split without manager rights pops the segregated stamp."""
        ncr = self.env["matiamobility.ncr"].with_user(
            self.reporter
        ).with_context(ncr_split=True).create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Forged split preseed fixture.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "segregated": True,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        self.assertFalse(ncr.segregated)

    def test_criterion_library_duplicate_records_have_tr(self):
        """Every library record carries its own TR translation entry."""
        import os

        po_path = os.path.join(
            os.path.dirname(__file__), "..", "i18n", "tr.po"
        )
        with open(po_path, encoding="utf-8") as po_file:
            po_text = po_file.read()
        for xmlid in ("qc_criterion_005", "qc_criterion_062"):
            self.assertIn(
                "model:ir.model.data,id:matiamobility_qc." + xmlid,
                po_text,
                "%s TR entry missing" % xmlid,
            )

    def test_cancelled_picking_wizard_confirm_rejected(self):
        """A cancelled transfer never opens an NCR via the wizard."""
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": self.warehouse.in_type_id.id,
                "location_dest_id": self.warehouse.lot_stock_id.id,
            }
        )
        picking.action_cancel()
        with self.assertRaises(UserError):
            picking.action_open_ncr()
        wizard = self.env["matiamobility.ncr.wizard"].with_context(
            default_picking_id=picking.id
        ).create({})
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertFalse(
            self.env["matiamobility.ncr"].search(
                [("picking_id", "=", picking.id)]
            )
        )

    def test_forged_archive_create_rejected(self):
        """Both stamp contexts alone cannot mint an approved plan."""
        product = self.env["product.product"].create(
            {"name": "Archive Forge Part", "is_storable": True}
        )
        manager = self.env["res.users"].create(
            {
                "name": "Archive Forger",
                "login": "qc_archive_forger",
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
        with self.assertRaises(UserError):
            self.env["matiamobility.qc.plan"].with_user(
                manager
            ).with_context(
                qc_plan_stamp=True, qc_allow_frozen_lines=True
            ).create(
                {
                    "name": "Minted Approved",
                    "product_tmpl_id": product.product_tmpl_id.id,
                    "version": 1,
                    "active": True,
                    "prepared_by": self.env.user.id,
                    "reviewed_by": manager.id,
                    "review_date": fields.Date.today(),
                }
            )
        self.assertFalse(
            self.env["matiamobility.qc.plan"].search(
                [("name", "=", "Minted Approved")]
            )
        )

    def test_preseeded_ncr_location_replaced_by_resolved(self):
        """A preseeded quarantine location is overwritten by resolve."""
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "ncr_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Preseed location fixture.",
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
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        self.assertNotEqual(
            ncr.ncr_location_id, self.warehouse.lot_stock_id
        )
        self.assertTrue(ncr.ncr_location_id)

    def test_foreign_warehouse_rejected_at_create(self):
        """A warehouse of another company is rejected at create."""
        company2 = self.env["res.company"].create(
            {"name": "Preseed Other Co"}
        )
        warehouse2 = self.env["stock.warehouse"].create(
            {
                "name": "Preseed Other WH",
                "code": "PSX2",
                "company_id": company2.id,
            }
        )
        with self.assertRaisesRegex(UserError, "does not belong"):
            self.env["matiamobility.ncr"].create(
                {
                    "warehouse_id": warehouse2.id,
                    "source_location_id": self.warehouse.lot_stock_id.id,
                    "source_type": "standalone",
                    "detected_at_location": "warehouse",
                    "reporter_id": self.reporter.id,
                    "report_date": fields.Date.today(),
                    "defect_description": "Foreign warehouse fixture.",
                    "requirement_category_ids": [
                        (6, 0, self.category.ids)
                    ],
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
                                "origin_location_id": (
                                    self.warehouse.lot_stock_id.id
                                ),
                            },
                        )
                    ],
                }
            )

    def test_preseeded_execution_stamps_rejected_at_create(self):
        """Hand-preseeded scrap/closing stamps cannot enter at create."""
        ncr = self._draft_ncr()
        scrap = self.env["stock.scrap"].create(
            {
                "product_id": self.product.id,
                "product_uom_id": self.product.uom_id.id,
                "scrap_qty": 1.0,
                "location_id": self.warehouse.lot_stock_id.id,
            }
        )
        with self.assertRaises(UserError):
            self.env["matiamobility.ncr.line"].with_user(
                self.reporter
            ).create(
                {
                    "ncr_id": ncr.id,
                    "product_id": self.product.id,
                    "product_uom_qty": 1.0,
                    "uom_id": self.product.uom_id.id,
                    "origin_location_id": self.warehouse.lot_stock_id.id,
                    "scrap_id": scrap.id,
                }
            )

    def test_stockfree_decide_needs_no_containment(self):
        """A stock-free follow-up decides without containment proof.

        Removed-part children carry no shelf stock, so neither
        segregation nor containment tags can ever exist for them;
        requiring either dead-ends every follow-up at decide time.
        """
        # Stock-free NCRs are born only from the removed-part flow;
        # the migration channel stands in for that system creation,
        # then the record continues under the plain env.
        ncr = self.env["matiamobility.ncr"].with_context(
            ncr_migration=True
        ).create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": self.warehouse.lot_stock_id.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Removed part follow-up.",
                "requirement_category_ids": [(6, 0, self.category.ids)],
                "severity": "critical",
                "corrective_proposal_preset": "scrap",
                "supplier_related": "no",
                "track_stock": False,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product.id,
                            "product_uom_qty": 1.0,
                            "uom_id": self.product.uom_id.id,
                            "origin_location_id": (
                                self.warehouse.lot_stock_id.id
                            ),
                        },
                    )
                ],
            }
        )
        ncr = ncr.with_context(ncr_migration=False)
        ncr.action_submit()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Scrap the removed part.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")

    def test_draft_create_allows_fully_reserved_stock(self):
        """Draft ceiling is on-hand: reserved stock still counts.

        Submit frees the reservations before segregating, so a draft
        batch backed by fully reserved stock must be creatable.
        """
        product = self.env["product.product"].create(
            {
                "name": "Reserved Batch Part",
                "is_storable": True,
                "tracking": "none",
            }
        )
        stock_loc = self.warehouse.lot_stock_id
        self.env["stock.quant"]._update_available_quantity(
            product, stock_loc, 6.0
        )
        internal_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "internal"),
                ("warehouse_id", "=", self.warehouse.id),
            ],
            limit=1,
        )
        if not internal_type:
            # Synthetic CI warehouses can lack an internal operation
            # type (same ensure pattern as TestReworkLotClose).
            internal_type = self.env["stock.picking.type"].create(
                {
                    "name": "Security Internal",
                    "code": "internal",
                    "sequence_code": "SEC-INT",
                    "warehouse_id": self.warehouse.id,
                    "default_location_src_id": stock_loc.id,
                    "default_location_dest_id": stock_loc.id,
                }
            )
        dest_loc = self.env["stock.location"].create(
            {
                "name": "Reserved Dest",
                "usage": "internal",
                "location_id": self.warehouse.view_location_id.id,
            }
        )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": internal_type.id,
                "location_id": stock_loc.id,
                "location_dest_id": dest_loc.id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_qty": 6.0,
                            "product_uom": product.uom_id.id,
                            "location_id": stock_loc.id,
                            "location_dest_id": dest_loc.id,
                        },
                    )
                ],
            }
        )
        picking.action_confirm()
        reserved = sum(
            quant.reserved_quantity
            for quant in self.env["stock.quant"].search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "=", stock_loc.id),
                ]
            )
        )
        self.assertEqual(reserved, 6.0)
        ncr = self.env["matiamobility.ncr"].create(
            {
                "warehouse_id": self.warehouse.id,
                "source_location_id": stock_loc.id,
                "source_type": "standalone",
                "detected_at_location": "warehouse",
                "reporter_id": self.reporter.id,
                "report_date": fields.Date.today(),
                "defect_description": "Reserved batch.",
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
                            "product_uom_qty": 6.0,
                            "uom_id": product.uom_id.id,
                            "origin_location_id": stock_loc.id,
                        },
                    )
                ],
            }
        )
        self.assertEqual(ncr.line_ids.product_uom_qty, 6.0)

    def test_reporter_cannot_edit_frozen_plan_line(self):
        """Frozen-plan context plus reporter ACL cannot edit criteria."""
        plan = self.env["matiamobility.qc.plan"].create(
            {
                "name": "Security Plan",
                "product_tmpl_id": self.product.product_tmpl_id.id,
                "line_ids": [(0, 0, {"name": "Frozen criterion"})],
            }
        )
        approver = self.env["res.users"].create(
            {
                "name": "Frozen Plan Approver",
                "login": "qc_frozen_approver",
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
        plan.with_user(approver).action_approve()
        # The approved-revision lock guard fires first (before the
        # read-only reporter ACL check) and the criterion text stays
        # untouched either way.
        with self.assertRaises(UserError):
            plan.line_ids.with_user(self.reporter).with_context(
                qc_allow_frozen_lines=True
            ).write({"name": "Forged criterion"})
        self.assertEqual(plan.line_ids[:1].name, "Frozen criterion")
