# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One-click PDF preview popup for product drawings.

The Drawing icon on transfer lines opens this transient record in a
modal (``target=new``); its readonly form embeds the
``<Internal Reference>.pdf`` in an iframe, so the PDF itself is what
the user sees — not the ``product.document`` edit form. Same pattern
as the NCR evidence kanban, which embeds
``/web/content/ir.attachment/.../datas`` in an iframe.
"""

from odoo import api, fields, models


class ProductPdfPreview(models.TransientModel):
    """Modal shell rendering one product PDF inline."""

    _name = "matiamobility.product.pdf.preview"
    _description = "Product PDF Preview"

    name = fields.Char(
        string="PDF File",
        readonly=True,
        help="Filename shown as the popup title.",
    )
    attachment_id = fields.Many2one(
        string="Attachment",
        comodel_name="ir.attachment",
        readonly=True,
        help="PDF file rendered inside the popup.",
    )
    viewer_html = fields.Html(
        string="PDF Preview",
        compute="_compute_viewer_html",
        sanitize=False,
        store=False,
        readonly=True,
        help="PDF rendered inline in the popup.",
    )

    @api.depends("attachment_id")
    def _compute_viewer_html(self):
        """Embed the attachment in an iframe for inline display.

        ``sanitize=False`` is required: the default sanitizer strips
        iframes. The URL serves the file inline (same pattern as the
        evidence kanban), so the browser PDF viewer renders it.

        @return: None (values are set on the records).
        """
        for preview in self:
            if preview.attachment_id:
                url = (
                    "/web/content/ir.attachment/%s/datas?download=false"
                    % preview.attachment_id.id
                )
                preview.viewer_html = (
                    '<iframe src="%s" '
                    'style="width:100%%;height:640px;border:0">'
                    "</iframe>" % url
                )
            else:
                preview.viewer_html = False
