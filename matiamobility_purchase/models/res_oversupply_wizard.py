# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Grow PO + subcontract MO when a RES sends more than demanded.

A RES (internal Stock -> Subcontracting) move may carry a larger done
quantity than its demand (e.g. stock has 82 while the need is 76). The
extra would otherwise sit unseen at the subcontractor location: the
per-PO gap computation only looks at shortages. This wizard turns the
confirmed extra into finished units instead: the PO line and the
subcontract MO grow together, the receipt move syncs through the
standard PO write, and every step is noted in the chatter.

Scope (v2): single-component subcontract BOMs plus balanced
multi-component BOMs. The move's production group resolves the exact
PO line first, so lines sharing one component no longer block each
other; genuinely ambiguous matches are still blocked with a reason
instead of guessing. Partially received lines may still grow: the
single open (confirmed/progress) subcontract MO behind the line is
scaled, while closed MO links of a backorder chain are ignored. A multi-component
group only grows when every BOM component is over-supplied in the same
picking with the same finished delta (e.g. 1x/2x BOM with +1/+2
extra); otherwise it is blocked as unbalanced. Non-unit extras (e.g.
mm) never grow: they travel as allowance, noted in chatter,
validation continues.
"""

import logging
import math
from collections import defaultdict

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .common import conversion_block_reason, find_bom

_logger = logging.getLogger(__name__)


def _resolve_order(env, move, picking):
    """Follow the record chain from a RES move to its purchase order.

    Primary path is per move: production group -> subcontract MO ->
    its origin (the IN receipt picking name) -> that picking's origin
    (the PO name) -> the purchase order. No origin-string parsing, so
    merged (comma-joined) picking origins resolve line by line.
    Group-less moves fall back to the picking origin only when it
    names a single PO (e.g. RES sent for a draft order with no MO yet).

    @param env: Odoo environment.
    @param move: ``stock.move`` record (single).
    @param picking: ``stock.picking`` record (single).
    @return: ``purchase.order`` record (maybe empty).
    """
    Order = env["purchase.order"]
    company = picking.company_id
    group = move.production_group_id
    if group:
        mos = env["mrp.production"].search(
            [
                ("production_group_id", "=", group.id),
                ("company_id", "=", company.id),
            ]
        )
        for mo in mos:
            if not mo.origin:
                continue
            in_pick = env["stock.picking"].search(
                [
                    ("name", "=", mo.origin),
                    ("picking_type_id.code", "=", "incoming"),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if not in_pick or not in_pick.origin:
                continue
            order = Order.search(
                [
                    ("name", "=", in_pick.origin),
                    ("company_id", "=", company.id),
                ],
                limit=1,
            )
            if order:
                return order
    if picking.origin and "," not in picking.origin:
        return Order.search(
            [
                ("name", "=", picking.origin),
                ("company_id", "=", company.id),
            ],
            limit=1,
        )
    return Order


def _open_subcontract_mo(po_line):
    """Pick the single open subcontract MO behind a PO line, if any.

    A received line may sit behind several MOs (backorder chain: done
    MOs plus one still open), so counting every linked MO misreports
    closed chains as missing. Only MOs in state confirmed/progress
    count as open; done/cancelled links are ignored.

    @param po_line: ``purchase.order.line`` record (single).
    @return: ``(mo, None)`` with the single open ``mrp.production``
        when exactly one exists, else ``(False, reason)`` where reason
        is a translated message ready for ``UserError``.
    """
    mos = (
        po_line.move_ids.filtered(lambda m: m.is_subcontract)
        .move_orig_ids.production_id
    )
    open_mos = mos.filtered(lambda m: m.state in ("confirmed", "progress"))
    if len(open_mos) == 1:
        return open_mos, None
    product_name = po_line.product_id.display_name
    if not open_mos:
        return False, po_line.env._(
            "No open subcontract MO for %s (order line fully received / "
            "MOs closed); resolve manually."
        ) % product_name
    return False, po_line.env._(
        "%s matches multiple open subcontract MOs; resolve manually."
    ) % product_name


def _resolve_line(env, move, order, comp):
    """Find the single PO line a RES move belongs to, if unambiguous.

    Preferred path is the record chain, not a component scan: the
    move's production group -> the subcontract MO(s) -> the PO line
    whose subcontract receipt moves originate from that MO. This stays
    exact when several lines share one component (e.g. two bend
    variants of one laser part) and ignores dead audit lines left by
    PO transfers. Works for single and multi-component BOMs: the line
    matches when the component is one of the BOM lines. Returns
    (line, bom, bline) or None to fall back to the BOM scan.

    @param env: Odoo environment.
    @param move: ``stock.move`` RES move (single).
    @param order: ``purchase.order`` resolved for the move (single).
    @param comp: ``product.product`` component (single).
    @return: tuple (line, bom, bline) or None.
    """
    group = move.production_group_id
    if not group:
        return None
    mos = env["mrp.production"].search(
        [
            ("production_group_id", "=", group.id),
            ("company_id", "=", order.company_id.id),
        ]
    )
    if not mos:
        return None
    found = []
    for line in order.order_line.filtered(
        lambda l: not l.display_type and l.product_id
    ):
        line_mos = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        )
        if any(mo.id in mos.ids for mo in line_mos):
            found.append(line)
    if len(found) != 1:
        return None
    line = found[0]
    if line.product_uom_id.compare(line.product_qty, 0.0) <= 0:
        return None
    if line.move_ids and not any(
        m.state != "cancel" for m in line.move_ids
    ):
        return None
    bom = find_bom(env, line.product_id, "subcontract", order.company_id)
    if not bom:
        return None
    bline = next(
        (l for l in bom.bom_line_ids if l.product_id.id == comp.id), False
    )
    if not bline:
        return None
    return (line, bom, bline)


def _common_delta(pairs):
    """Return the shared finished delta for balanced multi-component extra.

    Each pair holds (extra_in_finished_uom, per_unit). Returns the common
    integer delta when every component yields the same delta >= 1,
    0 when every component is below one finished unit (buffer, no growth),
    or None when components disagree or a quantity is invalid (unbalanced).

    @param pairs: list of (extra_finished, per_unit) float tuples.
    @return: int delta, 0 for buffer, or None for unbalanced.
    """
    deltas = []
    for extra_finished, per_unit in pairs:
        if per_unit is None or per_unit <= 0:
            return None
        if extra_finished is None or extra_finished < 0:
            return None
        deltas.append(math.floor(extra_finished / per_unit + 1e-9))
    if not deltas:
        return None
    if max(deltas) < 1:
        return 0
    if min(deltas) < 1 or len(set(deltas)) != 1:
        return None
    return deltas[0]


def _collect_oversupply(env, picking):
    """Find over-supplied components on a RES picking.

    Only internal -> internal pickings with an origin are considered.
    The purchase order is resolved per move through the record chain,
    so multi-source (merged-origin) transfers work line by line.

    @param picking: ``stock.picking`` record (single).
    @return: tuple (candidates, blocks) where candidates hold the growth
        plan per component and blocks hold human reasons for lines that
        cannot be auto-grown.
    """
    candidates = []
    blocks = []
    if picking.picking_type_id.code != "internal":
        return candidates, blocks
    if picking.location_id.usage != "internal":
        return candidates, blocks
    if picking.location_dest_id.usage != "internal":
        return candidates, blocks
    if not picking.origin:
        return candidates, blocks
    overs = []
    for move in picking.move_ids.filtered(
        lambda m: m.state not in ("done", "cancel") and m.product_id
    ):
        done = move.quantity or 0.0
        if move.product_uom.compare(done, 0.0) <= 0:
            continue
        demand_c = move.product_uom._compute_quantity(
            move.product_uom_qty, move.product_id.uom_id, rounding_method="HALF-UP"
        )
        done_c = move.product_uom._compute_quantity(
            done, move.product_id.uom_id, rounding_method="HALF-UP"
        )
        if move.product_id.uom_id.compare(done_c, demand_c) <= 0:
            continue
        extra_c = done_c - demand_c
        comp = move.product_id
        order = _resolve_order(env, move, picking)
        if not order:
            blocks.append(
                env._(
                    "%s: purchase order not found; "
                    "resolve over-supply manually."
                )
                % comp.display_name
            )
            continue
        lines = order.order_line.filtered(
            lambda l: not l.display_type and l.product_id
        )
        precise = _resolve_line(env, move, order, comp)
        if precise:
            matches = [precise]
        else:
            matches = []
            for line in lines:
                if line.product_uom_id.compare(line.product_qty, 0.0) <= 0:
                    continue
                if line.move_ids and not any(
                    m.state != "cancel" for m in line.move_ids
                ):
                    continue
                bom = find_bom(env, line.product_id, "subcontract", order.company_id)
                if not bom:
                    continue
                bline = next(
                    (
                        bl
                        for bl in bom.bom_line_ids
                        if bl.product_id.id == comp.id
                    ),
                    False,
                )
                if not bline:
                    continue
                matches.append((line, bom, bline))
        if not matches:
            blocks.append(
                env._(
                    "%s: no matching subcontract BOM found; "
                    "over-supply cannot be converted."
                )
                % comp.display_name
            )
            continue
        if len(matches) > 1:
            blocks.append(
                env._(
                    "%s: matches %s lines on %s; resolve manually."
                )
                % (comp.display_name, len(matches), order.name)
            )
            continue
        line, bom, bline = matches[0]
        overs.append(
            {
                "component": comp,
                "move": move,
                "order": order,
                "po_line": line,
                "bom": bom,
                "bline": bline,
                "demand_c": demand_c,
                "done_c": done_c,
                "extra_c": extra_c,
            }
        )
    groups = {}
    for item in overs:
        group_id = item["move"].production_group_id.id or 0
        key = (item["order"].id, item["po_line"].id, group_id)
        groups.setdefault(key, []).append(item)
    unit_uom = env.ref("uom.product_uom_unit", raise_if_not_found=False)
    for _key, items in groups.items():
        line = items[0]["po_line"]
        order = items[0]["order"]
        bom = items[0]["bom"]
        if any(it["bom"].id != bom.id for it in items):
            for it in items:
                blocks.append(
                    env._("%s: matches %s lines on %s; resolve manually.")
                    % (
                        it["component"].display_name,
                        len(items),
                        order.name,
                    )
                )
            continue
        if len(bom.bom_line_ids) <= 1:
            it = items[0]
            comp = it["component"]
            extra_c = it["extra_c"]
            # Growth is Units-only. Non-unit extras (e.g. mm cutting
            # allowance) travel as allowance instead: no PO/MO change, the
            # wizard only notes them and validation continues.
            if (
                not unit_uom
                or comp.uom_id.id != unit_uom.id
                or line.product_id.uom_id.id != unit_uom.id
            ):
                candidates.append(
                    {
                        "component": comp,
                        "move": it["move"],
                        "order": order,
                        "demand_c": it["demand_c"],
                        "done_c": it["done_c"],
                        "extra_c": extra_c,
                        "allowance": True,
                    }
                )
                continue
            blocked_reason = conversion_block_reason(
                order.company_id, line.product_id
            )
            if blocked_reason:
                blocks.append(
                    env._("%s: %s") % (comp.display_name, blocked_reason)
                )
                continue
            bline = it["bline"]
            per_unit = bline.product_uom_id._compute_quantity(
                bline.product_qty,
                line.product_id.uom_id,
                rounding_method="HALF-UP",
            )
            if line.product_id.uom_id.compare(per_unit, 0.0) <= 0:
                blocks.append(
                    env._("%s: BOM quantity is zero.") % comp.display_name
                )
                continue
            extra_in_finished_uom = comp.uom_id._compute_quantity(
                extra_c, line.product_id.uom_id, rounding_method="HALF-UP"
            )
            delta = math.floor(extra_in_finished_uom / per_unit + 1e-9)
            if delta < 1:
                continue
            delta_finished = line.product_id.uom_id._compute_quantity(
                delta * per_unit, line.product_uom_id, rounding_method="HALF-UP"
            )
            candidates.append(
                {
                    "component": comp,
                    "move": it["move"],
                    "order": order,
                    "po_line": line,
                    "bom": bom,
                    "demand_c": it["demand_c"],
                    "done_c": it["done_c"],
                    "extra_c": extra_c,
                    "delta_finished": delta_finished,
                    "allowance": False,
                }
            )
            continue
        by_component = {it["component"].id: it for it in items}
        missing = [
            bl
            for bl in bom.bom_line_ids
            if bl.product_id.id not in by_component
        ]
        if missing:
            names = ", ".join(it["component"].display_name for it in items)
            blocks.append(
                env._(
                    "%(comps)s: unbalanced over-supply for %(finished)s "
                    "on %(order)s; send all components proportionally."
                )
                % {
                    "comps": names,
                    "finished": line.product_id.display_name,
                    "order": order.name,
                }
            )
            continue
        if (
            not unit_uom
            or line.product_id.uom_id.id != unit_uom.id
            or any(
                it["component"].uom_id.id != unit_uom.id for it in items
            )
        ):
            for it in items:
                candidates.append(
                    {
                        "component": it["component"],
                        "move": it["move"],
                        "order": order,
                        "demand_c": it["demand_c"],
                        "done_c": it["done_c"],
                        "extra_c": it["extra_c"],
                        "allowance": True,
                    }
                )
            continue
        blocked_reason = conversion_block_reason(
            order.company_id, line.product_id
        )
        if blocked_reason:
            blocks.append(
                env._("%s: %s") % (line.product_id.display_name, blocked_reason)
            )
            continue
        pairs = []
        zero_bom = False
        for bl in bom.bom_line_ids:
            it = by_component[bl.product_id.id]
            per_unit = bl.product_uom_id._compute_quantity(
                bl.product_qty,
                line.product_id.uom_id,
                rounding_method="HALF-UP",
            )
            if line.product_id.uom_id.compare(per_unit, 0.0) <= 0:
                zero_bom = True
                break
            extra_finished = it["component"].uom_id._compute_quantity(
                it["extra_c"], line.product_id.uom_id, rounding_method="HALF-UP"
            )
            pairs.append((extra_finished, per_unit))
        if zero_bom:
            blocks.append(
                env._("%s: BOM quantity is zero.")
                % line.product_id.display_name
            )
            continue
        delta = _common_delta(pairs)
        if delta == 0:
            continue
        if delta is None:
            names = ", ".join(it["component"].display_name for it in items)
            blocks.append(
                env._(
                    "%(comps)s: unbalanced over-supply for %(finished)s "
                    "on %(order)s; send all components proportionally."
                )
                % {
                    "comps": names,
                    "finished": line.product_id.display_name,
                    "order": order.name,
                }
            )
            continue
        first_per_unit = bom.bom_line_ids[0].product_uom_id._compute_quantity(
            bom.bom_line_ids[0].product_qty,
            line.product_id.uom_id,
            rounding_method="HALF-UP",
        )
        delta_finished = line.product_id.uom_id._compute_quantity(
            delta * first_per_unit,
            line.product_uom_id,
            rounding_method="HALF-UP",
        )
        # NOTE: finished-UoM delta uses the first BOM line's per-unit
        # quantity; all lines share the same finished UoM, and balanced
        # groups imply the same finished count from every component.
        for it in items:
            candidates.append(
                {
                    "component": it["component"],
                    "move": it["move"],
                    "order": order,
                    "po_line": line,
                    "bom": bom,
                    "demand_c": it["demand_c"],
                    "done_c": it["done_c"],
                    "extra_c": it["extra_c"],
                    "delta_finished": delta_finished,
                    "allowance": False,
                }
            )
    return candidates, blocks


def _resolve_receipt_line(env, move, picking, finished):
    """Resolve (order, po_line) for a receipt move, if unambiguous.

    Preferred path is the purchase line stamped on the move; otherwise
    the picking origin names a single purchase order whose only line for
    the product wins. Anything ambiguous resolves empty (fail open).

    @param env: Odoo environment.
    @param move: ``stock.move`` receipt move (single).
    @param picking: ``stock.picking`` record (single).
    @param finished: ``product.product`` received (single).
    @return: tuple (order, line) or (empty, empty).
    """
    line = False
    if "purchase_line_id" in move._fields:
        line = move.purchase_line_id
    order = line.order_id if line else False
    if line and order:
        return (order, line)
    if picking.origin and "," not in picking.origin:
        order = env["purchase.order"].search(
            [
                ("name", "=", picking.origin),
                ("company_id", "=", picking.company_id.id),
            ],
            limit=1,
        )
        if order:
            cands = order.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id.id == finished.id
            )
            if len(cands) == 1:
                return (order, cands[0])
    return (env["purchase.order"].browse(), env["purchase.order.line"].browse())


def _collect_receipt_shortfalls(env, picking):
    """Find subcontract receipt lines blocked by unsent components.

    Only incoming pickings are considered. Each open receipt move of a
    finished product with a subcontract BOM needs its bill of materials
    covered by components already sent to the subcontractor (RES done
    net of returns, scoped to the same purchase line and production
    group when known). Moves that cannot be attributed (no purchase
    line, no subcontract BOM, no subcontract MO, subcontractor-owned
    material, non-storable/service) are skipped, never blocked, so
    unusual flows fail open instead of raising false blocks. Done=0
    moves are skipped so partial receipts validate: only the quantity
    actually being received (plus earlier done receipts of the same
    PO line) is checked against sent components; untouched lines move
    to the backorder instead of blocking the picking.

    @param env: Odoo environment.
    @param picking: ``stock.picking`` record (single).
    @return: list of human reason strings (empty when receivable).
    """
    shortfalls = []
    if picking.picking_type_id.code != "incoming":
        return shortfalls
    if picking.state in ("done", "cancel"):
        return shortfalls
    sent_cache = {}
    vendor_cache = {}

    def _vendor_stock(order, comp):
        """On-hand components at the company's subcontracting location.

        Pool stock sent under other chains counts as coverage (fail-open
        only): it never creates a block, it only excuses one. Quantities
        follow the same convention as the inventory negative block
        (quantities read in the product UoM).

        @param order: ``purchase.order`` record (single).
        @param comp: ``product.product`` component (single).
        @return: on-hand quantity (float, never negative).
        """
        key = (order.company_id.id, comp.id)
        if key in vendor_cache:
            return vendor_cache[key]
        qty = 0.0
        if "subcontracting_location_id" in env["res.company"]._fields:
            sub_loc = order.company_id.subcontracting_location_id
            if sub_loc:
                for quant in env["stock.quant"].sudo().search(
                    [
                        ("product_id", "=", comp.id),
                        ("location_id", "child_of", sub_loc.id),
                    ]
                ):
                    qty += quant.quantity or 0.0
        vendor_cache[key] = max(qty, 0.0)
        return vendor_cache[key]

    def _sent_net(order, line, group, comp_ids):
        """RES done net of returns for components, cached per chain.

        @param order: ``purchase.order`` record (single).
        @param line: ``purchase.order.line`` record (single).
        @param group: ``stock.production.group`` record (maybe empty).
        @param comp_ids: component product ids to count.
        @return: dict {product_id: net qty in product UoM}.
        """
        key = (order.id, line.id, group.id if group else 0)
        if key in sent_cache:
            return sent_cache[key]
        # Origin matching covers Odoo's merged origins ("PO,MO" on shared
        # pickings): the PO name may sit at the start, end, or middle.
        # This is deliberately broader than the shortage computation in
        # purchase_order.py so a shared RES is never missed here.
        res_pickings = env["stock.picking"].search(
            [
                "|",
                "|",
                "|",
                ("origin", "=", order.name),
                ("origin", "=like", order.name + ",%"),
                ("origin", "=like", "%," + order.name),
                ("origin", "=like", "%," + order.name + ",%"),
                ("company_id", "=", order.company_id.id),
            ]
        ).filtered(
            lambda p: p.picking_type_id.code == "internal"
            and p.location_id.usage == "internal"
            and p.location_dest_id.usage == "internal"
        )
        res_moves = res_pickings.move_ids.filtered(
            lambda m: m.state == "done" and m.product_id.id in comp_ids
        )
        if group:
            res_moves = res_moves.filtered(
                lambda m: m.production_group_id.id == group.id
            )
        net = defaultdict(float)
        for move in res_moves:
            try:
                qty = move.product_uom._compute_quantity(
                    move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                qty = move.quantity
            net[move.product_id.id] += qty
        ret_moves = (
            env["stock.move"].search(
                [("origin_returned_move_id", "in", res_moves.ids)]
            )
            if res_moves
            else env["stock.move"].browse()
        )
        for move in ret_moves.filtered(lambda m: m.state == "done"):
            try:
                qty = move.product_uom._compute_quantity(
                    move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                qty = move.quantity
            net[move.product_id.id] -= qty
        sent_cache[key] = net
        return net

    strict_chain = (
        env["ir.config_parameter"]
        .sudo()
        .get_param("matiamobility_purchase.subcontract_strict_chain", "0")
        == "1"
    )

    def _note_unattributed(move, reason):
        """Log (and in strict mode block) an unattributed subcontract move."""
        if not move.is_subcontract:
            return
        _logger.warning(
            "Subcontract receipt gate could not verify %s (%s): %s",
            picking.name,
            move.product_id.display_name,
            reason,
        )
        if strict_chain:
            shortfalls.append(
                env._(
                    "%(picking)s receipt of %(finished)s could not verify "
                    "subcontract components: %(reason)s",
                    picking=picking.name,
                    finished=move.product_id.display_name,
                    reason=reason,
                )
            )

    for move in picking.move_ids.filtered(
        lambda m: m.state not in ("done", "cancel") and m.product_id
    ):
        finished = move.product_id
        if finished.type in ("service", "combo"):
            continue
        if "is_storable" in move._fields and not move.is_storable:
            continue
        order, line = _resolve_receipt_line(env, move, picking, finished)
        if not line or not order:
            _note_unattributed(move, env._("purchase order line not found."))
            continue
        bom = find_bom(env, line.product_id, "subcontract", order.company_id)
        if not bom:
            _note_unattributed(move, env._("active subcontract BOM not found."))
            continue
        sub_mos = (
            line.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        )
        if not sub_mos:
            _note_unattributed(move, env._("linked subcontract MO not found."))
            continue
        if not any(mo.move_raw_ids for mo in sub_mos):
            _note_unattributed(
                move, env._("subcontract MO has no component moves.")
            )
            continue
        # Prefer the move's own subcontract chain: a line may carry
        # several MOs (splits, growth), and the RES net must come from
        # the group that fed this receipt. Fall back to the line's
        # first MO when the chain is missing or ambiguous.
        move_groups = move.move_orig_ids.production_id.mapped(
            "production_group_id"
        )
        if len(move_groups) == 1:
            group = move_groups
        else:
            group = sub_mos[:1].production_group_id
        # Partial receipts: only the quantity actually being received
        # counts. Done=0 lines are skipped (they move to the backorder),
        # never checked against their demand.
        done_qty = move.quantity or 0.0
        if move.product_uom.compare(done_qty, 0.0) <= 0:
            continue
        try:
            current = move.product_uom._compute_quantity(
                done_qty, finished.uom_id, rounding_method="HALF-UP"
            )
        except Exception:
            current = done_qty
        received = 0.0
        in_done = line.move_ids.filtered(
            lambda m: m.state == "done"
            and m.location_dest_id.usage == "internal"
        )
        for in_move in in_done:
            try:
                received += in_move.product_uom._compute_quantity(
                    in_move.quantity, finished.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                received += in_move.quantity
        in_returns = (
            env["stock.move"].search(
                [("origin_returned_move_id", "in", in_done.ids)]
            )
            if in_done
            else env["stock.move"].browse()
        )
        for in_move in in_returns.filtered(lambda m: m.state == "done"):
            try:
                received -= in_move.product_uom._compute_quantity(
                    in_move.quantity, finished.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                received -= in_move.quantity
        total_finished = received + current
        if finished.uom_id.compare(total_finished, 0.0) <= 0:
            continue
        comp_ids = set(bom.bom_line_ids.product_id.ids)
        sent_net = _sent_net(order, line, group, comp_ids)
        for bline in bom.bom_line_ids:
            comp = bline.product_id
            if not comp:
                continue
            try:
                need = bline.product_uom_id._compute_quantity(
                    bline.product_qty * total_finished,
                    comp.uom_id,
                    rounding_method="HALF-UP",
                )
            except Exception:
                need = bline.product_qty * total_finished
            sent = sent_net.get(comp.id, 0.0)
            vendor = _vendor_stock(order, comp)
            # Avoid double-counting unconsumed RES components that are
            # counted both in ``sent`` (done RES moves) and in ``vendor``
            # (on-hand quant at the subcontracting location). Only pool
            # stock beyond this chain's unconsumed sent quantity counts
            # as extra coverage.
            try:
                received_need = bline.product_uom_id._compute_quantity(
                    bline.product_qty * received,
                    comp.uom_id,
                    rounding_method="HALF-UP",
                )
            except Exception:
                received_need = bline.product_qty * received
            unconsumed_sent = max(0.0, sent - received_need)
            pool_extra = max(0.0, vendor - unconsumed_sent)
            covered = sent + pool_extra
            if comp.uom_id.compare(need - covered, 0.0) > 0:
                shortfalls.append(
                    env._(
                        "%(picking)s receipt of %(finished)s exceeds available "
                        "components: %(comp)s sent %(sent)g + %(pool)g extra at "
                        "subcontractor of %(need)g %(uom)s required; send the "
                        "missing components (RES) first."
                    )
                    % {
                        "picking": picking.name,
                        "finished": finished.display_name,
                        "comp": comp.display_name,
                        "sent": sent,
                        "pool": pool_extra,
                        "need": need,
                        "uom": comp.uom_id.name,
                    }
                )
    return shortfalls


class ResOversupplyWizardLine(models.TransientModel):
    """One over-supplied component and its PO/MO growth plan."""

    _name = "matiamobility.res.oversupply.wizard.line"
    _description = "RES Over-Supply Growth Line"

    wizard_id = fields.Many2one(
        "matiamobility.res.oversupply.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    component_id = fields.Many2one(
        "product.product", string="Component", required=True, readonly=True
    )
    finished_id = fields.Many2one(
        "product.product",
        string="Finished Product",
        readonly=True,
    )
    po_line_id = fields.Many2one(
        "purchase.order.line", string="PO Line", readonly=True
    )
    order_id = fields.Many2one(
        "purchase.order", string="Purchase Order", readonly=True
    )
    is_allowance = fields.Boolean(string="Allowance Only", readonly=True)
    mo_id = fields.Many2one("mrp.production", string="Subcontract MO", readonly=True)
    demand_qty = fields.Float(string="Demanded", readonly=True)
    demand_uom = fields.Char(string="Demand UoM", readonly=True)
    sending_qty = fields.Float(string="Sending", readonly=True)
    extra_qty = fields.Float(string="Extra", readonly=True)
    delta_qty = fields.Float(string="Extra Finished", readonly=True)
    new_po_qty = fields.Float(string="New PO Qty", readonly=True)
    new_mo_qty = fields.Float(string="New MO Qty", readonly=True)
    amount_delta = fields.Float(string="Cost Impact", readonly=True)


class ResOversupplyWizard(models.TransientModel):
    """Confirm RES over-supply (growth for Units, allowance otherwise)."""

    _name = "matiamobility.res.oversupply.wizard"
    _description = "RES Over-Supply Confirmation"

    picking_id = fields.Many2one(
        "stock.picking", string="Transfer", required=True, ondelete="cascade"
    )
    line_ids = fields.One2many(
        "matiamobility.res.oversupply.wizard.line",
        "wizard_id",
        string="Over-Supplied Components",
    )

    def action_confirm(self):
        """Note allowances, grow PO lines + subcontract MOs, resume validation.

        Allowance lines (non-unit extras) only get a chatter note: PO and
        MO stay untouched and the extra stays at the subcontractor.
        Growth lines (Units extras) grow the PO line and the subcontract
        MO as before. All guards are re-checked here so a stale wizard
        cannot apply a half-valid plan. Draft POs grow the line only (the
        MO is created at confirm); confirmed POs grow the line (receipt
        syncs through the standard write) and the MO (standard
        quantity-change flow).

        @return: the picking validation result after noting/growth.
        """
        self.ensure_one()
        picking = self.picking_id
        if picking.state in ("done", "cancel"):
            raise UserError(self.env._("Transfer %s is already closed.") % picking.name)
        user = self.env.user.display_name
        allowance_details = []
        grown = {}
        for wiz_line in self.line_ids.filtered("is_allowance"):
            allowance_details.append(
                self.env._(
                    "%(comp)s demand %(dem)g, sent %(sent)g (+%(extra)g) "
                    "for %(po)s."
                )
                % {
                    "comp": wiz_line.component_id.display_name,
                    "dem": wiz_line.demand_qty,
                    "sent": wiz_line.sending_qty,
                    "extra": wiz_line.extra_qty,
                    "po": wiz_line.order_id.display_name,
                }
            )
        for wiz_line in self.line_ids.filtered(lambda l: not l.is_allowance):
            line = wiz_line.po_line_id
            order = line.order_id
            if order.state not in ("draft", "purchase"):
                raise UserError(
                    self.env._("PO %s is no longer editable (state: %s).")
                    % (order.name, order.state)
                )
            mo = wiz_line.mo_id
            if order.state == "purchase":
                mo, reason = _open_subcontract_mo(line)
                if reason:
                    raise UserError(reason)
                if mo.state not in ("confirmed", "progress"):
                    raise UserError(
                        self.env._("Subcontract MO %s is no longer open (state: %s).")
                        % (mo.name, mo.state)
                    )
                if (
                    float_compare(
                        mo.qty_produced,
                        0.0,
                        precision_rounding=mo.product_uom_id.rounding,
                    )
                    > 0
                ):
                    raise UserError(
                        self.env._("Subcontract MO %s already produced; handle it manually.")
                        % mo.name
                    )
            new_po = wiz_line.new_po_qty
            if line.id in grown:
                if line.product_uom_id.compare(new_po, grown[line.id]) != 0:
                    raise UserError(
                        self.env._("Conflicting growth plan for %s.")
                        % line.product_id.display_name
                    )
                continue
            if line.product_uom_id.compare(new_po, line.product_qty) <= 0:
                raise UserError(
                    self.env._("Nothing to grow for %s.") % line.product_id.display_name
                )
            old_po = line.product_qty
            old_mo = mo.product_qty if mo else 0.0
            line.write({"product_qty": new_po})
            grown[line.id] = new_po
            order.message_post(
                body=self.env._(
                    "Over-supply from %(picking)s approved by %(user)s: "
                    "%(comp)s demand %(dem)g, sent %(sent)g (+%(extra)g). "
                    "%(finished)s PO line %(old)g -> %(new)g "
                    "(+%(delta)g @ %(price)g %(curr)s)."
                )
                % {
                    "picking": picking.name,
                    "user": user,
                    "comp": wiz_line.component_id.display_name,
                    "dem": wiz_line.demand_qty,
                    "sent": wiz_line.sending_qty,
                    "extra": wiz_line.extra_qty,
                    "finished": wiz_line.finished_id.display_name,
                    "old": old_po,
                    "new": new_po,
                    "delta": wiz_line.delta_qty,
                    "price": line.price_unit,
                    "curr": order.currency_id.display_name,
                }
            )
            if mo:
                # The standard PO write above already syncs open
                # subcontract MOs; only apply the quantity-change flow if
                # the MO is still short of the target. The target grows
                # from the MO found now (old_mo) by this line's delta:
                # a stale wizard may carry quantities computed from a
                # since-closed predecessor MO, and applying its absolute
                # new_mo_qty would overshoot the successor MO by the
                # already received quantity. In the normal flow both
                # values coincide.
                target_mo = old_mo + line.product_id.uom_id._compute_quantity(
                    wiz_line.delta_qty,
                    mo.product_uom_id,
                    rounding_method="HALF-UP",
                )
                if mo.product_uom_id.compare(target_mo, mo.product_qty) > 0:
                    self.env["change.production.qty"].create(
                        {"mo_id": mo.id, "product_qty": target_mo}
                    ).change_prod_qty()
                mo.message_post(
                    body=self.env._(
                        "Quantity grown %(old)g -> %(new)g (+%(delta)g) from "
                        "RES %(picking)s over-supply of %(comp)s "
                        "(demand %(dem)g, sent %(sent)g). "
                        "PO %(po)s updated. Approved by %(user)s."
                    )
                    % {
                        "old": old_mo,
                        "new": mo.product_qty,
                        "delta": mo.product_qty - old_mo,
                        "picking": picking.name,
                        "comp": wiz_line.component_id.display_name,
                        "dem": wiz_line.demand_qty,
                        "sent": wiz_line.sending_qty,
                        "po": order.name,
                        "user": user,
                    }
                )
        if allowance_details:
            picking.message_post(
                body=self.env._(
                    "Over-supply sent as allowance, no PO/MO change "
                    "(approved by %(user)s): %(details)s"
                )
                % {"user": user, "details": " ".join(allowance_details)}
            )
        if self.line_ids.filtered(lambda l: not l.is_allowance):
            picking.message_post(
                body=self.env._(
                    "Over-supply approved by %(user)s: PO/MO grown for "
                    "%(n)s component(s)."
                )
                % {
                    "user": user,
                    "n": len(self.line_ids.filtered(lambda l: not l.is_allowance)),
                }
            )
        return picking.with_context(skip_oversupply_check=True).button_validate()
