# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Confirmation for consumption above the BOM quantity at job finish.

When a repair job consumes more of a component than the bill of
materials foresees for the repaired amount, finishing once asks the
technician to confirm that the extra consumption really happened
(extra scrap or a follow-up NCR situation during the repair) instead
of silently executing the moves. Confirming re-runs the finish with
the ``ncr_overuse_confirmed`` context flag, so every other guard
(manpower, verification, per-line completeness, stock) still applies
in the same transaction.
"""

from odoo import fields, models
from odoo.exceptions import UserError


class NcrReworkOveruseWizard(models.TransientModel):
    """Confirm finishing a job whose consumption exceeds the BOM."""

    _name = "matiamobility.ncr.rework.overuse.wizard"
    _description = "NCR Repair BOM Overuse Confirmation"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        readonly=True,
        help="Job whose finish is being confirmed.",
    )
    message = fields.Text(
        string="Message",
        readonly=True,
        help="Consumed parts above the BOM quantity for this job.",
    )
    snapshot = fields.Char(
        string="Quantities Snapshot",
        readonly=True,
        help="Changed quantities when the wizard opened; confirming "
        "after a later edit is refused as stale.",
    )

    def action_confirm(self):
        """Finish the job despite the BOM overuse, in one transaction.

        :return: close-window action.
        """
        self.ensure_one()
        if self.snapshot and self.snapshot != (
            self.job_id._consumption_signature()
        ):
            raise UserError(
                self.env._(
                    "Quantities changed after this confirmation opened; "
                    "finish again to review the current consumption."
                )
            )
        self.job_id.ncr_id.message_post(
            body=self.env._(
                "BOM overuse confirmed by %(user)s for %(job)s.",
                user=self.env.user.display_name,
                job=self.job_id.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        self.job_id.with_context(ncr_overuse_wizard_id=self.id).action_finish()
        return {"type": "ir.actions.act_window_close"}
