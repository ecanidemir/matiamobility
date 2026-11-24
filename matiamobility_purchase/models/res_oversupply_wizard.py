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
other; genuinely ambiguous matches and partially received lines are
still blocked with a reason instead of guessing. A multi-component
group only grows when every BOM component is over-supplied in the same
picking with the same finished delta (e.g. 1x/2x BOM with +1/+2
extra); otherwise it is blocked as unbalanced. Non-unit extras (e.g.
mm) never grow: they travel as allowance, noted in chatter,
validation continues.
"""

import math

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from .common import conversion_block_reason, find_bom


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
                _(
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
                _(
                    "%s: no matching subcontract BOM found; "
                    "over-supply cannot be converted."
                )
                % comp.display_name
            )
            continue
        if len(matches) > 1:
            blocks.append(
                _(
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
                    _("%s: matches %s lines on %s; resolve manually.")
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
                    _("%s: %s") % (comp.display_name, blocked_reason)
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
                    _("%s: BOM quantity is zero.") % comp.display_name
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
                _(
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
                _("%s: %s") % (line.product_id.display_name, blocked_reason)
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
                _("%s: BOM quantity is zero.")
                % line.product_id.display_name
            )
            continue
        delta = _common_delta(pairs)
        if delta == 0:
            continue
        if delta is None:
            names = ", ".join(it["component"].display_name for it in items)
            blocks.append(
                _(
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
            raise UserError(_("Transfer %s is already closed.") % picking.name)
        user = self.env.user.display_name
        allowance_details = []
        grown = {}
        for wiz_line in self.line_ids.filtered("is_allowance"):
            allowance_details.append(
                _(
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
                    _("PO %s is no longer editable (state: %s).")
                    % (order.name, order.state)
                )
            if order.state == "purchase" and (
                float_compare(
                    line.qty_received, 0.0, precision_rounding=line.product_uom_id.rounding
                )
                > 0
            ):
                raise UserError(
                    _("PO line %s already received; handle it manually.")
                    % line.display_name
                )
            mo = wiz_line.mo_id
            if order.state == "purchase":
                if not mo:
                    raise UserError(
                        _("Subcontract MO for %s was not found; close it manually.")
                        % line.product_id.display_name
                    )
                if mo.state not in ("confirmed", "progress"):
                    raise UserError(
                        _("Subcontract MO %s is no longer open (state: %s).")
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
                        _("Subcontract MO %s already produced; handle it manually.")
                        % mo.name
                    )
            new_po = wiz_line.new_po_qty
            if line.id in grown:
                if line.product_uom_id.compare(new_po, grown[line.id]) != 0:
                    raise UserError(
                        _("Conflicting growth plan for %s.")
                        % line.product_id.display_name
                    )
                continue
            if line.product_uom_id.compare(new_po, line.product_qty) <= 0:
                raise UserError(
                    _("Nothing to grow for %s.") % line.product_id.display_name
                )
            old_po = line.product_qty
            old_mo = mo.product_qty if mo else 0.0
            line.write({"product_qty": new_po})
            grown[line.id] = new_po
            order.message_post(
                body=_(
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
                # the MO is still short of the target.
                if mo.product_uom_id.compare(wiz_line.new_mo_qty, mo.product_qty) > 0:
                    self.env["change.production.qty"].create(
                        {"mo_id": mo.id, "product_qty": wiz_line.new_mo_qty}
                    ).change_prod_qty()
                mo.message_post(
                    body=_(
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
                body=_(
                    "Over-supply sent as allowance, no PO/MO change "
                    "(approved by %(user)s): %(details)s"
                )
                % {"user": user, "details": " ".join(allowance_details)}
            )
        if self.line_ids.filtered(lambda l: not l.is_allowance):
            picking.message_post(
                body=_(
                    "Over-supply approved by %(user)s: PO/MO grown for "
                    "%(n)s component(s)."
                )
                % {
                    "user": user,
                    "n": len(self.line_ids.filtered(lambda l: not l.is_allowance)),
                }
            )
        return picking.with_context(skip_oversupply_check=True).button_validate()
