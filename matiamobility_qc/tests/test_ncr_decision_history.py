# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR decision history: one immutable line per recorded decision.

Every initial decision and every re-decision appends a snapshot line on
the NCR (form list + printed report); the live decision fields stay the
mirror of the latest decision and no gate changes. Lines are
append-only: hand writes, deletes, and creates are rejected. Decided
NCRs that predate the model donate their live decision as the first
line through the backfill.
"""

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from psycopg2 import IntegrityError


@tagged("standard", "at_install")
class TestNcrDecisionHistory(TransactionCase):
    """Decision history lines on decide, re-decide, and backfill."""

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
                {"name": "Decision History Warehouse", "code": "DCHIST"}
            )
        cls.product = cls.env["product.product"].create(
            {"name": "Decision History Part", "is_storable": True}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.product, cls.warehouse.lot_stock_id, 5.0
        )
        cls.category = cls.env[
            "matiamobility.ncr.requirement.category"
        ].create({"name": "Decision History Category", "code": "dec_hist"})
        cls.History = cls.env["matiamobility.ncr.decision.history"]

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

    def _submitted_ncr(self):
        ncr = self.env["matiamobility.ncr"].create(self._ncr_values())
        ncr.action_submit()
        self.assertEqual(ncr.state, "submitted")
        return ncr

    def _decided_stockfree_rework(self):
        """Decide repair on a stock-free NCR (execution-free closes)."""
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

    def test_initial_decision_writes_history(self):
        """Deciding scrap writes one history line with the snapshot."""
        ncr = self._submitted_ncr()
        self.assertFalse(ncr.decision_history_ids)
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        self.assertEqual(ncr.state, "decided")
        lines = ncr.decision_history_ids
        self.assertEqual(len(lines), 1)
        line = lines[0]
        self.assertEqual(line.sequence, 1)
        self.assertEqual(line.decision, "scrap")
        self.assertEqual(line.decision_note, "Beyond repair.")
        self.assertEqual(line.decider_id, self.env.user)
        self.assertEqual(line.decide_date, fields.Date.today())
        self.assertEqual(line.rework_round, 1)
        self.assertFalse(line.return_type)

    def test_redecide_appends_second_line(self):
        """A new decision after a repair round adds a second line."""
        ncr = self._decided_stockfree_rework()
        first = ncr.decision_history_ids
        self.assertEqual(len(first), 1)
        self.assertEqual(first.decision, "rework")
        self.assertEqual(first.rework_round, 1)
        self._finish_job(ncr, "pass")
        ncr.action_redecide(
            "scrap", {"decision_note": "Repair held, scrap anyway."}
        )
        lines = ncr.decision_history_ids.sorted("sequence")
        self.assertEqual(len(lines), 2)
        self.assertEqual([line.sequence for line in lines], [1, 2])
        self.assertEqual(
            [line.decision for line in lines], ["rework", "scrap"]
        )
        self.assertEqual(
            [line.decision_note for line in lines],
            ["Repair it.", "Repair held, scrap anyway."],
        )
        self.assertEqual([line.rework_round for line in lines], [1, 1])
        for line in lines:
            self.assertEqual(line.decider_id, self.env.user)
            self.assertEqual(line.decide_date, fields.Date.today())

    def test_history_is_readonly(self):
        """Hand writes, deletes, and creates on history are rejected."""
        ncr = self._submitted_ncr()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        line = ncr.decision_history_ids[:1]
        self.assertTrue(line, "Deciding must write a history line.")
        with self.assertRaisesRegex(UserError, "read-only"):
            line.write({"decision_note": "Forged."})
        self.assertEqual(line.decision_note, "Beyond repair.")
        with self.assertRaisesRegex(UserError, "read-only"):
            line.unlink()
        self.assertTrue(line.exists())
        with self.assertRaisesRegex(UserError, "automatically"):
            self.History.create(
                {
                    "ncr_id": ncr.id,
                    "decision": "scrap",
                    "decision_note": "Forged.",
                }
            )

    def test_duplicate_sequence_rejected(self):
        """A forged double (NCR, sequence) pair fails on the constraint.

        Even with the decision context and elevated rights, the unique
        pair stops a repeated sequence on the same NCR (race or forged
        double write).
        """
        ncr = self._submitted_ncr()
        ncr.write(
            {
                "decision": "scrap",
                "decision_note": "Beyond repair.",
                "risk_assessment": "Low risk left.",
            }
        )
        ncr.action_decide()
        self.assertEqual(len(ncr.decision_history_ids), 1)
        with self.assertRaises((ValidationError, IntegrityError)):
            with self.cr.savepoint():
                self.History.sudo().with_context(
                    ncr_decision_history=True
                ).create(
                    {
                        "ncr_id": ncr.id,
                        "sequence": 1,
                        "decision": "scrap",
                        "decision_note": "Forged double.",
                    }
                )
        self.assertEqual(len(ncr.decision_history_ids), 1)

    def test_backfill_copies_current_decision(self):
        """Decided NCRs without lines donate their live decision once."""
        ncr = (
            self.env["matiamobility.ncr"]
            .with_context(ncr_migration=True)
            .create(
                self._ncr_values(
                    track_stock=False,
                    state="decided",
                    decision="return_stock",
                    decision_note="Use as is.",
                    decider_id=self.env.user.id,
                    decide_date=fields.Date.today(),
                )
            )
        )
        self.assertEqual(ncr.state, "decided")
        self.assertFalse(ncr.decision_history_ids)
        created = self.env["matiamobility.ncr"]._backfill_decision_history()
        self.assertEqual(created, 1)
        lines = ncr.decision_history_ids
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines.sequence, 1)
        self.assertEqual(lines.decision, "return_stock")
        self.assertEqual(lines.decision_note, "Use as is.")
        self.assertEqual(lines.decider_id, self.env.user)
        self.assertEqual(lines.decide_date, fields.Date.today())
        self.assertEqual(
            self.env["matiamobility.ncr"]._backfill_decision_history(), 0
        )
        self.assertEqual(len(ncr.decision_history_ids), 1)
