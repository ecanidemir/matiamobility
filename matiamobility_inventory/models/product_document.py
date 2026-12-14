# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Product PDF revision history via archive.

The current datasheet/manual of a product template is the active
``product.document`` named ``<Internal Reference>.pdf`` (see
``product_template._pick_product_pdf``). When a new file with the same
name arrives — form upload or bulk importer — the previous active row
is archived (``active=False``) instead of deleted, so every version
stays readable with its author (``create_uid``) and timestamp
(``create_date``). Rows are ordered oldest-first by record id, so the
newest row is the current version and earlier rows are v1, v2, ...
positionally; no version counter is stored.

No new model and no new stored column: history reuses ``active``,
``create_uid`` and ``create_date`` that already exist on
``product.document`` (verified via live ``fields_get``), so there is
no deploy-window stored-field risk. Archived rows are read-only for
writes: ``write`` refuses them, which also blocks restore-in-place
(no restore in V1). Deleting an archived row requires Settings
administration (``base.group_system``); administrators delete, nobody
restores in place.
"""

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError

#: External id of the Settings administrators group (sysadmin).
ADMIN_GROUP = "base.group_system"

#: Product-owned document models whose binary rows are admin-controlled
#: product PDFs. Every other ``res_model`` (sale orders, BOMs, ...) and
#: the quote/manufacturing send flows (which only read these rows) pass
#: through untouched.
PDF_OWNER_MODELS = ("product.template", "product.product")


class ProductDocument(models.Model):
    """Archive same-name PDF versions, freeze the archive read-only.

    Uploads keep flowing through the standard ``product.document``
    entry points (Documents smart button, bulk importer); versioning
    is a side effect of ``create``/``write``, never a separate step.
    The grouping key is (template, filename case-insensitive), so a
    re-import with changed content supersedes the previous row while
    an unrelated filename coexists untouched.

    Product PDFs are admin-controlled: creating, changing or deleting
    a product-owned binary document requires ``base.group_system``.
    Record-level ``AccessError`` enforcement (not just UI hiding) so
    RPC callers are gated too; the form button stays visible to
    everyone with product access (open/download is read-only).
    """

    _inherit = "product.document"

    @api.model_create_multi
    def create(self, vals_list):
        """Create documents, archiving superseded same-name PDFs.

        Uploading a product PDF requires Settings administration; the
        bulk importer must therefore run with an administrator user.

        @param vals_list: create values, one dict per document.
        @return: created records.
        """
        for vals in vals_list:
            if (
                vals.get("res_model") in PDF_OWNER_MODELS
                and (vals.get("type") or "binary") != "url"
                # Mimetype may be absent in vals (detected on the
                # attachment during create): unknown counts as gated,
                # so a PDF without an explicit mimetype stays blocked.
                # An explicit falsy value is equally unknown.
                and (vals.get("mimetype") or "application/pdf")
                == "application/pdf"
            ):
                self._require_product_pdf_admin()
        records = super().create(vals_list)
        records._archive_superseded_pdf_versions()
        return records

    def write(self, vals):
        """Block non-admin writes; re-version after admin renames.

        A rename that turns a row into the same-name duplicate of a
        sibling archives the older row, just like a fresh upload.

        @param vals: write values.
        @return: super result.
        """
        self._check_product_pdf_admin(vals)
        self._check_pdf_history_readonly()
        result = super().write(vals)
        if "name" in vals or vals.get("active") is True:
            self._archive_superseded_pdf_versions()
        return result

    def unlink(self):
        """Require admin for product-PDF deletes; admin may delete archive.

        Only Settings administrators can delete product PDFs, active or
        archived. Non-admin callers are refused by the admin check before
        anything else. Archived rows stay read-only for ``write``;
        deletion is the only allowed removal path, admin-only.

        @return: super result.
        """
        self._check_product_pdf_admin()
        return super().unlink()

    def action_open_history_pdf(self):
        """Open this archived PDF version in a new browser tab.

        Read-only: returns an ``act_url`` to the linked attachment,
        the same pattern the current-PDF button uses. Guards stay
        untouched.

        @return: ``ir.actions.act_url`` dict.
        """
        self.ensure_one()
        attachment = self.ir_attachment_id
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content/ir.attachment/%s/raw?download=false"
            % attachment.id,
            "target": "new",
        }

    def _require_product_pdf_admin(self):
        """Raise unless the current user is a Settings administrator.

        Single enforcement point for the admin-controlled product PDF
        rule; everyone else keeps read-only open/download.
        """
        if not self.env.user.has_group(ADMIN_GROUP):
            raise AccessError(
                self.env._(
                    "Only Settings administrators can upload, change "
                    "or delete product PDFs."
                )
            )

    def _check_product_pdf_admin(self, vals=None):
        """Require Settings administration for product-PDF rows.

        Gates on effective values (``vals`` over stored), so a
        non-admin cannot flip a non-product document into a
        product-owned binary row via ``write``. Only PDFs are gated:
        known non-PDF binaries (images, sheets) pass, while an unknown
        mimetype counts as gated (fail closed). Scoped to
        product-owned documents, so quote and manufacturing sends
        (read path) and other-model documents pass through untouched.

        @param vals: pending write values, if any.
        """
        vals = vals or {}
        pdfs = self.filtered(
            lambda doc: (
                doc.res_model in PDF_OWNER_MODELS
                and (doc.type or "binary") != "url"
                and (doc.mimetype or "application/pdf") == "application/pdf"
            )
            or (
                vals.get("res_model", doc.res_model) in PDF_OWNER_MODELS
                and vals.get("type", doc.type or "binary") != "url"
                and (
                    vals.get("mimetype", doc.mimetype or "application/pdf")
                    or "application/pdf"
                )
                == "application/pdf"
            )
        )
        if pdfs:
            self._require_product_pdf_admin()

    def _check_pdf_history_readonly(self):
        """Refuse any write to archived product-template PDF rows.

        History rows open and download, but cannot be edited or restored
        in place; the next version comes from a new upload. Only Settings
        administrators can delete archived versions (via ``unlink``).
        Active rows and non-template documents pass through untouched.
        """
        for doc in self:
            if not doc.active:
                if (
                    doc.res_model in PDF_OWNER_MODELS
                    and doc.type == "binary"
                    and doc.mimetype == "application/pdf"
                ):
                    raise UserError(
                        self.env._(
                            "Archived PDF versions are read-only; they cannot be "
                            "changed or restored. Upload a new file to create the "
                            "next version. Only Settings administrators can delete "
                            "archived versions."
                        )
                    )

    def _archive_superseded_pdf_versions(self):
        """Archive older same-name PDFs of the same template.

        Same-template active PDF rows sharing a filename
        (case-insensitive) form one version chain; the newest row
        (highest id) stays current and the rest are archived. A lone
        row changes nothing, so the call is idempotent.
        """
        candidates = self.filtered(
            lambda doc: doc.active
            and doc.res_model == "product.template"
            and doc.res_id
            and doc.type == "binary"
            and doc.name
        )
        if not candidates:
            return
        by_template = {}
        for doc in candidates:
            by_template.setdefault(doc.res_id, []).append(doc)
        for res_id, docs in by_template.items():
            actives = self.search(
                [
                    ("res_model", "=", "product.template"),
                    ("res_id", "=", res_id),
                    ("active", "=", True),
                    ("type", "=", "binary"),
                ]
            )
            wanted = {(doc.name or "").lower() for doc in docs}
            by_name = {}
            for other in actives:
                lowered = (other.name or "").lower()
                if lowered in wanted:
                    by_name.setdefault(lowered, []).append(other)
            for group in by_name.values():
                if len(group) < 2:
                    continue
                group.sort(key=lambda doc: doc.id)
                for older in group[:-1]:
                    older.write({"active": False})
