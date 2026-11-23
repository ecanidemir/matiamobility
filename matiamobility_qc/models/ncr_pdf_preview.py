# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""One-click PDF popup for NCR product drawings.

Same behavior as the inventory preview wizard, kept as a separate model
so ``matiamobility_qc`` stays independent of
``matiamobility_inventory``: the Drawing icon on NCR batches, repair
jobs and consumed parts opens this transient record in a modal and the
frameless form embeds the ``<Internal Reference>.pdf`` in an iframe, so
the PDF itself fills the popup.
"""

from odoo import api, fields, models


class NcrPdfPreview(models.TransientModel):
    """Modal shell rendering one NCR product PDF edge-to-edge."""

    _name = "matiamobility.ncr.pdf.preview"
    _description = "NCR PDF Preview"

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
        """Embed the attachment in a frameless iframe.

        ``sanitize=False`` is required: the default sanitizer strips
        iframes. The URL serves the file inline, so the browser PDF
        viewer renders it with its own toolbar.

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
                    'style="width:100%%;height:75vh;border:0;display:block">'
                    "</iframe>" % url
                )
            else:
                preview.viewer_html = False
