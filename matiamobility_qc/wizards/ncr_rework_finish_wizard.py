# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Finish a repair job with its execution details and re-examination.

The Finish button opens this wizard instead of finishing directly: the
finisher records the labor time, the work performed, and the
re-examination findings and verdict here, so no job finishes
unverified. The verdict lives on the job
(``verify_verdict``); the NCR mirrors the round's jobs
(``_mirror_rework_verification``). Only Pass or Fail is asked here —
a Conditional Pass stays a manager decision through the concession
wizard on the NCR.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NcrReworkFinishWizard(models.TransientModel):
    """Finish one repair job, recording its execution and re-examination.

    :param job_id: open job being finished.
    """

    _name = "matiamobility.ncr.rework.finish.wizard"
    _description = "NCR Repair Finish with Verification"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        readonly=True,
        help="Open job being finished with its re-examination.",
    )
    labor_hours = fields.Float(
        string="Labor Duration (min)",
        required=True,
        help="Hands-on repair time, in minutes.",
    )
    work_note = fields.Text(
        string="Work Performed & Result",
        required=True,
        help="What was done, and the outcome (mandatory when finishing). "
        "Guide: What was done / Result: ... "
        "Fill in the template or delete it.",
    )
    verify_note = fields.Text(
        string="Verification Findings",
        required=True,
        help="Re-examination after repair: acceptance criteria, measured "
        "values, and result. "
        "Guide: Criterion / Measured / Result: ... "
        "Fill in the template or delete it.",
    )
    verify_verdict = fields.Selection(
        string="Verification Verdict",
        selection=[
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        required=True,
        help="Outcome of the re-examination: pass moves the NCR toward "
        "closing; fail sends it back for a new decision.",
    )

    @api.model
    def default_get(self, fields_list):
        """Prefill from the job's existing execution and verification.

        Reopening resumes where the finisher left off.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        job = self.env["matiamobility.ncr.rework"].browse(
            defaults.get("job_id") or self.env.context.get("default_job_id")
        )
        if job.exists():
            defaults["job_id"] = job.id
            defaults["labor_hours"] = job.labor_hours or False
            defaults["work_note"] = job.work_note or False
            defaults["verify_note"] = job.verify_note or False
            defaults["verify_verdict"] = job.verify_verdict or False
        return defaults

    def action_confirm_finish(self):
        """Validate and finish the job with its execution and re-examination.

        The labor, work result, findings, and verdict are written first
        (the job is still open, so the finisher or a manager may write
        them), then the existing finish runs — stock moves, lot rotation,
        and the NCR mirror — in the same transaction, so a failure rolls
        everything back atomically.

        :return: action opening the finished job.
        :raises UserError: on missing rights, wrong state, or missing
            execution/verification.
        """
        self.ensure_one()
        job = self.job_id
        if job.state not in ("open", "in_progress"):
            raise UserError(
                _(
                    "Only an open job can be finished (current: %(state)s).",
                    state=dict(
                        job._fields["state"]._description_selection(
                            self.env
                        )
                    ).get(job.state, job.state),
                )
            )
        if self.env.user._is_ncr_manager_or_admin():
            pass
        elif job.operator_id != self.env.user:
            raise UserError(
                _(
                    "Only the technician or a manager can finish %(job)s.",
                    job=job.name,
                )
            )
        if not self.labor_hours:
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Labor Duration (min)"),
                )
            )
        if not (self.work_note or "").strip():
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Work Performed & Result"),
                )
            )
        if not (self.verify_note or "").strip():
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Findings"),
                )
            )
        if not self.verify_verdict:
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Verdict"),
                )
            )
        job.write(
            {
                "labor_hours": self.labor_hours,
                "work_note": self.work_note,
                "verify_note": self.verify_note,
                "verify_verdict": self.verify_verdict,
            }
        )
        job.action_finish()
        return {
            "type": "ir.actions.act_window",
            "name": job.name,
            "res_model": "matiamobility.ncr.rework",
            "res_id": job.id,
            "view_mode": "form",
        }
