# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Shared helpers for PO line <-> MO conversion.

BOM lookup order (variant first, then template) mirrors the resupply
gap computation in ``purchase_order.py``. Missing BOMs are never
converted in place: the first use copies components into a new BOM of
the other type (operations are stripped for subcontract targets, which
Odoo forbids there; byproducts block a subcontract copy).
"""

from odoo import _
from odoo.exceptions import UserError

#: Category (matched by name up the parent chain) whose products never
#: show the PO <-> MO conversion buttons.
CONVERSION_BLOCKED_CATEGORY = "Finished Goods"

#: Company country code whose records never show the conversion buttons.
CONVERSION_BLOCKED_COUNTRY = "US"


def conversion_block_reason(company, product):
    """Check whether the PO <-> MO conversion is ruled out.

    Blocked when the company sits in the excluded country or the product
    belongs to the excluded category (ancestors included, case-insensitive).

    @param company: ``res.company`` (single, may be empty).
    @param product: ``product.product`` (single, may be empty).
    @return: False when allowed, else the reason (translated).
    """
    if company and (company.country_id.code or "").upper() == CONVERSION_BLOCKED_COUNTRY:
        return _("Conversion is disabled for this company.")
    categ = product.product_tmpl_id.categ_id if product else False
    while categ:
        if (categ.name or "").strip().casefold() == CONVERSION_BLOCKED_CATEGORY.casefold():
            return _("Conversion is disabled for products in category %s.") % categ.name
        categ = categ.parent_id
    return False


def find_bom(env, product, bom_type, company=False):
    """Find the active BOM of a type for a product variant.

    @param env: Odoo environment.
    @param product: ``product.product`` record (single).
    @param bom_type: ``normal`` or ``subcontract``.
    @param company: ``res.company`` record (single) or False for any company.
    @return: ``mrp.bom`` record (maybe empty).
    """
    Bom = env["mrp.bom"]
    domain = [
        ("type", "=", bom_type),
        ("product_id", "=", product.id),
        ("active", "=", True),
    ]
    if company:
        domain += ["|", ("company_id", "=", False), ("company_id", "=", company.id)]
    bom = Bom.search(domain, limit=1)
    if not bom:
        domain = [
            ("type", "=", bom_type),
            ("product_tmpl_id", "=", product.product_tmpl_id.id),
            ("product_id", "=", False),
            ("active", "=", True),
        ]
        if company:
            domain += ["|", ("company_id", "=", False), ("company_id", "=", company.id)]
        bom = Bom.search(domain, limit=1)
    return bom


def copy_bom_for_type(env, source, target_type, subcontractor=False):
    """Copy a BOM's components into a new BOM of another type.

    The source is never modified (append-only). Operations are stripped
    for subcontract targets (Odoo forbids operations there); byproducts
    are copied for normal targets and block a subcontract copy.

    @param env: Odoo environment.
    @param source: ``mrp.bom`` to copy components from (single).
    @param target_type: ``normal`` or ``subcontract``.
    @param subcontractor: ``res.partner`` for subcontractor_ids (single or False).
    @return: created ``mrp.bom`` record.
    """
    if not source.bom_line_ids:
        raise UserError(
            _("BOM %s has no components; nothing to copy.")
            % source.display_name
        )
    if target_type == "subcontract" and source.byproduct_ids:
        raise UserError(
            _("BOM %s has by-products; cannot create a subcontract copy (Odoo does not allow by-products on subcontract BOMs).")
            % source.display_name
        )
    vals = {
        "type": target_type,
        "product_id": source.product_id.id or False,
        "product_tmpl_id": source.product_tmpl_id.id,
        "product_qty": source.product_qty,
        "product_uom_id": source.product_uom_id.id,
        "company_id": source.company_id.id or False,
        "produce_delay": source.produce_delay,
        "days_to_prepare_mo": source.days_to_prepare_mo,
        # Subcontract copies stay picking-type agnostic (False matches any
        # picking in _bom_find_domain; the receipt type would not match a
        # manufacturing type). Normal copies keep the source's type.
        "picking_type_id": (
            False
            if target_type == "subcontract"
            else source.picking_type_id.id or False
        ),
        "active": True,
        "bom_line_ids": [
            (
                0,
                0,
                {
                    "product_id": line.product_id.id,
                    "product_qty": line.product_qty,
                    "product_uom_id": line.product_uom_id.id,
                    "sequence": line.sequence,
                },
            )
            for line in source.bom_line_ids
        ],
    }
    if source.code:
        base = source.code
        for suffix in ("-FSN", "-IN"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
        vals["code"] = "%s-%s" % (
            base,
            "FSN" if target_type == "subcontract" else "IN",
        )
    if target_type == "subcontract" and subcontractor:
        vals["subcontractor_ids"] = [(6, 0, [subcontractor.id])]
    if target_type == "normal":
        vals["byproduct_ids"] = [
            (
                0,
                0,
                {
                    "product_id": by.product_id.id,
                    "product_qty": by.product_qty,
                    "product_uom_id": by.product_uom_id.id,
                },
            )
            for by in source.byproduct_ids
        ]
    return env["mrp.bom"].create(vals)


def find_supplierinfo(env, partner, product):
    """Find the best supplier price line for a product variant.

    Variant-specific line wins, template-level line is the fallback.

    @param env: Odoo environment.
    @param partner: ``res.partner`` record (single).
    @param product: ``product.product`` record (single).
    @return: ``product.supplierinfo`` record (maybe empty).
    """
    SInfo = env["product.supplierinfo"]
    info = SInfo.search(
        [("partner_id", "=", partner.id), ("product_id", "=", product.id)],
        limit=1,
    )
    if not info:
        info = SInfo.search(
            [
                ("partner_id", "=", partner.id),
                ("product_tmpl_id", "=", product.product_tmpl_id.id),
                ("product_id", "=", False),
            ],
            limit=1,
        )
    return info
