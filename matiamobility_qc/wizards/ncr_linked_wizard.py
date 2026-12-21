# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Linked-records wizard: every document hanging off one NCR.

One entry point for the work the NCR created: repair jobs (open
first), decision transfer(s), and scrap orders. Each row opens its
record in the current view.
"""

from odoo import api, fields, models


class NcrLinkedWizardLine(models.TransientModel):
    """One linked record with its kind and status for display."""

    _name = "matiamobility.ncr.linked.wizard.line"
    _description = "NCR Linked Record"

    wizard_id = fields.Many2one(
        string="Linked Records",
        comodel_name="matiamobility.ncr.linked.wizard",
        required=True,
        ondelete="cascade",
    )
    kind = fields.Selection(
        string="Type",
        selection=[
            ("job", "Repair Job"),
            ("picking", "Decision Transfer"),
            ("scrap", "Scrap Order"),
        ],
        required=True,
    )
    record_name = fields.Char(string="Record", required=True)
    status = fields.Char(string="Status")
    res_model = fields.Char(string="Model", required=True)
    res_id = fields.Integer(string="ID", required=True)

    def action_open_record(self):
        """Open this row's record in the current view.

        :return: window action for the linked record.
        """
        self.ensure_one()
        return {
            "name": self.record_name,
            "type": "ir.actions.act_window",
            "res_model": self.res_model,
            "res_id": self.res_id,
            "view_mode": "form",
            "target": "current",
        }


class NcrLinkedWizard(models.TransientModel):
    """List the repair jobs, transfers and scrap orders of one NCR."""

    _name = "matiamobility.ncr.linked.wizard"
    _description = "NCR Linked Records"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="NCR whose linked records are listed.",
    )
    line_ids = fields.One2many(
        string="Linked Records",
        comodel_name="matiamobility.ncr.linked.wizard.line",
        inverse_name="wizard_id",
        readonly=True,
    )

    def _state_label(self, record):
        """Selection label of a record's state (raw key as fallback).

        :param record: record whose state is labelled.
        :return: translated label or the raw state key.
        """
        selection = dict(
            record._fields["state"]._description_selection(self.env)
        )
        return selection.get(record.state, record.state or "")

    @api.model
    def _linked_rows(self, ncr):
        """Build the linked-record rows for one NCR.

        :param ncr: NCR record.
        :return: list of line value dicts (open jobs first).
        """
        rows = []
        state_rank = {"open": 0, "in_progress": 1, "done": 2, "cancelled": 3}
        jobs = sorted(
            ncr.rework_job_ids,
            key=lambda job: (state_rank.get(job.state, 9), job.id),
        )
        for job in jobs:
            rows.append(
                {
                    "kind": "job",
                    "record_name": job.name,
                    "status": self._state_label(job),
                    "res_model": "matiamobility.ncr.rework",
                    "res_id": job.id,
                }
            )
        pickings = ncr.env["stock.picking"]
        if ncr.return_picking_id:
            pickings = ncr.return_picking_id
        else:
            receipt = ncr._effective_return_receipt()
            if receipt and ncr.state in ("decided", "closed"):
                pickings = ncr.env["stock.picking"].search(
                    [("return_id", "=", receipt.id)], order="id"
                )
        for picking in pickings:
            rows.append(
                {
                    "kind": "picking",
                    "record_name": picking.name,
                    "status": self._state_label(picking),
                    "res_model": "stock.picking",
                    "res_id": picking.id,
                }
            )
        # Supplementary top-up transfers (origin-matched from the
        # NCR location) and the segregation transfers complete the
        # picture the close coverage actually used.
        extra_pickings = ncr.env["stock.picking"].search(
            [
                ("origin", "=", ncr.name),
                ("state", "!=", "cancel"),
                ("location_id", "=", ncr.ncr_location_id.id),
                ("id", "not in", pickings.ids),
            ],
            order="id",
        )
        segregation_pickings = ncr.line_ids.mapped(
            "segregate_move_id.picking_id"
        ).filtered(
            lambda p: p and p.id not in pickings.ids + extra_pickings.ids
        )
        for picking in extra_pickings + segregation_pickings:
            rows.append(
                {
                    "kind": "picking",
                    "record_name": picking.name,
                    "status": self._state_label(picking),
                    "res_model": "stock.picking",
                    "res_id": picking.id,
                }
            )
        primary_scraps = ncr.line_ids.mapped("scrap_id")
        extra_scraps = ncr.env["stock.scrap"].search(
            [
                ("origin", "=", ncr.name),
                ("state", "!=", "cancel"),
                ("id", "not in", primary_scraps.ids),
            ],
            order="id",
        )
        for scrap in sorted(
            primary_scraps + extra_scraps, key=lambda scrap: scrap.id
        ):
            # Draft scraps carry the placeholder name ("New"); show
            # the product instead so rows stay distinguishable.
            label = (
                scrap.product_id.display_name
                if scrap.name in (False, "New", "Yeni")
                else scrap.name
            )
            rows.append(
                {
                    "kind": "scrap",
                    "record_name": label,
                    "status": self._state_label(scrap),
                    "res_model": "stock.scrap",
                    "res_id": scrap.id,
                }
            )
        return rows

    @api.model
    def default_get(self, fields_list):
        """Prefill rows through :meth:`_linked_rows`.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict with the built line commands.
        """
        defaults = super().default_get(fields_list)
        ncr = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if not ncr.exists():
            return defaults
        defaults["ncr_id"] = ncr.id
        defaults["line_ids"] = [
            (0, 0, row) for row in self._linked_rows(ncr)
        ]
        return defaults
