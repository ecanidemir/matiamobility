# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Shared helpers for PO line <-> MO conversion.

BOM lookup order (variant first, then template) mirrors the resupply
gap computation in ``purchase_order.py``.
"""


def find_bom(env, product, bom_type, company=False):
    """Find the active BOM of a type for a product variant.

    @param env: Odoo environment.
    @param product: ``product.product`` record (single).
    @param bom_type: ``normal`` or ``subcontract``.
    @param company: ``res.company`` record (single) or False for any company.
    @return: ``mrp.bom`` record (maybe empty).
    """
    Bom = env["mrp.bom"]
    domain = [("type", "=", bom_type), ("product_id", "=", product.id)]
    if company:
        domain += ["|", ("company_id", "=", False), ("company_id", "=", company.id)]
    bom = Bom.search(domain, limit=1)
    if not bom:
        domain = [
            ("type", "=", bom_type),
            ("product_tmpl_id", "=", product.product_tmpl_id.id),
            ("product_id", "=", False),
        ]
        if company:
            domain += ["|", ("company_id", "=", False), ("company_id", "=", company.id)]
        bom = Bom.search(domain, limit=1)
    return bom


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
