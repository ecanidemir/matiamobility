# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drawing icon on detailed operation lines.

Same convention as the product form button: the
``<Internal Reference>.pdf`` document opens in a form popup
(``target=new``). The icon is hidden when the product has no such PDF.
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class StockMoveLine(models.Model):
    """Flag + popup opener for the product PDF on move lines."""

    _inherit = "stock.move.line"

    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this line's product. The drawing icon opens that file.",
    )

    @api.depends("product_id")
    def _compute_has_product_pdf(self):
        """Flag lines whose product holds the convention-named PDF.

        Batched: one ``product.document`` search covers every template
        in the batch, then the existing template pick rule decides per
        line. Non-stored, so no manifest bump for the column itself.

        @return: None (values are set on the records).
        """
        templates = self.mapped("product_id.product_tmpl_id")
        docs_by_template = defaultdict(
            lambda: self.env["product.document"].browse()
        )
        if templates:
            all_docs = self.env["product.document"].search(
                [
                    ("res_model", "=", "product.template"),
                    ("res_id", "in", templates.ids),
                    ("type", "=", "binary"),
                    ("mimetype", "=", "application/pdf"),
                ]
            )
            for doc in all_docs:
                docs_by_template[doc.res_id] += doc
        for line in self:
            template = line.product_id.product_tmpl_id
            if not template:
                line.has_product_pdf = False
                continue
            line.has_product_pdf = (
                template._pick_product_pdf(docs_by_template[template.id])
                is not None
            )

    def action_open_product_pdf(self):
        """Open this line's product PDF directly in a popup.

        Same pick rule as the product form button; the button is visible
        only when such a PDF exists, the error below serves direct RPC
        callers. The popup renders the PDF itself edge-to-edge
        (frameless preview), not the ``product.document`` edit form.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        if not template:
            raise UserError(
                self.env._("No drawing is attached to %(product)s.")
                % {"product": self.product_id.display_name}
            )
        documents = self.env["product.document"].search(
            template._product_pdf_domain()
        )
        picked = template._pick_product_pdf(documents)
        if picked is None:
            raise UserError(
                self.env._("No drawing is attached to %(product)s.")
                % {"product": self.product_id.display_name}
            )
        preview = self.env["matiamobility.product.pdf.preview"].create(
            {
                "name": picked.name,
                "attachment_id": picked.ir_attachment_id.id,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": picked.name,
            "res_model": "matiamobility.product.pdf.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_inventory.view_product_pdf_preview_form"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }

    def _matia_subcontracting_source_ids(self):
        """Locations feeding subcontracting receipts for this batch.

        Mirrors the subcontracting exemption of the ``stock.move``
        checks: the subcontracting location carries internal usage,
        so receipt lines there look like internal reservations. Core
        subcontracting sync writes quantity before the lot during
        validation (e.g. ``sbc_move_line.quantity`` first, ``lot_id``
        second), which this guard must never block — it targets
        user-entered quantities on internal reservations only.

        @return: set of ``stock.location`` ids.
        """
        source_ids = set()
        Company = self.env["res.company"]
        Partner = self.env["res.partner"]
        if "subcontracting_location_id" in Company._fields:
            source_ids.update(
                self.mapped("company_id.subcontracting_location_id").ids
            )
        if "property_stock_subcontractor" in Partner._fields:
            source_ids.update(
                self.mapped(
                    "picking_id.partner_id.property_stock_subcontractor"
                ).ids
            )
        return source_ids

    @api.constrains(
        "quantity", "lot_id", "lot_name", "state", "product_id", "location_id"
    )
    def _check_lot_required_for_positive_qty(self):
        """Block reserving or entering positive qty without a lot on tracked products.

        Prevents Odoo from creating lot-less (``lot_id=False``) quant
        reservations when a user enters a quantity on an open move line
        (e.g. MO component detailed operations or internal transfers)
        without selecting a lot/serial number. Subcontracting receipt
        sources are exempt (see ``_matia_subcontracting_source_ids``).
        MO partial-run planning is exempt too: the
        ``matia_allow_lotless_planning`` context flag is set only by the
        manufacturing planning writes (``_set_qty_producing`` and the
        Quantity Producing form save), whose lot-less picked lines are
        plan placeholders, not reservations. Lots stay mandatory at
        Produce time (the wizard gates are unchanged), and unflagged
        manual lot-less entry stays blocked.

        @return: None (raises ``ValidationError`` on violation).
        """
        if self.env.context.get("matia_allow_lotless_planning"):
            return
        sub_source_ids = self._matia_subcontracting_source_ids()
        for line in self:
            if line.location_id.id in sub_source_ids:
                continue
            if (
                line.state not in ("done", "cancel")
                and line.product_id.tracking != "none"
                and line.location_id.usage == "internal"
                and line.quantity > 0
                and not line.lot_id
                and not line.lot_name
            ):
                raise ValidationError(
                    self.env._(
                        "Lot/Serial number is required for %(product)s when "
                        "quantity is greater than zero.",
                        product=line.product_id.display_name,
                    )
                )
            if (
                line.state not in ("done", "cancel")
                and line.product_id.is_storable
                and line.location_id.usage == "internal"
                and line.quantity > 0
                and line.lot_id
            ):
                quants = self.env["stock.quant"]._gather(
                    line.product_id,
                    line.location_id,
                    lot_id=line.lot_id,
                )
                on_hand = sum(quants.mapped("quantity"))
                reserved = sum(quants.mapped("reserved_quantity"))
                if on_hand < line.quantity or (on_hand - reserved) < 0:
                    raise ValidationError(
                        self.env._(
                            "Not enough stock for %(product)s (lot %(lot)s) "
                            "at %(location)s.",
                            product=line.product_id.display_name,
                            lot=line.lot_id.name,
                            location=line.location_id.display_name,
                        )
                    )
