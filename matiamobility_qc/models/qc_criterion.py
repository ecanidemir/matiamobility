# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Reusable criterion library: standard criteria with default values.

Plan lines pick a library entry; the stored values are copied into the
line (onchange) and stay editable per plan revision. Editing a library
entry never changes existing plans or past checks.
"""

from odoo import fields, models

from .qc_plan import EQUIPMENT_SELECTION, SAMPLE_SIZE_SELECTION


class QcCriterion(models.Model):
    """One standard inspection criterion offered when building plans."""

    _name = "matiamobility.qc.criterion"
    _description = "QC Criterion Library"
    _order = "name"

    name = fields.Char(
        string="Criterion",
        required=True,
        help="Criterion wording copied into plan lines that pick this entry.",
    )
    target_value = fields.Char(
        string="Target Value",
        help="Default target copied into the plan line; leave empty when "
        "the target is product-specific (e.g. supplier part number).",
    )
    tolerance = fields.Char(
        string="Tolerance",
        help="Default allowed deviation around the target.",
    )
    equipment = fields.Selection(
        string="Measuring Equipment",
        selection=EQUIPMENT_SELECTION,
        help="Default tool used for this criterion.",
    )
    equipment_other = fields.Char(
        string="Other Equipment",
        help="Free-text tool name when the equipment list has no match.",
    )
    sample_size = fields.Selection(
        string="Sample Size",
        selection=SAMPLE_SIZE_SELECTION,
        help="Default number of pieces to inspect for this criterion.",
    )
    sample_size_other = fields.Char(
        string="Other Sample Size",
        help="Free-text sample description when the sample list has no match.",
    )
    note = fields.Char(
        string="Guidance",
        help="Default guidance on how to check this criterion.",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Inactive entries disappear from the picking list but stay "
        "on existing plan lines that already use them.",
    )
