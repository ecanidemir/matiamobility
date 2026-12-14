# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Track subcontract resupply gaps per purchase order and refill them.

Standard Odoo creates RES transfers (Stock -> Subcontracting) from the
subcontract BOM when a PO is confirmed, but a return of a RES does not
re-create the missing outbound. This extension computes
``required - net_done - pending`` per component and offers one button
to complete it: reuse a draft RES if one exists, otherwise append to
the assigned RES already carrying most of the need, otherwise open a
new draft. Existing reservations are never amended (new moves join as
confirmed).
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare

from .common import (
    conversion_block_reason,
    copy_bom_for_type,
    find_bom,
    find_supplierinfo,
    grow_subcontract_in_place,
)


class PurchaseOrder(models.Model):
    """Add subcontract resupply gap tracking to purchase orders."""

    _inherit = "purchase.order"

    x_sub_missing_count = fields.Integer(
        string="Subcontract Missing Items",
        compute="_compute_x_subcontract",
        store=False,
    )
    x_sub_missing_summary = fields.Text(
        string="Subcontract Missing Summary",
        compute="_compute_x_subcontract",
        store=False,
    )
    receipt_status = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("partial", "Partial"),
            ("full", "Received"),
        ],
        string="Receive Status",
    )

    @api.depends(
        "state",
        "order_line.product_qty", "order_line.product_id", "order_line.product_uom_id"
    )
    def _compute_x_subcontract(self):
        """Compute missing subcontract components for display.

        @return: None (sets computed fields).
        """
        for order in self:
            if order.state not in ("purchase", "done"):
                order.x_sub_missing_count = 0
                order.x_sub_missing_summary = ""
                continue
            missing, _meta = order._get_x_subcontract_missing()
            order.x_sub_missing_count = len(missing)
            if not missing:
                order.x_sub_missing_summary = ""
                continue
            lines = []
            for product, qty in sorted(
                missing.items(), key=lambda kv: kv[0].display_name
            ):
                lines.append("%s: %g %s" % (product.display_name, qty, product.uom_id.name))
            order.x_sub_missing_summary = "\n".join(lines)

    def _get_x_subcontract_missing(self):
        """Return missing components as {product: qty} plus metadata.

        Required comes from subcontract BOMs (variant first, then template).
        Net done comes from RES pickings with this PO as origin (code
        ``internal``) minus their returns via ``origin_returned_move_id``.
        Pending covers draft/confirmed/assigned/partially_available moves.

        Metadata holds ``res_pickings`` and ``comp_groups`` mapping each
        component to its subcontract MO production group, so created
        moves join the standard Resupply chain (MO picking_ids).

        @return: tuple (missing dict, meta dict).
        """
        self.ensure_one()
        req = defaultdict(float)
        comp_groups = {}
        for line in self.order_line:
            if line.display_type:
                continue
            finished = line.product_id
            if not finished:
                continue
            bom = find_bom(
                self.env, finished, "subcontract", self.company_id
            )
            if not bom:
                continue
            line_mos = (
                line.move_ids.filtered(lambda m: m.is_subcontract)
                .move_orig_ids.production_id
            )
            if line_mos and all(mo.state == "done" for mo in line_mos):
                continue
            group = line_mos[:1].production_group_id
            try:
                line_qty = line.product_uom_id._compute_quantity(
                    line.product_qty, finished.uom_id, rounding_method="HALF-UP"
                )
            except Exception:
                line_qty = line.product_qty
            for bline in bom.bom_line_ids:
                comp = bline.product_id
                if not comp:
                    continue
                need = bline.product_uom_id._compute_quantity(
                    bline.product_qty * line_qty,
                    comp.uom_id,
                    rounding_method="HALF-UP",
                )
                if comp.uom_id.compare(need, 0.0) > 0:
                    req[comp.id] += need
                    if comp.id not in comp_groups and group:
                        comp_groups[comp.id] = group.id

        if not req:
            return {}, {}

        Picking = self.env["stock.picking"]
        # Standard Odoo merges origins ("PO-name,MO-name") on shared
        # pickings, so match those too — at the start, middle, or end
        # (same 4-pattern as the receipt gate's _sent_net); returns
        # carry their own origin and are reconciled separately via
        # origin_returned_move_id.
        res_pickings = Picking.search(
            [
                "|",
                "|",
                "|",
                ("origin", "=", self.name),
                ("origin", "=like", self.name + ",%"),
                ("origin", "=like", "%," + self.name),
                ("origin", "=like", "%," + self.name + ",%"),
                ("company_id", "=", self.company_id.id),
            ]
        )
        res_pickings = res_pickings.filtered(
            lambda p: p.picking_type_id.code == "internal"
            and p.location_id.usage == "internal"
            and p.location_dest_id.usage == "internal"
        )
        res_moves = res_pickings.move_ids.filtered(
            lambda m: m.state not in ("cancel",)
        )
        if req:
            req_ids = set(req.keys())
            res_pickings = res_pickings.filtered(
                lambda p: any(m.product_id.id in req_ids for m in p.move_ids)
                or not p.move_ids
            )
            res_moves = res_pickings.move_ids.filtered(
                lambda m: m.state not in ("cancel",)
            )
        ret_moves = self.env["stock.move"].search(
            [("origin_returned_move_id", "in", res_moves.ids)]
        ) if res_moves else self.env["stock.move"]

        done_net = defaultdict(float)
        for move in res_moves.filtered(lambda m: m.state == "done"):
            qty = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            done_net[move.product_id.id] += qty
        for move in ret_moves.filtered(lambda m: m.state == "done"):
            qty = move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            done_net[move.product_id.id] -= qty

        pending = defaultdict(float)
        for move in res_moves.filtered(
            lambda m: m.state
            in ("draft", "confirmed", "waiting", "partially_available", "assigned")
        ):
            qty = move.product_uom._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id, rounding_method="HALF-UP"
            )
            pending[move.product_id.id] += qty

        Product = self.env["product.product"]
        missing = {}
        for comp_id, need in req.items():
            net = done_net.get(comp_id, 0.0) + pending.get(comp_id, 0.0)
            gap = need - net
            product = Product.browse(comp_id)
            if product.uom_id.compare(gap, 0.0) > 0:
                missing[product] = gap

        meta = {"res_pickings": res_pickings, "comp_groups": comp_groups}
        return missing, meta

    def action_send_subcontract_missing(self):
        """Create or reuse a draft RES for the missing components.

        @return: window action opening the target picking.
        """
        self.ensure_one()
        missing, meta = self._get_x_subcontract_missing()
        if not missing:
            raise UserError(self.env._("No missing subcontract components found to send."))
        res_pickings = meta.get("res_pickings") or self.env["stock.picking"]
        target = res_pickings.filtered(lambda p: p.state == "draft")[:1]
        if not target:
            # No draft to reuse: append to the assigned/partially-ready
            # picking that already carries most of the needed groups
            # (existing reservations are never amended, new moves join
            # as confirmed). Only a real group overlap qualifies;
            # otherwise fall through to a fresh draft picking.
            comp_groups = meta.get("comp_groups", {})
            need_groups = {
                comp_groups[p.id]
                for p in missing
                if comp_groups.get(p.id)
            }
            if need_groups:
                candidates = res_pickings.filtered(
                    lambda p: p.state in ("assigned", "partially_available")
                )

                def _overlap(p):
                    pg = set(p.move_ids.mapped("production_group_id").ids)
                    return len(pg & need_groups)

                ranked = sorted(
                    candidates, key=lambda p: (_overlap(p), -p.id), reverse=True
                )
                if ranked and _overlap(ranked[0]) > 0:
                    target = ranked[0]
        if not target:
            ref = res_pickings[:1]
            if ref:
                picking_type = ref.picking_type_id
                src = ref.location_id
                dest = ref.location_dest_id
            else:
                picking_type = self.env["stock.picking.type"].search(
                    [
                        ("code", "=", "internal"),
                        ("active", "=", True),
                        ("company_id", "=", self.company_id.id),
                    ],
                    limit=1,
                )
                if not picking_type:
                    raise UserError(self.env._("No suitable Resupply operation type found."))
                src = picking_type.default_location_src_id
                dest = picking_type.default_location_dest_id
                if not src or not dest:
                    raise UserError(
                        self.env._("Source or destination location is missing on the Resupply operation type.")
                    )
            target = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking_type.id,
                    "location_id": src.id,
                    "location_dest_id": dest.id,
                    "origin": self.name,
                    "company_id": self.company_id.id,
                }
            )
        Move = self.env["stock.move"]
        comp_groups = meta.get("comp_groups", {})
        for product, qty in missing.items():
            group_id = comp_groups.get(product.id, False)
            existing = target.move_ids.filtered(
                lambda m, p=product: m.product_id.id == p.id
                and m.state not in ("done", "cancel")
            )[:1]
            if existing and target.state == "draft":
                # Growing is safe only on draft targets; on a ready
                # picking it would inflate a possibly reserved line.
                existing.product_uom_qty += product.uom_id._compute_quantity(
                    qty, existing.product_uom, rounding_method="HALF-UP"
                )
                if group_id and not existing.production_group_id:
                    existing.production_group_id = group_id
            else:
                Move.create(
                    {
                        "product_id": product.id,
                        "product_uom_qty": qty,
                        "product_uom": product.uom_id.id,
                        "location_id": target.location_id.id,
                        "location_dest_id": target.location_dest_id.id,
                        "picking_id": target.id,
                        "company_id": target.company_id.id,
                        "production_group_id": group_id,
                    }
                )
        self.message_post(
            body=self.env._("Subcontract missing components resupplied: %s") % target.name,
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "res_id": target.id,
            "view_mode": "form",
            "target": "current",
        }


class PurchaseOrderLine(models.Model):
    """Subcontract PO line: one-button move to in-house manufacturing."""

    _inherit = "purchase.order.line"

    x_convertible_to_mo = fields.Boolean(
        string="Convertible to In-House MO",
        compute="_compute_x_convertible_to_mo",
        store=False,
    )
    x_movable_to_po = fields.Boolean(
        string="Movable to Another PO",
        compute="_compute_x_movable_to_po",
        store=False,
    )
    # Deprecated alias (pre-1.3.0 name). Kept so view archs stored in
    # databases upgraded from 1.1.0/1.2.0 still validate while the upgrade
    # replaces them; new code uses x_convertible_to_mo.
    x_has_subcontract_bom = fields.Boolean(
        string="Has Subcontract BOM (Deprecated)",
        compute="_compute_x_has_subcontract_bom",
        store=False,
    )

    @api.depends("product_id", "order_id.company_id")
    def _compute_x_has_subcontract_bom(self):
        """Deprecated alias of the subcontract half of x_convertible_to_mo.

        @return: None (sets computed field).
        """
        for line in self:
            if not line.product_id:
                line.x_has_subcontract_bom = False
                continue
            company = line.order_id.company_id or line.env.company
            line.x_has_subcontract_bom = bool(
                find_bom(line.env, line.product_id, "subcontract", company)
            )

    @api.depends("product_id", "order_id.company_id", "order_id.state")
    def _compute_x_convertible_to_mo(self):
        """Flag lines that can move to in-house manufacturing.

        Convertible means a subcontract BOM exists (direct use) or a
        normal BOM exists (copied on first use), and neither the company
        nor the product category blocks conversion.

        @return: None (sets computed field).
        """
        for line in self:
            if not line.product_id:
                line.x_convertible_to_mo = False
                continue
            company = line.order_id.company_id or line.env.company
            if conversion_block_reason(company, line.product_id):
                line.x_convertible_to_mo = False
                continue
            line.x_convertible_to_mo = bool(
                find_bom(line.env, line.product_id, "subcontract", company)
                or find_bom(line.env, line.product_id, "normal", company)
            )

    @api.depends("product_id", "order_id.state", "display_type")
    def _compute_x_movable_to_po(self):
        """Flag lines that can move to another purchase order.

        Any product line on a draft, sent or confirmed order can move; a
        BOM-less normal product moves receipt-only (no manufacturing
        chain), so neither a BOM nor the conversion blocklist is
        required here. The in-house option stays behind its own flag.

        @return: None (sets computed field).
        """
        for line in self:
            line.x_movable_to_po = bool(
                line.product_id
                and not line.display_type
                and line.order_id.state in ("draft", "sent", "purchase")
            )

    def write(self, vals):
        """Grow the open subcontract chain in place on quantity increases.

        When a confirmed subcontract line still has exactly one open
        subcontract MO with untouched raw moves, the extra quantity is
        applied to the existing chain (receipt demand aligned, MO grown,
        RES demand scaled) instead of letting the standard flow open a
        parallel receipt, MO and RES. Every other case (decrease, draft
        PO, no or several open MOs, produced MO, done raw moves, no open
        receipt) keeps the standard behavior untouched.

        @param vals: write values.
        @return: super result.
        """
        if "product_qty" not in vals or self.env.context.get("matia_skip_grow"):
            return super().write(vals)
        new_qty = vals["product_qty"] or 0.0
        plans = {}
        for line in self.filtered(lambda l: not l.display_type and l.product_id):
            order = line.order_id
            if order.state != "purchase":
                continue
            if line.product_uom_id.compare(new_qty, line.product_qty) <= 0:
                continue
            if not find_bom(self.env, line.product_id, "subcontract", order.company_id):
                continue
            mos = (
                line.move_ids.filtered(lambda m: m.is_subcontract)
                .move_orig_ids.production_id
            ).filtered(lambda m: m.state in ("confirmed", "progress"))
            if len(mos) != 1:
                continue
            mo = mos[0]
            if (
                float_compare(
                    mo.qty_produced, 0.0, precision_rounding=mo.product_uom_id.rounding
                )
                > 0
            ):
                continue
            if any(m.state == "done" for m in mo.move_raw_ids):
                continue
            if not line.move_ids.filtered(
                lambda m: m.picking_id and m.state not in ("done", "cancel")
            ):
                continue
            plans[line.id] = (line, mo, new_qty - line.product_qty)
        for line, mo, delta in plans.values():
            grow_subcontract_in_place(self.env, line, delta, mo=mo)
        return super().write(vals)

    def action_convert_to_mo(self):
        """Move this subcontract line to a draft manufacturing order.

        Draft or sent PO: the line is unlinked (no chain exists yet).
        Confirmed PO: only untouched chains are converted (no done
        receipt/RES/production); the line's moves are cancelled in place
        because a confirmed line cannot be unlinked, and the converted
        line stays on the cancelled PO as an audit trace. A PO left
        without lines is cancelled. Missing BOMs are auto-copied on
        first use (never converted in place).

        @return: window action opening the new manufacturing order.
        """
        self.ensure_one()
        if self.display_type or not self.product_id:
            raise UserError(self.env._("Only product lines can be converted to in-house manufacturing."))
        order = self.order_id
        if order.state not in ("draft", "sent", "purchase"):
            raise UserError(
                self.env._("This line can no longer be converted (PO state: %s).") % order.state
            )
        blocked = conversion_block_reason(order.company_id, self.product_id)
        if blocked:
            raise UserError(blocked)
        finished = self.product_id
        sub_bom = find_bom(self.env, finished, "subcontract", order.company_id)
        if not sub_bom:
            normal_source = find_bom(self.env, finished, "normal", order.company_id)
            if not normal_source:
                raise UserError(
                    self.env._("Product %s has no BOM; component list not found for in-house manufacturing.")
                    % finished.display_name
                )
            sub_bom = copy_bom_for_type(
                self.env, normal_source, "subcontract",
                subcontractor=order.partner_id,
            )
            order.message_post(
                body=self.env._("Subcontract BOM automatically created for %s: %s (%s components, no operations).")
                % (
                    finished.display_name,
                    sub_bom.display_name,
                    len(sub_bom.bom_line_ids),
                ),
            )
        normal_bom = find_bom(self.env, finished, "normal", order.company_id)
        if not normal_bom:
            normal_bom = copy_bom_for_type(self.env, sub_bom, "normal")
            order.message_post(
                body=self.env._("In-house BOM automatically created for %s: %s (%s components, single-step without operations).")
                % (
                    finished.display_name,
                    normal_bom.display_name,
                    len(normal_bom.bom_line_ids),
                ),
            )
        try:
            mo_qty = self.product_uom_id._compute_quantity(
                self.product_qty, finished.uom_id, rounding_method="HALF-UP"
            )
        except Exception:
            mo_qty = self.product_qty
        if finished.uom_id.compare(mo_qty, 0.0) <= 0:
            raise UserError(self.env._("Quantity to convert is zero; no action taken."))

        if order.state == "draft" or order.state == "sent":
            order_name = order.name
            company = order.company_id
            order_id = order.id
            Line = self.env["purchase.order.line"]
            self.unlink()
            left = Line.search_count(
                [("order_id", "=", order_id), ("display_type", "=", False)]
            )
            if left == 0:
                order.button_cancel()
            mo = Line._create_inhouse_mo(
                finished, mo_qty, normal_bom, company, order_name
            )
            order.message_post(
                body=self.env._("Line %s moved to in-house manufacturing: %s")
                % (finished.display_name, mo.name),
            )
        else:
            self._cancel_subcontract_chain(order, finished, sub_bom)
            mo = self._create_inhouse_mo(
                finished, mo_qty, normal_bom, order.company_id, order.name
            )
            order.message_post(
                body=self.env._("Line %s moved to in-house manufacturing (will not be received): %s")
                % (finished.display_name, mo.name),
            )
            self.write({"product_qty": 0.0})
            remaining = order.order_line.filtered(
                lambda l, sid=self.id: l.id != sid and not l.display_type
                and l.product_qty != 0.0
            )
            if not remaining:
                order.button_cancel()
        return {
            "type": "ir.actions.act_window",
            "res_model": "mrp.production",
            "res_id": mo.id,
            "view_mode": "form",
            "target": "current",
        }

    def _cancel_subcontract_chain(self, order, finished, sub_bom):
        """Cancel the untouched subcontract chain of this PO line.

        Everything is scoped to this line's own chain: the subcontract MOs
        reached through the line's moves, their raw (RES) moves, plus manual
        top-up RES moves carrying the same production group, and finally
        the line's own receipt moves (including the subcontract receipt:
        cancelling it keeps the source order from still expecting the
        quantity). Cancelled moves are then removed from the pickings so
        no dead rows remain; the chatter keeps the audit trail. Other
        lines' chains are never touched, even when BOMs share components:
        open moves of other lines sitting in a shared picking are
        sheltered into a fresh draft picking (group-detached) before the
        MO cancel, because the standard MO cancel takes whole pickings.
        Guards first (any done receipt blocks; done RES blocks only the
        not-yet-returned net quantity; any done raw consumption or produced
        qty blocks), then cancels.

        @param order: ``purchase.order`` record (single, confirmed).
        @param finished: ``product.product`` being moved (single).
        @param sub_bom: ``mrp.bom`` subcontract BOM of the product.
        @return: None.
        """
        rounding = self.product_uom_id.rounding
        if float_compare(self.qty_received, 0.0, precision_rounding=rounding) > 0:
            raise UserError(
                self.env._("Line %s already has received quantities; please return them manually first.")
                % finished.display_name
            )
        sub_mos = (
            self.move_ids.filtered(lambda m: m.is_subcontract)
            .move_orig_ids.production_id
        )
        if not sub_mos:
            raise UserError(
                self.env._("Subcontract MO for line %s was not found; please close it manually first.")
                % finished.display_name
            )
        for mo in sub_mos:
            if mo.state == "done":
                raise UserError(
                    self.env._("Subcontract MO for %s is already done (%s); please handle it manually first.")
                    % (finished.display_name, mo.name)
                )
        for mo in sub_mos:
            if (
                float_compare(
                    mo.qty_produced,
                    0.0,
                    precision_rounding=mo.product_uom_id.rounding,
                )
                > 0
            ):
                raise UserError(
                    self.env._("Subcontract MO for %s has produced quantities (%s); please close it manually first.")
                    % (finished.display_name, mo.name)
                )
        comp_ids = set(sub_bom.bom_line_ids.product_id.ids)
        chain_raw = sub_mos.move_raw_ids.filtered(
            lambda m: m.product_id.id in comp_ids and m.state != "cancel"
        )
        if any(m.state == "done" for m in chain_raw):
            raise UserError(
                self.env._("Components for %s are already consumed at subcontractor (done); please return them manually first.")
                % finished.display_name
            )
        groups = sub_mos.production_group_id
        orphans = self.env["stock.move"]
        if groups:
            res_pickings = self.env["stock.picking"].search(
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
            orphans = res_pickings.move_ids.filtered(
                lambda m: m.product_id.id in comp_ids
                and m.production_group_id.id in groups.ids
                and m.id not in chain_raw.ids
                and m.state != "cancel"
            )
            done_orphans = orphans.filtered(lambda m: m.state == "done")
            if done_orphans:
                returned = defaultdict(float)
                ret_moves = self.env["stock.move"].search(
                    [("origin_returned_move_id", "in", done_orphans.ids)]
                ).filtered(lambda m: m.state == "done")
                for rm in ret_moves:
                    try:
                        rq = rm.product_uom._compute_quantity(
                            rm.quantity, rm.product_id.uom_id, rounding_method="HALF-UP"
                        )
                    except Exception:
                        rq = rm.quantity
                    returned[rm.origin_returned_move_id.id] += rq
                unreturned = []
                for m in done_orphans:
                    try:
                        sq = m.product_uom._compute_quantity(
                            m.quantity, m.product_id.uom_id, rounding_method="HALF-UP"
                        )
                    except Exception:
                        sq = m.quantity
                    if m.product_id.uom_id.compare(sq - returned.get(m.id, 0.0), 0.0) > 0:
                        unreturned.append(m)
                if unreturned:
                    raise UserError(
                        self.env._("Components for %s have already been sent to the subcontractor (done RES); please return them manually first.")
                        % finished.display_name
                    )
        own_moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        cancel_set = (
            (chain_raw | orphans).filtered(lambda m: m.state not in ("cancel", "done"))
            | own_moves
        )
        # The MO cancel below cascades to whole pickings linked by
        # production group, so a shared RES picking would take other
        # lines' pending moves down with it. Move those survivors to a
        # fresh draft picking first, detached from the group so the
        # cascade cannot reach them; the origin stays so the shortage
        # tracking still sees them as pending supply. After the cascade
        # the group link is restored so the PO Transfers button and later
        # conversions keep working.
        relocated_names = []
        relocated_groups = {}
        at_risk = sub_mos.picking_ids.filtered(
            lambda p: p.state not in ("done", "cancel")
        )
        for picking in at_risk:
            survivors = picking.move_ids.filtered(
                lambda m: m.id not in cancel_set.ids
                and m.state not in ("cancel", "done")
            )
            if not survivors:
                continue
            new_picking = self.env["stock.picking"].create(
                {
                    "picking_type_id": picking.picking_type_id.id,
                    "location_id": picking.location_id.id,
                    "location_dest_id": picking.location_dest_id.id,
                    "origin": picking.origin,
                    "company_id": picking.company_id.id,
                }
            )
            for mv in survivors:
                if mv.production_group_id:
                    relocated_groups[mv.id] = mv.production_group_id.id
            survivors.write(
                {
                    "picking_id": new_picking.id,
                    "production_group_id": False,
                }
            )
            survivors.mapped("move_line_ids").write({"picking_id": new_picking.id})
            relocated_names.append(
                "%s (%s)" % (new_picking.name, ", ".join(survivors.mapped("product_id.display_name")))
            )
        try:
            for mo in sub_mos.filtered(lambda m: m.state != "cancel"):
                mo.action_cancel()
            for move in (chain_raw | orphans).filtered(
                lambda m: m.state not in ("cancel", "done")
            ):
                move._action_cancel()
            for move in own_moves:
                move._action_cancel()
        finally:
            for mv_id, group_id in relocated_groups.items():
                self.env["stock.move"].browse(mv_id).write(
                    {"production_group_id": group_id}
                )
            for picking in at_risk:
                if not picking.move_ids:
                    picking.action_cancel()
        if relocated_names:
            order.message_post(
                body=self.env._("Pending moves of other lines were sheltered in %s before the conversion.")
                % (", ".join(relocated_names))
            )
        removed = (chain_raw | orphans | own_moves).filtered(
            lambda m: m.state == "cancel"
        )
        if removed:
            try:
                removed.unlink()
            except AccessError:
                order.message_post(
                    body=self.env._("Cancelled moves of %s could not be removed (missing rights); they remain cancelled.")
                    % finished.display_name
                )
            else:
                order.message_post(
                    body=self.env._("Cancelled moves of %s were removed from the transfers.")
                    % finished.display_name
                )

    def action_open_move_wizard(self):
        """Open the MO-or-PO destination wizard for this line.

        @return: window action opening the move wizard.
        """
        self.ensure_one()
        if self.display_type or not self.product_id:
            raise UserError(self.env._("Only product lines can be moved."))
        if self.order_id.state not in ("draft", "sent", "purchase"):
            raise UserError(
                self.env._("This line can no longer be moved (PO state: %s).")
                % self.order_id.state
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.purchase.move.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_po_line_id": self.id},
        }

    def action_move_to_other_po(self, target_po, price_unit=0.0, date_planned=False):
        """Move this full line to another purchase order.

        Two paths share the guards and the target grow-or-create step:

        * subcontract product: the source chain is cancelled in place
          (untouched only, same guards as the in-house move); the target
          vendor is added to the subcontract BOM when missing, otherwise
          the confirmation flow silently falls back to a normal receipt.
        * normal product (no subcontract BOM): the source receipt moves
          are cancelled in place (untouched only); the standard
          procurement builds plain receipt moves on the target.

        The target line is grown when the same product already exists
        there, otherwise a new line is created. The target may be a
        draft/sent RFQ (its chain forms when it is confirmed) or an
        already confirmed order (its chain forms immediately). A
        confirmed source line cannot be unlinked, so it stays as an
        audit trace with its quantity zeroed (a later transfer back
        grows from zero instead of stacking on a stale quantity).

        @param target_po: ``purchase.order`` destination (single).
        @param price_unit: unit price for a newly created target line.
        @param date_planned: planned date for a new target line.
        @return: window action opening the target purchase order.
        """
        self.ensure_one()
        if self.display_type or not self.product_id:
            raise UserError(self.env._("Only product lines can be moved to another PO."))
        source = self.order_id
        if source.state not in ("draft", "sent", "purchase"):
            raise UserError(
                self.env._("This line can no longer be moved (PO state: %s).")
                % source.state
            )
        if not target_po or not target_po.exists():
            raise UserError(self.env._("Select the target purchase order."))
        if target_po.id == source.id:
            raise UserError(self.env._("Source and target purchase orders must differ."))
        if target_po.state not in ("draft", "sent", "purchase"):
            raise UserError(
                self.env._("Target PO %s must be a draft, sent or confirmed order (state: %s).")
                % (target_po.name, target_po.state)
            )
        if target_po.company_id.id != source.company_id.id:
            raise UserError(self.env._("Source and target orders must share the company."))
        finished = self.product_id
        sub_bom = find_bom(self.env, finished, "subcontract", source.company_id)
        vendor = target_po.partner_id
        if sub_bom:
            blocked = conversion_block_reason(source.company_id, finished)
            if blocked:
                raise UserError(blocked)
            if vendor and vendor.id not in sub_bom.subcontractor_ids.ids:
                sub_bom.write({"subcontractor_ids": [(4, vendor.id)]})
                source.message_post(
                    body=self.env._("Vendor %s added to subcontract BOM %s for PO transfer.")
                    % (vendor.display_name, sub_bom.display_name),
                )
        try:
            move_qty = self.product_uom_id._compute_quantity(
                self.product_qty, finished.uom_id, rounding_method="HALF-UP"
            )
        except Exception:
            move_qty = self.product_qty
        if finished.uom_id.compare(move_qty, 0.0) <= 0:
            raise UserError(self.env._("Quantity to move is zero; no action taken."))

        target_line = target_po.order_line.filtered(
            lambda l: not l.display_type
            and l.product_id.id == finished.id
            and l.product_uom_id.id == self.product_uom_id.id
        )[:1]
        if not target_line:
            target_line = target_po.order_line.filtered(
                lambda l: not l.display_type and l.product_id.id == finished.id
            )[:1]

        if source.state == "purchase":
            if sub_bom:
                self._cancel_subcontract_chain(source, finished, sub_bom)
            else:
                self._cancel_normal_line(finished)
            source_name = source.name
            if target_line:
                add_qty = self.product_uom_id._compute_quantity(
                    self.product_qty,
                    target_line.product_uom_id,
                    rounding_method="HALF-UP",
                )
                applied_price = price_unit
                if not applied_price:
                    info = find_supplierinfo(
                        self.env, vendor, finished, target_po.company_id
                    )
                    applied_price = info.price if info else target_line.price_unit
                target_line.write(
                    {
                        "product_qty": target_line.product_qty + add_qty,
                        "price_unit": applied_price,
                    }
                )
            else:
                unit_price = price_unit
                if not unit_price:
                    info = find_supplierinfo(
                        self.env, vendor, finished, target_po.company_id
                    )
                    unit_price = info.price if info else self.price_unit
                applied_price = unit_price
                target_po.write(
                    {
                        "order_line": [
                            (
                                0,
                                0,
                                {
                                    "product_id": finished.id,
                                    "product_qty": self.product_qty,
                                    "product_uom_id": self.product_uom_id.id,
                                    "price_unit": unit_price,
                                    "date_planned": date_planned
                                    or self.date_planned
                                    or fields.Datetime.now(),
                                    "tax_ids": [(6, 0, self.tax_ids.ids)],
                                },
                            )
                        ]
                    }
                )
                target_line = target_po.order_line.filtered(
                    lambda l: not l.display_type
                    and l.product_id.id == finished.id
                    and l.product_uom_id.id == self.product_uom_id.id
                )[:1]
            source.message_post(
                body=self.env._("Line %s moved to %s (will not be received).")
                % (finished.display_name, target_po.name),
            )
            target_po.message_post(
                body=self.env._("Line %s received from %s at price %s %s.")
                % (
                    finished.display_name,
                    source_name,
                    applied_price,
                    target_po.currency_id.display_name,
                ),
            )
            self.write({"product_qty": 0.0})
            remaining = source.order_line.filtered(
                lambda l, sid=self.id: l.id != sid and not l.display_type
                and l.product_qty != 0.0
            )
            if not remaining:
                source.button_cancel()
            if target_po.state == "purchase":
                if sub_bom:
                    self.env["purchase.order.line"]._refresh_subcontract_chain(
                        target_po, target_line
                    )
                else:
                    self.env["purchase.order.line"]._refresh_receipt_chain(
                        target_po, target_line
                    )
        else:
            source_name = source.name
            source_id = source.id
            line_qty = self.product_qty
            line_uom = self.product_uom_id
            line_price = self.price_unit
            line_date = self.date_planned
            line_taxes = self.tax_ids.ids
            pre_existing = target_po.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id.id == finished.id
                and l.product_uom_id.id == line_uom.id
            )[:1]
            self.unlink()
            left = self.env["purchase.order.line"].search_count(
                [("order_id", "=", source_id), ("display_type", "=", False)]
            )
            if left == 0:
                source.button_cancel()
            existing = target_po.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id.id == finished.id
                and l.product_uom_id.id == line_uom.id
            )[:1]
            if existing:
                add_qty = line_uom._compute_quantity(
                    line_qty, existing.product_uom_id, rounding_method="HALF-UP"
                )
                applied_price = price_unit
                if not applied_price:
                    info = find_supplierinfo(
                        self.env, vendor, finished, target_po.company_id
                    )
                    applied_price = info.price if info else existing.price_unit
                existing.write(
                    {
                        "product_qty": existing.product_qty + add_qty,
                        "price_unit": applied_price,
                    }
                )
            else:
                unit_price = price_unit
                if not unit_price:
                    info = find_supplierinfo(
                        self.env, vendor, finished, target_po.company_id
                    )
                    unit_price = info.price if info else line_price
                applied_price = unit_price
                target_po.write(
                    {
                        "order_line": [
                            (
                                0,
                                0,
                                {
                                    "product_id": finished.id,
                                    "product_qty": line_qty,
                                    "product_uom_id": line_uom.id,
                                    "price_unit": unit_price,
                                    "date_planned": date_planned
                                    or line_date
                                    or fields.Datetime.now(),
                                    "tax_ids": [(6, 0, line_taxes)],
                                },
                            )
                        ]
                    }
                )
            source.message_post(
                body=self.env._("Line %s moved to %s.")
                % (finished.display_name, target_po.name),
            )
            target_po.message_post(
                body=self.env._("Line %s received from %s at price %s %s.")
                % (
                    finished.display_name,
                    source_name,
                    applied_price,
                    target_po.currency_id.display_name,
                ),
            )
            moved = pre_existing or target_po.order_line.filtered(
                lambda l: not l.display_type
                and l.product_id.id == finished.id
                and l.product_uom_id.id == line_uom.id
            )
            if target_po.state == "purchase":
                if sub_bom:
                    self.env["purchase.order.line"]._refresh_subcontract_chain(
                        target_po, moved
                    )
                else:
                    self.env["purchase.order.line"]._refresh_receipt_chain(
                        target_po, moved
                    )
        return {
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "res_id": target_po.id,
            "view_mode": "form",
            "target": "current",
        }

    def _cancel_normal_line(self, finished):
        """Cancel the untouched receipt moves of a normal PO line.

        Only the line's own open moves are cancelled; other lines are
        never touched. Cancelled moves are then removed from the picking
        so no dead rows remain; the chatter keeps the audit trail.
        Guards first (any done move blocks).

        @param finished: ``product.product`` being moved (single).
        @return: None.
        """
        rounding = self.product_uom_id.rounding
        if float_compare(self.qty_received, 0.0, precision_rounding=rounding) > 0:
            raise UserError(
                self.env._("Line %s already has received quantities; please return them manually first.")
                % finished.display_name
            )
        if any(m.state == "done" for m in self.move_ids):
            raise UserError(
                self.env._("Line %s already has done moves; please handle it manually first.")
                % finished.display_name
            )
        own_moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        for move in own_moves:
            move._action_cancel()
        removed = own_moves.filtered(lambda m: m.state == "cancel")
        if removed:
            try:
                removed.unlink()
            except AccessError:
                self.order_id.message_post(
                    body=self.env._("Cancelled moves of %s could not be removed (missing rights); they remain cancelled.")
                    % finished.display_name
                )
            else:
                self.order_id.message_post(
                    body=self.env._("Cancelled moves of %s were removed from the transfers.")
                    % finished.display_name
                )

    @api.model
    def _refresh_subcontract_chain(self, target_po, lines):
        """Best-effort note when the moved line's chain did not appear.

        Creating or growing a line on a confirmed PO should trigger the
        standard subcontract procurement synchronously. When the
        subcontract MO is still missing afterwards, the chatter records
        it so the user confirms manually instead of trusting a silent
        gap. Only the moved lines are checked, never the whole order.

        @param target_po: ``purchase.order`` destination (single).
        @param lines: ``purchase.order.line`` moved lines (subset).
        @return: None.
        """
        for line in lines.filtered(
            lambda l: not l.display_type and l.product_id
        ):
            company = target_po.company_id
            if conversion_block_reason(company, line.product_id):
                continue
            bom = find_bom(self.env, line.product_id, "subcontract", company)
            if not bom:
                continue
            mos = (
                line.move_ids.filtered(lambda m: m.is_subcontract)
                .move_orig_ids.production_id
            )
            if not mos:
                target_po.message_post(
                    body=self.env._(
                        "No subcontract MO found for %s after the move; "
                        "please confirm the chain manually."
                    )
                    % line.product_id.display_name,
                )

    @api.model
    def _refresh_receipt_chain(self, target_po, lines):
        """Best-effort note when a moved normal line has no receipt moves.

        Only the moved lines are checked, never the whole order.

        @param target_po: ``purchase.order`` destination (single).
        @param lines: ``purchase.order.line`` moved lines (subset).
        @return: None.
        """
        for line in lines.filtered(
            lambda l: not l.display_type and l.product_id
        ):
            if line.product_id.type in ("service", "combo"):
                continue
            if not line.move_ids.filtered(lambda m: m.state != "cancel"):
                target_po.message_post(
                    body=self.env._(
                        "No receipt moves found for %s after the move; "
                        "please confirm the chain manually."
                    )
                    % line.product_id.display_name,
                )

    @api.model
    def _create_inhouse_mo(self, finished, qty, bom, company, origin):
        """Create a draft in-house manufacturing order.

        @param finished: ``product.product`` to produce (single).
        @param qty: quantity in the product's own UoM.
        @param bom: ``mrp.bom`` normal BOM to build with.
        @param company: ``res.company`` record (single).
        @param origin: origin reference (PO name).
        @return: created ``mrp.production`` record.
        """
        picking_type = self.env["stock.picking.type"].search(
            [
                ("code", "=", "mrp_operation"),
                ("active", "=", True),
                ("company_id", "=", company.id),
            ],
            limit=1,
        )
        if not picking_type:
            raise UserError(self.env._("No suitable manufacturing operation type found."))
        mo = self.env["mrp.production"].create(
            {
                "product_id": finished.id,
                "product_qty": qty,
                "product_uom_id": finished.uom_id.id,
                "bom_id": bom.id,
                "company_id": company.id,
                "origin": origin,
                "picking_type_id": picking_type.id,
            }
        )
        mo.message_post(
            body=self.env._("Moved to in-house manufacturing from PO line %s.") % origin,
        )
        return mo
