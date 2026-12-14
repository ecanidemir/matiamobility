# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drawing icon on detailed operation lines.

Same convention as the product form button: the
``<Internal Reference>.pdf`` document opens in a form popup
(``target=new``). The icon is hidden when the product has no such PDF.
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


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
