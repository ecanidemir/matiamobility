# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Immutable per-decision snapshot lines of an NCR.

Every recorded decision (the initial :meth:`NCR.action_decide
<matiamobility_qc.models.ncr.Ncr.action_decide>` and every
:meth:`NCR.action_redecide
<matiamobility_qc.models.ncr.Ncr.action_redecide>`, including the split
pick which belongs to the parent NCR) appends one line here. The live
``decision`` / ``decision_note`` / ``decider_id`` / ``decide_date``
fields stay the mirror of the latest decision and no gate changes.

Lines are append-only: hand creation, writes, and deletes are rejected.
Creation runs only under the decision context (set by the NCR decision
paths) or the trusted migration backfill.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..ncr_stock import is_trusted_migration


class NcrDecisionHistory(models.Model):
    """One immutable snapshot per recorded NCR decision.

    :param ncr_id: NCR this recorded decision belongs to.
    :param sequence: chronological order of the recorded decisions.
    """

    _name = "matiamobility.ncr.decision.history"
    _description = "NCR Decision History"
    _order = "sequence, id"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        ondelete="cascade",
        help="NCR this recorded decision belongs to.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=1,
        readonly=True,
        help="Chronological order of the recorded decisions; the first "
        "decision is 1.",
    )
    decision = fields.Selection(
        string="Decision Result",
        selection=[
            ("return_stock", "Conditional Acceptance"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Repair"),
            ("split", "Split into Child NCRs"),
        ],
        readonly=True,
        help="Manager's decision. Set during evaluation.",
    )
    decision_note = fields.Text(
        string="Decision Justification",
        readonly=True,
        help="Justification of the decision (mandatory). "
        "Guide: Facts / Options considered / Why this decision: ... "
        "Fill in the template or delete it.",
    )
    decider_id = fields.Many2one(
        string="Decided By",
        comodel_name="res.users",
        readonly=True,
        help="Manager who recorded the decision. Set automatically.",
    )
    decide_date = fields.Date(
        string="Decision Date",
        readonly=True,
        help="Date the decision was recorded. Set automatically.",
    )
    rework_round = fields.Integer(
        string="Repair Round",
        default=1,
        readonly=True,
        help="Repair round the NCR was in when this decision was recorded.",
    )
    return_type = fields.Selection(
        string="Return Type",
        selection=[
            ("return", "Return"),
            ("exchange", "Return for Exchange"),
        ],
        readonly=True,
        help="Vendor return mode: a plain return, or a return whose "
        "replacement is expected separately. Recorded at decision; "
        "the receipt Return wizard executes it (Return / Return for "
        "Exchange).",
    )

    _sequence_unique = models.Constraint(
        "UNIQUE(ncr_id, sequence)",
        # pylint: disable-next=prefer-env-translation
        _("Decision history sequence must be unique per NCR."),
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create history lines only through the decision flow.

        Access rights deny creation to everyone (the NCR decision
        paths write with elevated rights instead), and the guard below
        rejects anything outside the decision context all the same, so
        a forged context with hand values cannot smuggle lines in. The
        trusted migration backfill is exempt as well. A repeated
        (NCR, sequence) pair is rejected by the unique constraint.

        :param vals_list: list of value dicts.
        :raises UserError: when created outside the decision flow.
        :return: created recordset.
        """
        if not (
            self.env.context.get("ncr_decision_history")
            or is_trusted_migration(self.env)
        ):
            raise UserError(
                self.env._(
                    "Decision history is written automatically when a "
                    "decision is recorded; it cannot be created by hand."
                )
            )
        return super().create(vals_list)

    def write(self, vals):
        """Block every hand write; history lines never change.

        Only the trusted migration backfill may adjust lines.

        :param vals: values being written (rejected).
        :raises UserError: always, except for the trusted migration.
        :return: True for the trusted migration.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        raise UserError(
            self.env._(
                "Decision history entries are read-only; they change "
                "only when a new decision is recorded."
            )
        )

    def unlink(self):
        """Block every hand delete; history lines are never removed.

        Only the trusted migration backfill may remove lines.

        :raises UserError: always, except for the trusted migration.
        :return: True for the trusted migration.
        """
        if is_trusted_migration(self.env):
            return super().unlink()
        raise UserError(
            self.env._(
                "Decision history entries are read-only; they change "
                "only when a new decision is recorded."
            )
        )
