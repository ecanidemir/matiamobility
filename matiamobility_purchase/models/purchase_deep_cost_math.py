# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Pure helpers for the deep cost cascade (pp-05).

Odoo-free on purpose: every function here is deterministic arithmetic or
string handling, so it runs under plain ``python3`` without an Odoo
environment. The ORM layer (``purchase_deep_cost.py``) imports these and
adds currency/UoM rounding around them.
"""

#: Description tag prefix marking landed costs of this flow.
PP05_TAG_PREFIX = "pp-05:"

#: Description tag prefix of the receipt-only flow (pp-04); its booked
#: pools count toward the same receipt pool (two-way idempotency).
PP04_TAG_PREFIX = "pp-04:"


def fit_pool_to_floor(pool, total_value):
    """Fit a (possibly negative) pool above the zero floor.

    A reversal must not push the product's ``total_value`` below zero
    (plan §8.6 / §9.3): fit what fits, warn about the rest (the caller
    posts the warning; the unfitted part stays a P&L COGS effect).

    @param pool: desired delta (company currency, float).
    @param total_value: product's current total value (same currency).
    @return: (fitted_pool, capped) with ``capped`` True when clamped.
    """
    if pool < 0 and total_value + pool < 0:
        if total_value <= 0:
            return 0.0, True
        return -total_value, True
    return pool, False


def is_after_cutoff(move_date, move_id, since, cutoff_id):
    """Whether a move belongs to the post-cutoff side of a FIFO walk.

    Compares (date, id) pairs so same-second ties resolve by creation
    order: anything created at or before the cutoff move is old stock,
    anything after is new. ``cutoff_id`` None disables the id tie-break
    (plain date comparison).

    @param move_date: move ``date`` (datetime).
    @param move_id: move id (creation order).
    @param since: cutoff ``date`` (inclusive boundary).
    @param cutoff_id: cutoff move id, or None.
    @return: True when the move counts as post-cutoff.
    """
    if move_date < since:
        return False
    if cutoff_id is not None and move_date == since and move_id <= cutoff_id:
        return False
    return True


def pp05_tag(order_name, bill_names, target_names):
    """Build the structural ``description`` tag for this flow's LCs.

    @param order_name: PO name (e.g. ``P00042``).
    @param bill_names: bill names included in the pool.
    @param target_names: picking/MO names the LC targets.
    @return: tag string starting with ``pp-05:``.
    """
    return "pp-05:%s|bills:%s|targets:%s" % (
        order_name,
        ",".join(sorted(bill_names)),
        ",".join(sorted(target_names)),
    )


def is_flow_tag(description):
    """Whether a description tag belongs to the pp-04/pp-05 pool family.

    Both prefixes count: the receipt pool is shared, so either flow's
    booked lines reduce the other's delta (two-way idempotency).

    @param description: LC ``description`` text (may be falsy).
    @return: True for ``pp-04:`` / ``pp-05:`` tags.
    """
    if not description:
        return False
    return description.startswith((PP04_TAG_PREFIX, PP05_TAG_PREFIX))


def parse_tag_order(description):
    """Extract the order name from a flow tag (``pp-05:PO|...``).

    @param description: LC ``description`` text.
    @return: order name or "" when not a flow tag.
    """
    if not is_flow_tag(description):
        return ""
    head = description.split("|", 1)[0]
    return head.split(":", 1)[1] if ":" in head else ""
