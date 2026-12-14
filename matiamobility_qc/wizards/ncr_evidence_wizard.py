# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One-click evidence upload: a photo/file lands on the NCR instantly.

The TransientModel carries a single binary; confirming creates the
``ir.attachment`` on the NCR, so it shows in the inline Evidence
gallery (and in chatter) without download round-trips. Repeat for
multiple files. Closed and cancelled records stay immutable.
"""

from odoo import _, fields, models
from odoo.exceptions import UserError


class NcrEvidenceWizard(models.TransientModel):
    """Upload one photo or file onto an open NCR."""

    _name = "matiamobility.ncr.evidence.wizard"
    _description = "NCR Evidence Upload"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Open NCR receiving this file.",
    )
    datas = fields.Binary(
        string="Photo / File",
        required=True,
        help="Choose a photo or file from your device. It appears on "
        "the NCR instantly, no download needed to view it.",
    )
    datas_fname = fields.Char(string="Filename")

    def action_confirm(self):
        """Create the attachment on the NCR and close.

        :return: close-window action.
        :raises UserError: when the NCR is closed or cancelled.
        """
        self.ensure_one()
        if self.ncr_id.state in ("closed", "cancelled"):
            raise UserError(
                self.env._(
                    "Evidence cannot be added to a %(state)s NCR.",
                    state=dict(
                        self.ncr_id._fields["state"]._description_selection(
                            self.env
                        )
                    ).get(self.ncr_id.state, self.ncr_id.state),
                )
            )
        name = self.datas_fname or self.env._("Photo")
        self.env["ir.attachment"].create(
            {
                "name": name,
                "datas": self.datas,
                "res_model": "matiamobility.ncr",
                "res_id": self.ncr_id.id,
            }
        )
        self.ncr_id.message_post(
            body=self.env._("Evidence added: %s", name),
            subtype_xmlid="mail.mt_note",
        )
        return {"type": "ir.actions.act_window_close"}
