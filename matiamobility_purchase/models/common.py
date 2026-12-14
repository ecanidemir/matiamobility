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
        return company.env._("Conversion is disabled for this company.")
    categ = product.product_tmpl_id.categ_id if product else False
    while categ:
        if (categ.name or "").strip().casefold() == CONVERSION_BLOCKED_CATEGORY.casefold():
            return company.env._("Conversion is disabled for products in category %s.") % categ.name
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
            env._("BOM %s has no components; nothing to copy.")
            % source.display_name
        )
    if target_type == "subcontract" and source.byproduct_ids:
        raise UserError(
            env._("BOM %s has by-products; cannot create a subcontract copy (Odoo does not allow by-products on subcontract BOMs).")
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


def grow_subcontract_in_place(env, line, delta_line, mo=False, move=False):
    """Grow an open subcontract chain instead of opening a parallel one.

    The receipt move's demand is raised so the standard PO write finds no
    missing receipt (it counts open moves by demand), then the single
    open subcontract MO grows; its raw moves scale, so the RES demand
    follows. Shared by the PO quantity increase and the IN over-receipt
    wizard so both flows use one formula.

    @param env: Odoo environment.
    @param line: ``purchase.order.line`` to grow (single).
    @param delta_line: quantity to add, in the line UoM.
    @param mo: optional open ``mrp.production`` already resolved.
    @param move: optional receipt ``stock.move`` to align first.
    @return: the grown ``mrp.production`` (empty when no open MO).
    """
    line.ensure_one()
    if not mo:
        mo = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        ).filtered(lambda m: m.state in ("confirmed", "progress"))[:1]
    if not mo:
        return env["mrp.production"].browse()
    product = line.product_id
    delta_product = line.product_uom_id._compute_quantity(
        delta_line, product.uom_id, rounding_method="HALF-UP"
    )
    # Mirror core _get_qty_procurement: incoming open moves count as demand,
    # purchase returns count as outgoing (subtracted), done/cancel are out
    # of the open pool.
    open_moves = line.move_ids.filtered(
        lambda m: m.picking_id and m.state not in ("done", "cancel")
    )
    returns = open_moves.filtered(
        lambda m: getattr(m, "_is_purchase_return", lambda: False)()
        or m.location_dest_id.usage == "supplier"
    )
    incoming = open_moves - returns
    if move and move not in returns and move.state not in ("done", "cancel"):
        incoming = move | (incoming - move)
    if incoming:
        target_open = line.product_qty + delta_line - line.qty_received
        total_open = sum(
            m.product_uom._compute_quantity(
                m.product_uom_qty, line.product_uom_id, rounding_method="HALF-UP"
            )
            for m in incoming
        ) - sum(
            m.product_uom._compute_quantity(
                m.product_uom_qty, line.product_uom_id, rounding_method="HALF-UP"
            )
            for m in returns
        )
        adjust_line = target_open - total_open
        first = incoming[0]
        if line.product_uom_id.compare(adjust_line, 0.0) > 0:
            adjust_move = line.product_uom_id._compute_quantity(
                adjust_line, first.product_uom, rounding_method="HALF-UP"
            )
            if first.product_uom.compare(adjust_move, 0.0) > 0:
                first.with_context(do_not_unreserve=True).write(
                    {"product_uom_qty": first.product_uom_qty + adjust_move}
                )
    delta_mo = product.uom_id._compute_quantity(
        delta_product, mo.product_uom_id, rounding_method="HALF-UP"
    )
    if mo.product_uom_id.compare(delta_mo, 0.0) > 0:
        env["change.production.qty"].create(
            {"mo_id": mo.id, "product_qty": mo.product_qty + delta_mo}
        ).change_prod_qty()
    return mo


def find_supplierinfo(env, partner, product, company=False):
    """Find the best supplier price line for a product variant.

    Variant-specific line wins, template-level line is the fallback.
    When a company is given, its own price list wins over other
    companies' (shared lists still count); otherwise the first match
    wins, as before.

    @param env: Odoo environment.
    @param partner: ``res.partner`` record (single).
    @param product: ``product.product`` record (single).
    @param company: ``res.company`` record (single) or False.
    @return: ``product.supplierinfo`` record (maybe empty).
    """
    SInfo = env["product.supplierinfo"]
    if company:
        # Own price list first, shared lists next; other companies'
        # lists are never preferred when these exist.
        for dom_company in (company.id, False):
            info = SInfo.search(
                [
                    ("partner_id", "=", partner.id),
                    ("product_id", "=", product.id),
                    ("company_id", "=", dom_company),
                ],
                limit=1,
            )
            if info:
                return info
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
