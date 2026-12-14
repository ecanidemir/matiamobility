# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Single-language product master fields.

Product names and the purchase/receipt/delivery descriptions are shared
codes and technical specs (e.g. ``F2-6.4 VFD``), not translatable prose.
With ``translate=True`` every rename had to be entered twice (TR + EN) and
the second entry was routinely forgotten, so the two languages silently
diverged. These overrides keep one value per field in every language; only
the picking description (``description_picking``) stays translated.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# Label/report layout limit: longer names break printed labels and reports.
MAX_PRODUCT_NAME_LENGTH = 55


class ProductTemplate(models.Model):
    """Hold product master texts in a single language.

    Only the ``translate`` flag changes; labels, help texts and everything
    else merge from the core definitions. On upgrade the ORM converts the
    ``jsonb`` columns to plain text keeping the English value
    (``convert_column_translatable`` takes ``->>'en_US'``), so no data is
    lost: the pre-change parity report (``scratch/``) shows zero TR/EN
    conflicts on all four fields.
    """

    _inherit = "product.template"

    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this product. The button opens that file directly.",
    )

    has_product_pdf_history = fields.Boolean(
        string="Has Product PDF History",
        compute="_compute_has_product_pdf_history",
        store=False,
        help="Whether an older PDF version of this product is kept in "
        "the read-only history.",
    )

    name = fields.Char(translate=False)
    description_purchase = fields.Text(translate=False)
    description_pickingin = fields.Text(translate=False)
    description_pickingout = fields.Text(translate=False)

    @api.model_create_multi
    def create(self, vals_list):
        """Strip leading/trailing spaces from product names on create.

        The web client trims its own inputs, but API/import writes bypass
        it, so stray spaces accumulated over time (116 records cleaned on
        2026-11-14). Stripping here closes that gap for every entry path.

        @param vals_list: list of create value dicts.
        @return: created records.
        """
        for vals in vals_list:
            if vals.get("name"):
                vals["name"] = vals["name"].strip()
        return super().create(vals_list)

    def write(self, vals):
        """Strip leading/trailing spaces from product names on write.

        @param vals: write values (``name`` is stripped when present).
        @return: True.
        """
        if vals.get("name"):
            vals["name"] = vals["name"].strip()
        return super().write(vals)

    @api.constrains("name")
    def _check_name_length(self):
        """Block product names longer than 55 characters.

        Long names break labels, reports and barcode layouts. The check
        runs only when ``name`` is written, so existing records never block
        a module upgrade; they are stopped at the next rename until
        shortened. Raises a bilingual warning (EN source, TR in
        ``i18n/tr.po``) instead of failing silently.
        """
        for record in self:
            if record.name and len(record.name) > MAX_PRODUCT_NAME_LENGTH:
                raise ValidationError(
                    self.env._(
                        "Product name cannot be longer than "
                        "%(limit)s characters (currently %(length)s). "
                        "Shorten it before saving."
                    )
                    % {
                        "limit": MAX_PRODUCT_NAME_LENGTH,
                        "length": len(record.name),
                    }
                )

    def _product_pdf_domain(self):
        """Domain matching PDF documents of this product template.

        @return: Odoo domain list on ``product.document``.
        """
        self.ensure_one()
        return [
            ("res_model", "=", "product.template"),
            ("res_id", "=", self.id),
            ("type", "=", "binary"),
            ("mimetype", "=", "application/pdf"),
        ]

    def _compute_has_product_pdf(self):
        """Flag templates holding the convention-named PDF document.

        True only when ``_pick_product_pdf`` finds a name match, so the
        button is visible exactly when it would open a PDF directly.
        Documents live outside the template's relational path, so this
        non-stored flag is recomputed on every read. No database column
        exists, hence no manifest bump on upgrade. One query for the
        whole batch (list views read this flag per row).
        """
        all_docs = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "in", self.ids),
                ("type", "=", "binary"),
                ("mimetype", "=", "application/pdf"),
            ]
        )
        for template in self:
            template.has_product_pdf = (
                template._pick_product_pdf(
                    all_docs.filtered(
                        lambda doc, tid=template.id: doc.res_id == tid
                    )
                )
                is not None
            )

    def _compute_has_product_pdf_history(self):
        """Flag templates keeping an archived PDF version.

        True when at least one inactive (archived) PDF document is
        linked to this template. Like ``has_product_pdf`` this flag is
        non-stored, so no database column exists and no manifest bump
        is needed for it.

        @return: None (values are set on the records).
        """
        counts = self.env["product.document"].read_group(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "in", self.ids),
                ("type", "=", "binary"),
                ("mimetype", "=", "application/pdf"),
                ("active", "=", False),
            ],
            ["res_id"],
            ["res_id"],
        )
        flagged = {
            row["res_id"][0] for row in counts if row.get("res_id")
        }
        for template in self:
            template.has_product_pdf_history = template.id in flagged

    def _product_pdf_history_domain(self):
        """Domain matching archived PDF versions of this template.

        Inactive rows only; the current (active) PDF is never history.

        @return: Odoo domain list on ``product.document``.
        """
        self.ensure_one()
        return [
            ("res_model", "=", "product.template"),
            ("res_id", "=", self.id),
            ("type", "=", "binary"),
            ("mimetype", "=", "application/pdf"),
            ("active", "=", False),
        ]

    def _pick_product_pdf(self, documents):
        """Pick the convention-named PDF from this template's documents.

        Pick rule (same priority as the bulk importer): exact
        ``<default_code>.pdf`` name first; single case-insensitive
        candidate second. Without a code only an unambiguous single PDF
        opens directly. A code rename orphans the current file (the name
        no longer matches); an importer re-run with the new stem heals
        it. Codeless products stay form-only by design (the importer
        needs a stem to match).

        @param documents: ``product.document`` recordset of this template.
        @return: picked document or ``None`` when no name matches.
        """
        self.ensure_one()
        if not self.default_code:
            return documents if len(documents) == 1 else None
        expected = "%s.pdf" % self.default_code
        exact = documents.filtered(lambda doc: doc.name == expected)
        if exact:
            return exact.sorted("id")[-1]
        ci = documents.filtered(
            lambda doc: (doc.name or "").lower() == expected.lower()
        )
        return ci if len(ci) == 1 else None

    def action_open_product_pdf(self):
        """Open the convention-named PDF, or the document list.

        The PDF named ``<default_code>.pdf`` opens directly in a new
        browser tab through the ``ir.attachment`` raw content URL, even
        when the product holds several documents. The button is visible
        only when such a PDF exists; the Documents-list fallback below
        serves direct RPC callers.

        @return: ``ir.actions.act_url`` or ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        documents = self.env["product.document"].search(
            self._product_pdf_domain()
        )
        picked = self._pick_product_pdf(documents)
        if picked is not None:
            attachment = picked.ir_attachment_id
            return {
                "type": "ir.actions.act_url",
                "url": "/web/content/ir.attachment/%s/raw?download=false"
                % attachment.id,
                "target": "new",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Product Documents"),
            "res_model": "product.document",
            "view_mode": "kanban,list,form",
            "domain": self._product_pdf_domain(),
            "target": "current",
        }

    def action_open_product_pdf_history(self):
        """Open archived PDF versions of this product, oldest first.

        Rows are read-only (the history list hides Create/Delete and
        the history form is fully read-only; the server also refuses
        writes on archived rows). The current PDF keeps opening
        through ``action_open_product_pdf``; this action never shows
        it. Versions need no stored counter: record-id order makes
        the earliest row v1 and the last archived row the previous
        version.

        @return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        list_view = self.env.ref(
            "matiamobility_inventory.view_product_document_list_pdf_history",
            raise_if_not_found=False,
        )
        form_view = self.env.ref(
            "matiamobility_inventory.view_product_document_form_pdf_history",
            raise_if_not_found=False,
        )
        action = {
            "type": "ir.actions.act_window",
            "name": self.env._("PDF History"),
            "res_model": "product.document",
            "domain": self._product_pdf_history_domain(),
            "context": {"active_test": False},
            "target": "current",
        }
        views = []
        if list_view:
            views.append((list_view.id, "list"))
        if form_view:
            views.append((form_view.id, "form"))
        if views:
            action["views"] = views
        else:
            action["view_mode"] = "list,form"
        return action
