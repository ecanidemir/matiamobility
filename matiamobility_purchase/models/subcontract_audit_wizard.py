# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Subcontract and stock exception audit: one click from Purchase Reporting.

Read-only snapshot mirroring the NCR location audit pattern. Surfaces five
exception classes so stale records and silent escapes are caught without
automatic cancellations:

1. ``draft_mo_old``: Draft MOs older than 7 days (housekeeping/queue item;
   note that Odoo excludes draft moves from replenishment forecast).
2. ``sbc_received_unproduced``: Open subcontract MOs whose linked PO line
   already has received quantities while the MO is unproduced.
3. ``open_res_done_in``: Open resupply (RES) moves whose production group
   already has a done incoming receipt.
4. ``negative_quant``: Stock quants with negative on-hand quantities.
5. ``po_sub_missing``: Confirmed POs with missing subcontract components
   (reuses ``_get_x_subcontract_missing``).
"""

import logging
from datetime import timedelta

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

DRAFT_MO_AGE_DAYS = 7


class SubcontractAuditLine(models.TransientModel):
    """One detected subcontract or stock exception row."""

    _name = "matiamobility.subcontract.audit.line"
    _description = "Subcontract Audit Exception Line"
    _order = "finding_type, company_id, reference"

    wizard_id = fields.Many2one(
        string="Subcontract Audit",
        comodel_name="matiamobility.subcontract.audit.wizard",
        required=True,
        ondelete="cascade",
    )
    finding_type = fields.Selection(
        string="Exception Type",
        selection=[
            ("draft_mo_old", "Stale Draft MO"),
            ("sbc_received_unproduced", "Received PO / Open SBC MO"),
            ("open_res_done_in", "Open RES / Done Receipt"),
            ("negative_quant", "Negative Stock Quant"),
            ("po_sub_missing", "PO Missing Subcontract Components"),
        ],
        readonly=True,
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        readonly=True,
    )
    reference = fields.Char(string="Document", readonly=True)
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        readonly=True,
    )
    location_id = fields.Many2one(
        string="Location",
        comodel_name="stock.location",
        readonly=True,
    )
    quantity = fields.Float(
        string="Quantity",
        readonly=True,
        digits="Product Unit",
    )
    detail = fields.Char(string="Details", readonly=True)


class SubcontractAuditWizard(models.TransientModel):
    """Build the subcontract and stock exception snapshot on open."""

    _name = "matiamobility.subcontract.audit.wizard"
    _description = "Subcontract & Stock Exceptions"

    line_ids = fields.One2many(
        string="Exceptions",
        comodel_name="matiamobility.subcontract.audit.line",
        inverse_name="wizard_id",
    )
    exception_count = fields.Integer(
        string="Total Exceptions",
        compute="_compute_exception_count",
    )

    @api.depends("line_ids")
    def _compute_exception_count(self):
        for wizard in self:
            wizard.exception_count = len(wizard.line_ids)

    @api.model
    def default_get(self, fields_list):
        """Build the snapshot (read-only, scoped to caller's companies)."""
        defaults = super().default_get(fields_list)
        caller_companies = self.env.user.company_ids.ids or [self.env.company.id]
        sudo_model = self.env["matiamobility.subcontract.audit.wizard"].sudo()
        rows = sudo_model._compute_rows(caller_companies)
        if rows:
            defaults["line_ids"] = [(0, 0, row) for row in rows]
        return defaults

    @api.model
    def _compute_rows(self, company_ids=None):
        """Collect all exception rows across the requested companies.

        @param company_ids: list of ``res.company`` ids (defaults to caller).
        @return: list of value dicts for ``matiamobility.subcontract.audit.line``.
        """
        if company_ids is None:
            company_ids = self.env.user.company_ids.ids or [self.env.company.id]
        rows = []
        cutoff = fields.Datetime.now() - timedelta(days=DRAFT_MO_AGE_DAYS)
        Production = self.env["mrp.production"]

        # 1. Draft MOs older than 7 days (housekeeping/stale queue; draft
        #    moves are ignored by Odoo's replenishment forecast).
        old_drafts = Production.search(
            [
                ("state", "=", "draft"),
                ("create_date", "<", cutoff),
                ("company_id", "in", company_ids),
            ],
            order="create_date asc",
        )
        for mo in old_drafts:
            age_days = (fields.Datetime.now() - mo.create_date).days
            rows.append(
                {
                    "finding_type": "draft_mo_old",
                    "company_id": mo.company_id.id,
                    "reference": mo.name,
                    "product_id": mo.product_id.id,
                    "location_id": mo.location_src_id.id or False,
                    "quantity": mo.product_qty,
                    "detail": self.env._(
                        "Draft for %(days)d days (not counted in forecast).",
                        days=age_days,
                    ),
                }
            )

        # 2. Open subcontract MOs whose linked PO line already received goods.
        if "subcontractor_id" in Production._fields:
            open_sbc = Production.search(
                [
                    ("subcontractor_id", "!=", False),
                    ("state", "in", ("confirmed", "progress")),
                    ("company_id", "in", company_ids),
                ]
            )
            for mo in open_sbc:
                po_lines = mo.move_finished_ids.move_dest_ids.mapped(
                    "purchase_line_id"
                )
                if not po_lines:
                    continue
                received_qty = 0.0
                for pl in po_lines:
                    received_qty += pl.product_uom_id._compute_quantity(
                        pl.qty_received,
                        mo.product_uom_id,
                        rounding_method="HALF-UP",
                    )
                if mo.product_uom_id.compare(received_qty, 0.0) <= 0:
                    continue
                # Sum produced qty across ALL sibling subcontract MOs on
                # the same PO lines so a normal partial-receipt backorder
                # chain (MO-1 done, MO-2 still open) is not flagged.
                sibling_mos = (
                    po_lines.mapped("move_ids")
                    .filtered(lambda m: m.is_subcontract)
                    .move_orig_ids.production_id
                )
                total_produced = sum(
                    sib.product_uom_id._compute_quantity(
                        sib.qty_produced,
                        mo.product_uom_id,
                        rounding_method="HALF-UP",
                    )
                    for sib in sibling_mos
                )
                if mo.product_uom_id.compare(total_produced, received_qty) < 0:
                    po_names = ", ".join(
                        sorted(set(po_lines.mapped("order_id.name")))
                    )
                    rows.append(
                        {
                            "finding_type": "sbc_received_unproduced",
                            "company_id": mo.company_id.id,
                            "reference": mo.name,
                            "product_id": mo.product_id.id,
                            "location_id": mo.location_src_id.id or False,
                            "quantity": received_qty - total_produced,
                            "detail": self.env._(
                                "PO %(po)s received %(rec)g, MO chain produced %(prod)g/%(rec)g.",
                                po=po_names,
                                rec=received_qty,
                                prod=total_produced,
                            ),
                        }
                    )

        # 3. Open RES moves whose production group already has a done IN.
        Move = self.env["stock.move"]
        open_res = Move.search(
            [
                ("state", "not in", ("done", "cancel")),
                ("production_group_id", "!=", False),
                ("picking_id.picking_type_id.code", "=", "internal"),
                ("location_id.usage", "=", "internal"),
                ("location_dest_id.usage", "=", "internal"),
                ("company_id", "in", company_ids),
            ]
        )
        if open_res:
            group_ids = list(set(open_res.mapped("production_group_id").ids))
            done_in_moves = Move.search(
                [
                    ("state", "=", "done"),
                    ("production_group_id", "in", group_ids),
                    ("picking_id.picking_type_id.code", "=", "incoming"),
                    ("company_id", "in", company_ids),
                ]
            )
            done_groups = set(done_in_moves.mapped("production_group_id").ids)
            for move in open_res:
                if move.production_group_id.id not in done_groups:
                    continue
                rows.append(
                    {
                        "finding_type": "open_res_done_in",
                        "company_id": move.company_id.id,
                        "reference": move.picking_id.name or move.reference or "",
                        "product_id": move.product_id.id,
                        "location_id": move.location_id.id,
                        "quantity": move.product_uom_qty,
                        "detail": self.env._(
                            "Open RES move (state: %(state)s) in group with done receipt.",
                            state=move.state,
                        ),
                    }
                )

        # 4. Negative stock quants in INTERNAL locations only (virtual
        #    locations such as Vendors / Inventory Adjustment are
        #    expected to hold negative balances in double-entry stock).
        neg_quants = self.env["stock.quant"].search(
            [
                ("quantity", "<", 0.0),
                ("location_id.usage", "=", "internal"),
                ("company_id", "in", company_ids),
            ],
            order="quantity asc",
        )
        for quant in neg_quants:
            rows.append(
                {
                    "finding_type": "negative_quant",
                    "company_id": quant.company_id.id,
                    "reference": quant.lot_id.name or "",
                    "product_id": quant.product_id.id,
                    "location_id": quant.location_id.id,
                    "quantity": quant.quantity,
                    "detail": self.env._("Negative on-hand balance."),
                }
            )

        # 5. Confirmed POs with missing subcontract components.
        orders = self.env["purchase.order"].search(
            [
                ("state", "=", "purchase"),
                ("company_id", "in", company_ids),
            ]
        )
        for order in orders:
            missing, _meta = order._get_x_subcontract_missing()
            if not missing:
                continue
            summary = ", ".join(
                "%s: %g" % (p.default_code or p.display_name, qty)
                for p, qty in sorted(
                    missing.items(), key=lambda kv: kv[0].display_name
                )[:5]
            )
            if len(missing) > 5:
                summary += " (+%d)" % (len(missing) - 5)
            rows.append(
                {
                    "finding_type": "po_sub_missing",
                    "company_id": order.company_id.id,
                    "reference": order.name,
                    "product_id": False,
                    "location_id": False,
                    "quantity": float(len(missing)),
                    "detail": summary,
                }
            )

        return rows

    @api.model
    def _cron_subcontract_audit(self):
        """Daily cron: compute exceptions across companies and log summary."""
        company_ids = self.env["res.company"].sudo().search([]).ids
        rows = self.sudo()._compute_rows(company_ids)
        counts = {}
        for row in rows:
            ftype = row["finding_type"]
            counts[ftype] = counts.get(ftype, 0) + 1
        if rows:
            _logger.warning(
                "Subcontract & stock audit found %d exception(s): %s",
                len(rows),
                counts,
            )
        else:
            _logger.info("Subcontract & stock audit found 0 exceptions.")
