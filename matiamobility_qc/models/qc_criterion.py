# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Reusable criterion library: standard criteria with default targets.

Plan lines pick a library entry; name and default target are copied into
the line (onchange) and stay editable per plan revision. Editing a
library entry never changes existing plans or past checks.
"""

from odoo import fields, models


class QcCriterion(models.Model):
    """One standard inspection criterion offered when building plans."""

    _name = "matiamobility.qc.criterion"
    _description = "QC Criterion Library"
    _order = "name"

    name = fields.Char(
        string="Criterion",
        required=True,
        translate=True,
        help="Criterion wording copied into plan lines that pick this entry.",
    )
    target_value = fields.Char(
        string="Target Value",
        translate=True,
        help="Default target copied into the plan line; leave empty when "
        "the target is product-specific (e.g. supplier part number).",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Inactive entries disappear from the picking list but stay "
        "on existing plan lines that already use them.",
    )
