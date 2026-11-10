from odoo import fields, models


class ResCompany(models.Model):
    """Add intercompany settings used by the transfer synchronisation."""

    _inherit = "res.company"

    intercompany_sync_notify_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Intercompany Sync Notify User",
        help="User who receives an activity when an intercompany transfer "
        "cannot be filled automatically.",
    )
