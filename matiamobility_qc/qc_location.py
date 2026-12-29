# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Per-warehouse QC quarantine location naming + resolution.

Mirror of ``ncr_location.py`` for the receipt quarantine flow: planned
products validate into this location (a direct child of the warehouse
view root, OUTSIDE the ``lot_stock_id`` subtree) so manufacturing
reservations can never pull uninspected stock. Goods leave it only
through the QC-pass release transfer (putaway target) or the NCR
segregation flow, exactly like the NCR location.
"""

QC_LOCATION_NAMES = ("Quality Control", "Quality Control Area")
"""Names ever used for the QC quarantine location."""

import logging

_logger = logging.getLogger(__name__)

QC_LOCATION_NAME = "Quality Control"
"""Canonical name created for new warehouses."""


def resolve_qc_location(env, warehouse, create=True):
    """Find (or create) the warehouse QC quarantine location.

    The location is an internal direct child of
    ``warehouse.view_location_id`` — sibling of the stock root, never
    inside it — so quants there stay invisible to stock reservations
    while remaining ordinary internal stock for transfers and NCRs.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single).
    :param create: when True, create the location if none is found.
    :return: ``stock.location`` record (may be empty when not found and
        ``create`` is False, or when the warehouse has no view root).
    """
    location_model = env["stock.location"]
    if not warehouse or not warehouse.exists():
        return location_model.browse()
    view_root = warehouse.view_location_id
    if not view_root or not view_root.exists():
        return location_model.browse()
    # active_test=False: an inactive warehouse-field location must
    # stay a candidate (the preference below decides); otherwise
    # resolution mints a new duplicate instead of using it.
    candidates = location_model.sudo().with_context(active_test=False).search(
        [
            ("location_id", "=", view_root.id),
            ("name", "in", list(QC_LOCATION_NAMES)),
            ("usage", "=", "internal"),
        ],
        order="id",
    )
    if candidates:
        # Stock-safe warehouse-field preference: the warehouse QC
        # field wins, unless it is empty while exactly one duplicate
        # same-name location holds all the quarantine stock (returning
        # the empty field location would hide that stock from every
        # group/gate/release path until the data dedupe moves it).
        preferred = location_model.browse()
        if "wh_qc_stock_loc_id" in warehouse._fields:
            field_location = warehouse.wh_qc_stock_loc_id
            if field_location in candidates:
                preferred = field_location
        if not preferred:
            return (candidates.filtered("active") or candidates)[:1]
        if len(candidates) == 1:
            return preferred
        quant_model = env["stock.quant"].sudo()

        def _has_stock(loc):
            return bool(
                quant_model.search(
                    [("location_id", "=", loc.id), ("quantity", ">", 0)],
                    limit=1,
                )
            )

        if not _has_stock(preferred):
            stocked = [
                loc for loc in candidates if loc != preferred and _has_stock(loc)
            ]
            if len(stocked) == 1:
                _logger.warning(
                    "Duplicate QC quarantine locations for warehouse %s: "
                    "field location %s is empty while %s holds the stock; "
                    "using the stocked location until data dedupe.",
                    warehouse.display_name,
                    preferred.id,
                    stocked[0].id,
                )
                return stocked[0]
        return preferred
    if not create:
        return location_model.browse()
    try:
        with env.cr.savepoint():
            return location_model.sudo().create(
                {
                    "name": QC_LOCATION_NAME,
                    "location_id": view_root.id,
                    "usage": "internal",
                    "company_id": warehouse.company_id.id,
                    "active": True,
                }
            )
    except Exception:
        # A concurrent create won the race (unique parent/name): the
        # rollback above keeps us usable, and the winner is the one
        # location every caller must share.
        return location_model.sudo().search(
            [
                ("location_id", "=", view_root.id),
                ("name", "in", list(QC_LOCATION_NAMES)),
                ("usage", "=", "internal"),
            ],
            order="id",
            limit=1,
        )
