# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Per-warehouse NCR location naming + resolution (Odoo 15 mirror).

Odoo 15 layout (verified): the NCR area is a direct child of the warehouse
view root with the 15 name (``WHTR/NCR Alani``, ``WHUS/NCR Storage``), NOT a
child of ``Stock``. Both the install hook and the wizard resolve through
:func:`resolve_ncr_location` so runtime never recreates a legacy duplicate.

:param warehouse: ``stock.warehouse`` record (single).
:param create: when True, create the location if neither new-style nor
    legacy is found.
:return: ``stock.location`` record (new-style, moved in place if legacy).
"""

NCR_LOCATION_NAMES = {
    "WHTR": "NCR Alan\u0131",
    "WHUS": "NCR Storage",
}
"""Map of warehouse code to the Odoo 15 NCR location name."""

DEFAULT_NCR_LOCATION_NAME = "NCR"
"""Fallback name for warehouses without a mapped 15 name."""

KNOWN_NCR_LOCATION_NAMES = sorted(
    set(NCR_LOCATION_NAMES.values()) | {DEFAULT_NCR_LOCATION_NAME}
)
"""Names ever used for an NCR location (new-style + legacy)."""


def ncr_location_name(warehouse):
    """Return the 15-mirror NCR location name for a warehouse.

    :param warehouse: ``stock.warehouse`` record (single).
    :return: mapped 15 name, or ``DEFAULT_NCR_LOCATION_NAME``.
    """
    return NCR_LOCATION_NAMES.get(warehouse.code or "", DEFAULT_NCR_LOCATION_NAME)


def resolve_ncr_location(env, warehouse, create=True):
    """Find (or create) the warehouse NCR location under the view root.

    New-style: internal child of ``warehouse.view_location_id`` with a known
    NCR name. Legacy (pre-move ``Stock/NCR``): moved in place (parent +
    name rewritten to the 15 mirror) instead of duplicating, so existing
    NCRs keep pointing at the same record id.

    :param env: Odoo environment.
    :param warehouse: ``stock.warehouse`` record (single).
    :param create: when True, create the location if none is found.
    :return: ``stock.location`` record (may be empty when not found and
        ``create`` is False).
    """
    location_model = env["stock.location"]
    view_root = warehouse.view_location_id
    expected = ncr_location_name(warehouse)
    ncr_location = location_model.search(
        [
            ("location_id", "=", view_root.id),
            ("name", "in", KNOWN_NCR_LOCATION_NAMES),
            ("usage", "=", "internal"),
        ],
        limit=1,
    )
    if ncr_location:
        if ncr_location.name != expected:
            ncr_location.write({"name": expected})
        return ncr_location
    stock_loc = warehouse.lot_stock_id
    legacy = location_model.search(
        [
            ("location_id", "=", stock_loc.id),
            ("name", "in", KNOWN_NCR_LOCATION_NAMES),
            ("usage", "=", "internal"),
        ],
        limit=1,
    )
    if legacy:
        legacy.write({"name": expected, "location_id": view_root.id})
        return legacy
    if not create:
        return location_model.browse()
    return location_model.create(
        {
            "name": expected,
            "location_id": view_root.id,
            "usage": "internal",
            "company_id": warehouse.company_id.id,
            "active": True,
        }
    )
