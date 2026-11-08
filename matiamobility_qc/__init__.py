# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia NCR: ISO 13485 nonconforming product control.

Opens NCR files from stock transfers / manufacturing orders / standalone,
segregates the quantity to the per-warehouse NCR location, and executes the
manager's disposition (return, concession, scrap, vendor return, rework).
"""

from . import models
from . import wizards


def ensure_ncr_locations(env):
    """Create the per-warehouse NCR location (child of stock) if missing.

    Warehouses are UI-created (no XMLIDs), so a pure-XML record cannot target
    them. This hook runs once per install/upgrade and is idempotent.

    :param env: migration environment.
    """
    warehouse_model = env["stock.warehouse"]
    location_model = env["stock.location"]
    for warehouse in warehouse_model.search([]):
        stock_loc = warehouse.lot_stock_id
        if not stock_loc:
            continue
        existing = location_model.search(
            [
                ("location_id", "=", stock_loc.id),
                ("name", "=", "NCR"),
                ("usage", "=", "internal"),
            ],
            limit=1,
        )
        if existing:
            continue
        location_model.create(
            {
                "name": "NCR",
                "location_id": stock_loc.id,
                "usage": "internal",
                "company_id": warehouse.company_id.id,
                "active": True,
            }
        )
