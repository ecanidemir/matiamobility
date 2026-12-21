# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR location audit: one click from the Quality menu.

Compares what physically sits in each NCR location against what open
NCR lines expect there. Short rows (expected but missing) and
unexpected rows (present but unexplained) are listed; matching rows
are hidden. Read-only snapshot — fix the stock in Inventory.
"""

from odoo import api, fields, models
from odoo.tools import float_compare

from ..ncr_location import resolve_ncr_location


class NcrLocationAuditLine(models.TransientModel):
    """One mismatched NCR-location stock row."""

    _name = "matiamobility.ncr.audit.line"
    _description = "NCR Location Audit Line"
    _order = "location_id, product_id"

    wizard_id = fields.Many2one(
        string="NCR Location Audit",
        comodel_name="matiamobility.ncr.audit.wizard",
        required=True,
        ondelete="cascade",
    )
    location_id = fields.Many2one(
        string="NCR Location",
        comodel_name="stock.location",
        readonly=True,
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        readonly=True,
    )
    expected_qty = fields.Float(
        string="Expected in NCR Location",
        readonly=True,
        digits="Product Unit",
        help="Quantity that open NCR lines should hold in this "
        "NCR location.",
    )
    onhand_qty = fields.Float(
        string="Actual in NCR Location",
        readonly=True,
        digits="Product Unit",
        help="Physical quantity actually found in this NCR location.",
    )
    diff_qty = fields.Float(
        string="Difference (Actual - Expected)",
        readonly=True,
        digits="Product Unit",
        help="Negative: stock is missing. Positive: extra stock "
        "with no open NCR.",
    )
    status = fields.Selection(
        string="Finding",
        selection=[
            ("short", "Missing Stock"),
            ("unexpected", "Extra Stock"),
        ],
        readonly=True,
        help="Missing Stock: less stock is here than the open NCRs "
        "expect. Extra Stock: more stock is here than the open "
        "NCRs expect.",
    )
    ncr_names = fields.Char(
        string="Open NCRs Expecting It",
        readonly=True,
        help="Open NCRs expecting this stock.",
    )


class NcrLocationAuditWizard(models.TransientModel):
    """Compute the NCR-location mismatch snapshot on open."""

    _name = "matiamobility.ncr.audit.wizard"
    _description = "NCR Location Audit"

    line_ids = fields.One2many(
        string="Findings",
        comodel_name="matiamobility.ncr.audit.line",
        inverse_name="wizard_id",
        help="Only mismatches are listed; matching rows are hidden.",
    )

    @api.model
    def default_get(self, fields_list):
        """Build the snapshot (read-only, sudo for stock visibility).

        :param fields_list: fields to compute defaults for.
        :return: defaults dict with one line per mismatch.
        """
        defaults = super().default_get(fields_list)
        # Capture the CALLER's companies before sudo: inside the sudo
        # env, env.user is the superuser and the scope would widen to
        # every company the superuser may see.
        caller_companies = self.env.user.company_ids.ids or [False]
        sudo = self.env["matiamobility.ncr.audit.wizard"].sudo()
        rows = sudo._compute_rows(caller_companies)
        if rows:
            defaults["line_ids"] = [(0, 0, row) for row in rows]
        return defaults

    def _compute_rows(self, company_ids=None):
        """Compare NCR-location quants with segregated NCR lines.

        :param company_ids: companies to include (caller scope).
        :return: list of value dicts, one per mismatch.
        """
        expected = {}
        names = {}
        if company_ids is None:
            company_ids = self.env.user.company_ids.ids or [False]
        open_ncrs = self.env["matiamobility.ncr"].search(
            [
                ("state", "not in", ("closed", "cancelled")),
                "|",
                ("state", "!=", "draft"),
                "&",
                ("state", "=", "draft"),
                ("segregated", "=", True),
                ("track_stock", "=", True),
                ("company_id", "in", company_ids),
            ]
        )
        for ncr in open_ncrs:
            if ncr._split_child_ids():
                # Split parents hold no stock themselves; their
                # submitted children carry the expected quantities.
                continue
            if ncr.execution_status in (
                "transferred",
                "returned",
                "scrapped",
            ):
                # Execution already moved the stock out of the NCR
                # location (validated documents, awaiting close).
                continue
            if (
                ncr.decision == "vendor_return"
                and not ncr.segregated
                and ncr._is_receipt_return_flow()
            ):
                # Receipt flow already moved the quantity back to
                # source: nothing is expected at the NCR location.
                continue
            if not ncr.track_stock:
                # Stock-free batches never sit at the NCR location.
                continue
            for line in ncr.line_ids:
                decision_lot = ncr._decision_lot_for_line(line)
                key = (
                    ncr.ncr_location_id.id,
                    line.product_id.id,
                    decision_lot.id if decision_lot else False,
                )
                qty = line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                )
                expected[key] = expected.get(key, 0.0) + qty
                names.setdefault(key, set()).add(ncr.name)
        onhand = {}
        for warehouse in self.env["stock.warehouse"].search(
            [("company_id", "in", company_ids)]
        ):
            location = resolve_ncr_location(self.env, warehouse, create=False)
            if not location:
                continue
            for quant in self.env["stock.quant"].search(
                [("location_id", "child_of", location.id)]
            ):
                key = (
                    location.id,
                    quant.product_id.id,
                    quant.lot_id.id or False,
                )
                qty = quant.product_uom_id._compute_quantity(
                    quant.quantity, quant.product_id.uom_id
                )
                onhand[key] = onhand.get(key, 0.0) + qty
        rows = []
        products = self.env["product.product"]
        for key in set(expected) | set(onhand):
            location_id, product_id, lot_id = key
            product = products.browse(product_id)
            rounding = product.uom_id.rounding or 0.01
            exp = expected.get(key, 0.0)
            onh = onhand.get(key, 0.0)
            if float_compare(onh, exp, precision_rounding=rounding) == 0:
                continue
            rows.append(
                {
                    "location_id": location_id,
                    "product_id": product_id,
                    "lot_id": lot_id,
                    "expected_qty": exp,
                    "onhand_qty": onh,
                    "diff_qty": onh - exp,
                    "status": "short" if exp > onh else "unexpected",
                    "ncr_names": ", ".join(sorted(names.get(key, set()))),
                }
            )
        return rows
