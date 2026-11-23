# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Repair verification mini-form: Save inputs or Submit the verification.

The header Save Verification button opens this wizard on a decided repair
NCR instead of verifying inline. ``default_get`` loads the NCR's current
values, so reopening resumes where the verifier left off.

Two exits, no parallel logic:

* Save writes the wizard inputs to the NCR with plain writes (no state
  change, no transition gates — the same writes inline editing would do;
  phase locks and manager rights are still enforced by ``write()``),
  then closes.
* Submit validates completeness with the SAME messages as the close
  gate (it calls ``_check_state_requirements`` for ``closed`` before
  writing anything, so a blocked Submit persists nothing) and, when
  complete, records the verification with plain writes (the state stays
  decided; closing happens separately via Close).

The single concession rationale is the recorded decision note: a
conditional submit checks it through the same close gate (stored value
from decision time), so no second justification is typed here.

History (the current round's repair jobs with their work notes) is shown
READONLY, so the verifier reads the notes while writing the findings.
"""

from odoo import api, fields, models


class NcrVerifyWizard(models.TransientModel):
    """Collect the repair verification on a decided repair NCR.

    :param ncr_id: decided repair NCR receiving its verification.
    """

    _name = "matiamobility.ncr.verify.wizard"
    _description = "NCR Repair Verification"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Decided repair NCR receiving its verification.",
    )
    rework_verification = fields.Text(
        string="Re-Verification Findings",
        help="Acceptance criteria and result after repair (mandatory at closing). "
        "Guide: Criterion / Measured / Result: ... "
        "Fill in the template or delete it.",
    )
    rework_verified_by = fields.Many2one(
        string="Re-Verified By",
        comodel_name="res.users",
        help="Person who verified the repair (recorded at finish).",
    )
    rework_verify_date = fields.Date(
        string="Re-Verification Date",
        help="Date the repair was verified.",
    )
    rework_verdict = fields.Selection(
        string="Re-Verification Verdict",
        selection=[
            ("pass", "Pass"),
            ("conditional", "Conditional Pass"),
            ("fail", "Fail"),
        ],
        help="Outcome of the re-verification. Pass returns the quantity "
        "to stock; conditional pass closes with the recorded decision "
        "rationale as its concession record; fail requires a new repair "
        "round or a new NCR.",
    )
    current_job_ids = fields.Many2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        compute="_compute_current_job_ids",
        store=False,
        readonly=True,
        help="Repair jobs of the current round, with their work notes.",
    )

    @api.depends("ncr_id", "ncr_id.rework_job_ids", "ncr_id.rework_round")
    def _compute_current_job_ids(self):
        """Mirror the NCR's current-round repair jobs for the readonly history.

        :return: None (writes computed fields).
        """
        for rec in self:
            jobs = rec.ncr_id.rework_job_ids
            rec.current_job_ids = jobs.filtered(
                lambda job, round_no=rec.ncr_id.rework_round: job.round
                == round_no
            )

    @api.model
    def default_get(self, fields_list):
        """Prefill the wizard from the NCR's current verification inputs.

        Reopening resumes where the verifier left off: every saved input
        carries over, including a previously saved (but not yet
        submitted) verification.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["rework_verification"] = (
                parent.rework_verification or False
            )
            defaults["rework_verified_by"] = (
                parent.rework_verified_by.id or False
            )
            defaults["rework_verify_date"] = (
                parent.rework_verify_date or False
            )
            defaults["rework_verdict"] = parent.rework_verdict or False
        return defaults

    def _verify_vals(self):
        """Map wizard inputs to NCR verification values (plain-write compatible).

        :return: values for a plain NCR write.
        """
        self.ensure_one()
        return {
            "rework_verification": self.rework_verification or False,
            "rework_verified_by": self.rework_verified_by.id or False,
            "rework_verify_date": self.rework_verify_date or False,
            "rework_verdict": self.rework_verdict or False,
        }

    def action_save_verification(self):
        """Save the wizard inputs on the NCR without closing.

        A plain write: no state change, no transition gates — the same
        writes inline editing would do. Phase locks and manager rights
        are still enforced by the NCR ``write()``.

        :return: window-close action.
        """
        self.ensure_one()
        self.ncr_id.write(self._verify_vals())
        return {"type": "ir.actions.act_window_close"}

    def action_submit_verification(self):
        """Validate and record the verification without closing.

        Completeness is validated with the SAME messages as the close
        gate (``_check_state_requirements`` for ``closed`` runs before
        anything is written, so a blocked Submit persists nothing).
        When complete, the verification is recorded with plain writes
        (the state stays decided; closing happens separately via Close).

        :return: action opening the verified decided NCR.
        """
        self.ensure_one()
        ncr = self.ncr_id
        vals = self._verify_vals()
        ncr._check_state_requirements("closed", vals)
        ncr.write(self._verify_vals())
        return {
            "type": "ir.actions.act_window",
            "name": ncr.name,
            "res_model": "matiamobility.ncr",
            "res_id": ncr.id,
            "view_mode": "form",
        }
