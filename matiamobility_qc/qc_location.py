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
    location = location_model.sudo().search(
        [
            ("location_id", "=", view_root.id),
            ("name", "in", list(QC_LOCATION_NAMES)),
            ("usage", "=", "internal"),
        ],
        limit=1,
    )
    if location:
        return location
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
            limit=1,
        )
