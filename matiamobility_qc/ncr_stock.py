# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Warehouse stock scope for NCR product/lot selection (read-only helpers).

An NCR batch can only come from real on-hand stock, and the user rule is
narrow: only the warehouse ``Stock`` subtree (shelves included, putaway
targets live there) and the ``Spare`` locations count. NCR, scrap, transit,
customer, and subcontract locations never offer products or lots.

Location naming follows the convention already used by the planning count
sheet (``matiamobility_planning/models/capacity.py``): inside one
warehouse, a location whose path contains ``Spare`` is a spare location,
``NCR`` is the quarantine area, ``Subcontract`` is vendor-owned. Stock is
resolved structurally (``child_of`` the warehouse stock location) instead
of by name, so shelf sub-locations are covered without string matching.

Every helper below is strictly read-only (``sudo`` only reads quants and
locations, never writes); they run on form open, so each does exactly one
indexed query plus Python-side grouping.
"""

STOCK_EXCLUDED_NAME_PARTS = ("NCR", "Subcontract")
"""Name parts that never count as selectable stock (quarantine, fason)."""

SPARE_NAME_PART = "Spare"
"""Name part marking a spare-parts location inside a warehouse."""


def _loc_cname(location):
    """Return the location path with fallback (planning count-sheet rule).

    :param location: ``stock.location`` record.
    :return: complete path or plain name, never False.
    """
    try:
        return location.complete_name or location.name or ""
    except Exception:
        try:
            return location.name or ""
        except Exception:
            return ""


def stock_spare_location_ids(env, warehouse):
    """Internal Stock + Spare location ids of one warehouse.

    Stock means the whole ``lot_stock_id`` subtree (shelves included);
    Spare means internal warehouse locations whose path contains
    ``Spare``. NCR and subcontract locations are excluded either way.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :return: sorted list of location ids (may be empty).
    """
    location_model = env["stock.location"].sudo()
    if not warehouse or not warehouse.exists():
        return []
    found = set()
    stock_root = warehouse.lot_stock_id
    if stock_root and stock_root.exists():
        found.update(
            location_model.search(
                [
                    ("id", "child_of", stock_root.id),
                    ("usage", "=", "internal"),
                ]
            ).ids
        )
    view_root = warehouse.view_location_id
    if view_root and view_root.exists():
        for location in location_model.search(
            [
                ("location_id", "child_of", view_root.id),
                ("usage", "=", "internal"),
            ]
        ):
            cname = _loc_cname(location)
            if any(part in cname for part in STOCK_EXCLUDED_NAME_PARTS):
                continue
            if SPARE_NAME_PART in cname:
                found.add(location.id)
    return sorted(found)


def stocked_product_ids(env, warehouse):
    """Product ids with on-hand stock in the warehouse Stock/Spare scope.

    On-hand means ``quantity > 0`` (the shelf-visible rule); reserved
    quantities stay selectable here and are enforced by the quantity
    guard at confirm time, exactly like the wizard availability check.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :return: sorted list of product ids (may be empty).
    """
    location_ids = stock_spare_location_ids(env, warehouse)
    if not location_ids:
        return []
    quants = (
        env["stock.quant"]
        .sudo()
        .search(
            [
                ("location_id", "child_of", location_ids),
                ("quantity", ">", 0),
            ]
        )
    )
    return sorted(set(quants.mapped("product_id").ids))


def stocked_lot_ids(env, warehouse, product):
    """Lot ids of one product with on-hand stock in the Stock/Spare scope.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :param product: ``product.product`` record (single, may be empty).
    :return: sorted list of lot ids (may be empty).
    """
    if not product or not product.exists():
        return []
    location_ids = stock_spare_location_ids(env, warehouse)
    if not location_ids:
        return []
    quants = (
        env["stock.quant"]
        .sudo()
        .search(
            [
                ("product_id", "=", product.id),
                ("lot_id", "!=", False),
                ("location_id", "child_of", location_ids),
                ("quantity", ">", 0),
            ]
        )
    )
    return sorted(set(quants.mapped("lot_id").ids))
