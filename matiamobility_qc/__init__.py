# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia NCR: ISO 13485 nonconforming product control.

Opens NCR files from stock transfers / manufacturing orders / standalone,
segregates the quantity to the per-warehouse NCR location, and executes the
manager's decision (return, concession, scrap, vendor return, rework).
"""

import logging

from . import models
from . import wizards
from .models.ncr import ensure_ncr_sequence_ranges
from .ncr_location import resolve_ncr_location

_logger = logging.getLogger(__name__)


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
    ensure_qc_check_unique_index(env)


def ensure_qc_check_unique_index(env):
    """Guarantee one check per receipt line under concurrent clicks.

    The picking row lock alone did not serialize live RPC
    transactions (staging repro created duplicate drafts despite
    the lock), so a partial unique index backs the find-or-create:
    one row per (picking, product, coalesce(lot, 0)) for picking
    checks. MO checks (picking NULL) stay outside the partial
    index, so legitimate repeat MO checks are unaffected.
    Duplicate DRAFT rows from the pre-index race are removed first
    (lowest id wins); if pre-existing done duplicates ever block
    the index, the upgrade logs a warning and continues instead
    of failing.

    :param env: migration environment.
    """
    cr = env.cr
    cr.execute(
        """
        SELECT picking_id, product_id, COALESCE(lot_id, 0), MIN(id)
        FROM matiamobility_qc_check
        WHERE picking_id IS NOT NULL AND state = 'draft'
        GROUP BY picking_id, product_id, COALESCE(lot_id, 0)
        HAVING COUNT(*) > 1
        """
    )
    check_model = env["matiamobility.qc.check"].sudo()
    for picking_id, product_id, lot_key, keep_id in cr.fetchall():
        check_model.search(
            [
                ("picking_id", "=", picking_id),
                ("product_id", "=", product_id),
                ("lot_id", "=", lot_key or False),
                ("state", "=", "draft"),
                ("ncr_ids", "=", False),
                ("id", "!=", keep_id),
            ]
        ).unlink()
    try:
        with cr.savepoint():
            cr.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS
                    matiamobility_qc_check_picking_product_lot_uniq
                ON matiamobility_qc_check
                    (picking_id, product_id, (COALESCE(lot_id, 0)))
                WHERE picking_id IS NOT NULL
                """
            )
    except Exception:
        _logger.warning(
            "QC check partial unique index could not be created "
            "(pre-existing duplicates?); concurrent-click guard "
            "degrades to the row lock.",
            exc_info=True,
        )
