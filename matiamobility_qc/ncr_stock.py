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


def is_trusted_migration(env):
    """Check whether the migration bypass may apply (server-side token).

    The ``ncr_migration`` context flag alone is client-controllable (any
    RPC caller can set it), so it grants nothing by itself. Migration
    history stays transportable through trusted channels only:
    superuser mode (shell, post-migrate, sudo server actions) or a
    system administrator (Settings access). Reporters and NCR managers
    cannot forge it.

    :param env: Odoo environment.
    :return: True only with the flag plus a trusted user.
    """
    if not env.context.get("ncr_migration"):
        return False
    try:
        if env.su:
            return True
    except Exception:
        pass
    try:
        return bool(env.user.has_group("base.group_system"))
    except Exception:
        return False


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


def stock_spare_location_ids(env, warehouse, _scope_cache=None):
    """Internal Stock + Spare location ids of one warehouse.

    Stock means the whole ``lot_stock_id`` subtree (shelves included);
    Spare means internal warehouse locations whose path contains
    ``Spare``. NCR and subcontract locations are excluded either way.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :param _scope_cache: optional dict keyed by warehouse id for one
        compute batch; when given, the per-warehouse search runs once
        and later rows reuse the cached ids (same env).
    :return: sorted list of location ids (may be empty).
    """
    # Cache first: the warehouse id alone keys the batch scope, so a
    # cache hit skips all four record reads below (warehouse, stock
    # root, view root). The exists() checks run only on a miss.
    cache_key = warehouse.id if warehouse else 0
    if _scope_cache is not None and cache_key in _scope_cache:
        return _scope_cache[cache_key]
    location_model = env["stock.location"].sudo()
    if not warehouse or not warehouse.exists():
        if _scope_cache is not None:
            _scope_cache[cache_key] = []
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
    result = sorted(found)
    if _scope_cache is not None:
        _scope_cache[cache_key] = result
    return result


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


def stocked_lot_ids(env, warehouse, product, location=None, _scope_cache=None):
    """Lot ids of one product with free stock in the Stock/Spare scope.

    Free means on-hand minus reserved (``quantity - reserved_quantity``),
    lot-aware and summed across quants — the exact number the batch
    quantity guard enforces (:func:`available_qty_at`). A lot that is
    fully reserved (free 0) is NOT listed, so the dropdown can never
    offer a lot that fails with "Only 0.0 ... on hand" at confirm.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :param product: ``product.product`` record (single, may be empty).
    :param location: optional ``stock.location`` to narrow the scope to;
        when set, only lots with free stock at that location are listed
        (the NCR batch flow uses this after the source location is picked).
    :param _scope_cache: optional per-batch warehouse scope cache,
        forwarded to :func:`stock_spare_location_ids`.
    :return: sorted list of lot ids (may be empty).
    """
    if not product or not product.exists():
        return []
    location_ids = stock_spare_location_ids(env, warehouse, _scope_cache)
    if not location_ids:
        return []
    domain = [
        ("product_id", "=", product.id),
        ("lot_id", "!=", False),
        ("location_id", "child_of", location_ids),
        ("quantity", ">", 0),
    ]
    if location and location.exists():
        domain.append(("location_id", "=", location.id))
    free_by_lot = {}
    for quant in env["stock.quant"].sudo().search(domain):
        if not quant.lot_id:
            continue
        free_by_lot.setdefault(quant.lot_id.id, 0.0)
        free_by_lot[quant.lot_id.id] += (
            quant.quantity - quant.reserved_quantity
        )
    return sorted(
        lot_id for lot_id, free in free_by_lot.items() if free > 0
    )


def free_lot_ids_at(env, product, location):
    """Lot ids with free stock at one exact location (lot-aware).

    The QC quarantine location sits outside the Stock/Spare scope, so
    :func:`stocked_lot_ids` never offers its lots. Batches whose
    source IS that location (receipt-fail NCRs before inspection
    release) resolve their lots here instead: on-hand minus reserved,
    summed per lot, strictly positive — the same free-stock rule the
    quantity guard enforces.

    :param env: Odoo environment.
    :param product: ``product.product`` record (single).
    :param location: ``stock.location`` record (single).
    :return: sorted list of lot ids (may be empty).
    """
    if not product or not product.exists() or not location or not location.exists():
        return []
    free_by_lot = {}
    quants = (
        env["stock.quant"]
        .sudo()
        .search(
            [
                ("product_id", "=", product.id),
                ("location_id", "=", location.id),
                ("lot_id", "!=", False),
                ("quantity", ">", 0),
            ]
        )
    )
    for quant in quants:
        free_by_lot.setdefault(quant.lot_id.id, 0.0)
        free_by_lot[quant.lot_id.id] += (
            quant.quantity - quant.reserved_quantity
        )
    return sorted(
        lot_id for lot_id, free in free_by_lot.items() if free > 0
    )


def user_visible_lot_ids(env, sudo_ids, own=None):
    """Filter sudo-found lot ids down to the user's readable set.

    ``stocked_lot_ids`` reads quants sudoed, so the id
    list may contain cross-company lots (e.g. a multi-company
    ``stock.lot`` rule). Assigning those ids to a user-scope computed
    M2M crashes the form on prefetch (``AccessError``). A user-scope
    ``search([('id', 'in', ids)])`` never raises -- it only filters --
    so it is the safe gate. ``own`` (the currently stored lot) is kept
    only when the user can actually read it; otherwise it drops out
    and the standard company message owns the field (no data hole).

    :param env: user environment (never sudoed here).
    :param sudo_ids: lot ids found via sudoed quant reads.
    :param own: optional ``stock.lot`` record (the stored value).
    :return: sorted list of user-readable lot ids (may be empty).
    """
    candidates = set(sudo_ids or [])
    own_id = False
    try:
        own_id = own.id if own else False
    except Exception:
        own_id = False
    if own_id:
        try:
            if own.exists():
                candidates.add(own_id)
        except Exception:
            candidates.add(own_id)
    if not candidates:
        return []
    return env["stock.lot"].search([("id", "in", sorted(candidates))]).ids


def stocked_location_ids(env, warehouse, product, _scope_cache=None):
    """Location ids holding on-hand stock of one product (Stock/Spare scope).

    This is the location picker behind the NCR batch flow: after the
    product is picked, only these locations are offered as the batch
    source, so the source can never point at an empty (or NCR) shelf.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single, may be empty).
    :param product: ``product.product`` record (single, may be empty).
    :param _scope_cache: optional per-batch warehouse scope cache,
        forwarded to :func:`stock_spare_location_ids`.
    :return: sorted list of location ids (may be empty).
    """
    if not product or not product.exists():
        return []
    location_ids = stock_spare_location_ids(env, warehouse, _scope_cache)
    if not location_ids:
        return []
    quants = (
        env["stock.quant"]
        .sudo()
        .search(
            [
                ("product_id", "=", product.id),
                ("location_id", "child_of", location_ids),
                ("quantity", ">", 0),
            ]
        )
    )
    return sorted(set(quants.mapped("location_id").ids))


def available_qty_at(env, product, location, lot=None):
    """Free quantity of a product at one location (on-hand minus reserved).

    Lot-aware when a lot is given. This is the single rule behind the
    batch quantity guard, the on-hand display, and the over-quantity
    warning, so all three always agree.

    :param env: Odoo environment.
    :param product: ``product.product`` record (single).
    :param location: ``stock.location`` record (single).
    :param lot: optional ``stock.lot`` record (single).
    :return: available quantity as float (0.0 when product/location missing).
    """
    if not product or not product.exists():
        return 0.0
    if not location or not location.exists():
        return 0.0
    domain = [
        ("product_id", "=", product.id),
        ("location_id", "=", location.id),
    ]
    if lot and lot.exists():
        domain.append(("lot_id", "=", lot.id))
    return sum(
        quant.quantity - quant.reserved_quantity
        for quant in env["stock.quant"].sudo().search(domain)
    )


def onhand_qty_at(env, product, location, lot=None):
    """Total on-hand quantity at one location (including reserved stock).

    Lot-aware when a lot is given. This is the depot ceiling behind the
    wizard "Depot" column: the user can never segregate more than what
    physically sits on the shelf, reserved or not.

    :param env: Odoo environment.
    :param product: ``product.product`` record (single).
    :param location: ``stock.location`` record (single).
    :param lot: optional ``stock.lot`` record (single).
    :return: on-hand quantity as float (0.0 when product/location missing).
    """
    if not product or not product.exists():
        return 0.0
    if not location or not location.exists():
        return 0.0
    domain = [
        ("product_id", "=", product.id),
        ("location_id", "=", location.id),
    ]
    if lot and lot.exists():
        domain.append(("lot_id", "=", lot.id))
    return sum(
        quant.quantity
        for quant in env["stock.quant"].sudo().search(domain)
    )


def free_reservations(env, product, needed, location, lot=None, limit=50):
    """Unreserve assigned moves until free stock covers the need.

    Unreserves whole assigned moves holding this product at the given
    location (oldest first, lot-aware when a lot is given), until the
    free quantity covers ``needed`` (product unit). Moves reserving
    other lots of a tracked product are left alone. Stops after
    ``limit`` unreserves to bound the blast radius.

    :param env: Odoo environment.
    :param product: ``product.product`` record (single).
    :param needed: quantity needed in the product unit.
    :param location: ``stock.location`` record (single).
    :param lot: optional ``stock.lot`` record (single).
    :param limit: maximum unreserve operations.
    :return: list of freed reservation display names (picking name or
        move id fallback).
    """
    freed_names = []
    for _attempt in range(max(limit, 1)):
        if available_qty_at(env, product, location, lot) >= needed:
            return freed_names
        candidates = (
            env["stock.move"]
            .search(
                [
                    ("state", "in", ("assigned", "partially_available")),
                    ("product_id", "=", product.id),
                    ("move_line_ids.location_id", "=", location.id),
                ],
                order="id",
                limit=50,
            )
        )
        moved = False
        for move in candidates:
            reserving = move.move_line_ids.filtered(
                lambda ml: ml.location_id.id == location.id
                and ml.product_id.id == product.id
                and (
                    not lot
                    or (ml.lot_id and ml.lot_id.id == lot.id)
                )
                and ml.quantity > 0
            )
            if not reserving:
                continue
            move._do_unreserve()
            name = move.picking_id.display_name or "#%s" % move.id
            if name not in freed_names:
                freed_names.append(name)
            moved = True
            break
        if not moved:
            return freed_names
    return freed_names
