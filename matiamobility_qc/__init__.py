# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia NCR: ISO 13485 nonconforming product control.

Opens NCR files from stock transfers / manufacturing orders / standalone,
segregates the quantity to the per-warehouse NCR location, and executes the
manager's disposition (return, concession, scrap, vendor return, rework).
"""

from . import models
from . import wizards
from .models.ncr import ensure_ncr_sequence_ranges
from .ncr_location import resolve_ncr_location


def ensure_ncr_locations(env):
    """Create the per-warehouse NCR location (child of the view root) if missing.

    15 mirror: ``WHTR/NCR Alani`` / ``WHUS/NCR Storage`` directly under the
    warehouse root (NOT under ``Stock``). Warehouses are UI-created (no
    XMLIDs), so a pure-XML record cannot target them. This hook runs once per
    install/upgrade and is idempotent; a legacy ``Stock/NCR`` is moved in
    place instead of duplicated.

    :param env: migration environment.
    """
    warehouse_model = env["stock.warehouse"]
    for warehouse in warehouse_model.search([]):
        if not warehouse.view_location_id:
            continue
        resolve_ncr_location(env, warehouse, create=True)


def ensure_ncr_setup(env):
    """Install/upgrade setup: NCR locations + warehouse sequence ranges.

    Both steps are idempotent; sequence ranges are creation-only so
    upgrades never rewind a consumed counter.

    :param env: migration environment.
    """
    ensure_ncr_locations(env)
    ensure_ncr_sequence_ranges(env)
