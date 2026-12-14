# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR requirement-category tags (global reference list)."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NcrRequirementCategory(models.Model):
    """One selectable requirement kind (visual, dimensional, ...).

    Global list (no company): managers maintain it from Quality /
    Settings. Codes are stable technical keys; never change them.
    """

    _name = "matiamobility.ncr.requirement.category"
    _description = "NCR Requirement Category"
    _order = "sequence, id"

    name = fields.Char(
        string="Requirement Category",
        required=True,
        translate=True,
        help="Category label shown on the NCR form and reports.",
    )
    code = fields.Char(
        string="Code",
        required=True,
        copy=False,
        help="Stable technical key used by the data migration; never change it.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Order of the tags.",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Inactive tags stay on old NCRs but cannot be picked on new ones.",
    )

    _code_unique = models.Constraint(
        "UNIQUE(code)",
        # pylint: disable-next=prefer-env-translation
        _("Requirement category code must be unique."),
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_if_used(self):
        """Block deletion of tags already used on an NCR.

        :raises UserError: when the tag is linked to any NCR.
        """
        used = self.env["matiamobility.ncr"].search_count(
            [("requirement_category_ids", "in", self.ids)]
        )
        if used:
            raise UserError(
                self.env._(
                    "Tags used on %(count)d NCR(s) cannot be deleted; "
                    "archive them instead.",
                    count=used,
                )
            )
