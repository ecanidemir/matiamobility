# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Shared product-PDF pick rule for QC line models.

Same convention as the product form button (``matiamobility_inventory``):
the ``<Internal Reference>.pdf`` document opens in a form popup. Kept as
plain helpers (not a mixin) so ``matiamobility_qc`` stays independent of
``matiamobility_inventory`` — the rule text is identical, the import is
not needed.
"""

from odoo import _
from odoo.exceptions import UserError


def pdf_domain_for_template(template):
    """Domain matching PDF documents of a product template.

    @param template: ``product.template`` record (single).
    @return: Odoo domain list on ``product.document``.
    """
    return [
        ("res_model", "=", "product.template"),
        ("res_id", "=", template.id),
        ("type", "=", "binary"),
        ("mimetype", "=", "application/pdf"),
    ]


def pick_product_pdf(documents, default_code):
    """Pick the convention-named PDF from a document list.

    Exact ``<default_code>.pdf`` first, then a single
    case-insensitive match; codeless products open only with an
    unambiguous single PDF. Mirrors
    ``product.template._pick_product_pdf``.

    @param documents: ``product.document`` recordset or list.
    @param default_code: internal reference stem, may be empty.
    @return: picked document or None.
    """
    docs = list(documents)
    if not default_code:
        return docs[0] if len(docs) == 1 else None
    expected = "%s.pdf" % default_code
    exact = [doc for doc in docs if doc.name == expected]
    if exact:
        return sorted(exact, key=lambda doc: doc.id)[-1]
    lowered = expected.lower()
    ci = [doc for doc in docs if (doc.name or "").lower() == lowered]
    return ci[0] if len(ci) == 1 else None


def compute_pdf_map(env, templates):
    """Batch-pick one PDF per template in a single search.

    @param env: Odoo environment.
    @param templates: ``product.template`` recordset.
    @return: dict mapping template id to picked document or None.
    """
    result = {}
    if not templates:
        return result
    all_docs = env["product.document"].search(
        [
            ("res_model", "=", "product.template"),
            ("res_id", "in", templates.ids),
            ("type", "=", "binary"),
            ("mimetype", "=", "application/pdf"),
        ]
    )
    buckets = {}
    for doc in all_docs:
        buckets.setdefault(doc.res_id, []).append(doc)
    for template in templates:
        result[template.id] = pick_product_pdf(
            buckets.get(template.id, []), template.default_code
        )
    return result


def open_product_pdf_action(env, template, product_label):
    """Build the one-click PDF popup action for a template's PDF.

    Creates the readonly preview record and opens it in a modal, so
    the PDF itself renders edge-to-edge — not the ``product.document``
    edit form.

    @param env: Odoo environment.
    @param template: ``product.template`` record (single).
    @param product_label: display name used in the RPC-guard error.
    @return: ``ir.actions.act_window`` dict (``target=new``).
    """
    if not template:
        raise UserError(
            env._("No drawing is attached to %(product)s.")
            % {"product": product_label}
        )
    picked = pick_product_pdf(
        env["product.document"].search(pdf_domain_for_template(template)),
        template.default_code,
    )
    if picked is None:
        raise UserError(
            env._("No drawing is attached to %(product)s.")
            % {"product": product_label}
        )
    preview = env["matiamobility.ncr.pdf.preview"].create(
        {
            "name": picked.name,
            "attachment_id": picked.ir_attachment_id.id,
        }
    )
    return {
        "type": "ir.actions.act_window",
        "name": picked.name,
        "res_model": "matiamobility.ncr.pdf.preview",
        "res_id": preview.id,
        "view_mode": "form",
        "views": [
            (
                env.ref("matiamobility_qc.view_ncr_pdf_preview_form").id,
                "form",
            )
        ],
        "target": "new",
    }
