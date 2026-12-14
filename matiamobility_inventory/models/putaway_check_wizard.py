# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Wizard listing misplaced putaway stock and transferring free quantities.

The check step only reports on-hand quants under each rule's
``location_in_id`` that sit outside the ``location_out_id`` subtree.
Transfer moves only free (unreserved) quantities: one internal picking per
(company, source, dest) with lot/package/owner preserved. Reserved
quantities stay where they are and are reported per line.

An explicit per-line (or bulk) Unreserve button frees blocking
reservations at that exact source position first, so a follow-up
Transfer can move everything. Forecast opens the standard product
report read-only. No automatic unreserve ever runs inside Transfer.
"""

from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class PutawayCheckWizardLine(models.TransientModel):
    """One misplaced stock position and its transfer result."""

    _name = "matiamobility.putaway.check.wizard.line"
    _description = "Putaway Check Line"

    wizard_id = fields.Many2one(
        "matiamobility.putaway.check.wizard",
        string="Wizard",
        required=True,
        ondelete="cascade",
    )
    rule_id = fields.Many2one(
        "stock.putaway.rule", string="Putaway Rule", readonly=True
    )
    product_id = fields.Many2one(
        "product.product", string="Product", required=True, readonly=True
    )
    lot_id = fields.Many2one("stock.lot", string="Lot/Serial", readonly=True)
    package_id = fields.Many2one(
        "stock.package", string="Package", readonly=True
    )
    owner_id = fields.Many2one(
        "res.partner", string="Owner", readonly=True
    )
    source_location_id = fields.Many2one(
        "stock.location", string="Current Location", required=True, readonly=True
    )
    dest_location_id = fields.Many2one(
        "stock.location",
        string="Putaway Location",
        required=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        "res.company", string="Company", required=True, readonly=True
    )
    quantity = fields.Float(string="Quantity", readonly=True)
    reserved_quantity = fields.Float(string="Reserved", readonly=True)
    selected = fields.Boolean(string="Transfer", default=True)
    state = fields.Selection(
        [("pending", "Pending"), ("done", "Done"), ("error", "Error")],
        string="Status",
        default="pending",
        readonly=True,
    )
    message = fields.Char(string="Result", readonly=True)
    picking_id = fields.Many2one(
        "stock.picking", string="Transfer", readonly=True
    )

    @api.depends(
        "product_id",
        "source_location_id",
        "dest_location_id",
        "lot_id",
        "quantity",
    )
    def _compute_display_name(self):
        """Human-readable line name instead of ``model,id`` fallback.

        Used anywhere the line is referenced (logs, messages); the check
        list itself does not open a form, so this is a safety net.

        @return: None (writes display names).
        """
        for line in self:
            product = line.product_id.display_name or self.env._("Putaway Line")
            source = line.source_location_id.display_name or ""
            dest = line.dest_location_id.display_name or ""
            if source and dest:
                line.display_name = "%s: %s -> %s" % (product, source, dest)
            else:
                line.display_name = product

    def action_unreserve(self):
        """Free blocking reservations at this line's source position.

        Candidate moves are in ``assigned`` or ``partially_available``
        state holding the same product at the same source location
        (move-line level) for the same company. Lot, package and owner
        narrow the search to this exact position, but Odoo has no
        partial unreserve: a move is only freed when ALL its
        non-picked reserving lines sit at the same product and source
        location (otherwise the move is skipped, so other positions
        are never touched). The line totals are then refreshed from
        live quants so Transfer can move the freed quantity.

        @return: client notification with the freed documents.
        """
        self.ensure_one()
        if self.state == "done":
            raise UserError(self.env._("This line is already transferred."))
        source = self.source_location_id
        company = self.company_id
        lot = self.lot_id
        package = self.package_id
        owner = self.owner_id
        freed = []
        skipped_shared = False
        for _attempt in range(50):
            candidates = self.env["stock.move"].search(
                [
                    ("state", "in", ("assigned", "partially_available")),
                    ("product_id", "=", self.product_id.id),
                    ("company_id", "=", company.id),
                    ("move_line_ids.location_id", "=", source.id),
                ],
                order="id",
                limit=50,
            )
            target = None
            for move in candidates:
                reserving = move.move_line_ids.filtered(
                    lambda ml: (ml.quantity or 0.0) > 0 and not ml.picked
                )
                if not reserving:
                    continue
                # Only free a move whose EVERY reserving line matches
                # this wizard line exactly. Freeing a shared move would
                # also unreserve other lines' lots/packages.
                if any(
                    ml.location_id.id != source.id
                    or ml.product_id.id != self.product_id.id
                    or (ml.company_id and ml.company_id.id != company.id)
                    or (ml.lot_id.id if ml.lot_id else False)
                    != (lot.id if lot else False)
                    or (ml.package_id.id if ml.package_id else False)
                    != (package.id if package else False)
                    or (ml.owner_id.id if ml.owner_id else False)
                    != (owner.id if owner else False)
                    for ml in reserving
                ):
                    skipped_shared = True
                    continue
                target = move
                break
            if not target:
                break
            target._do_unreserve()
            name = target.picking_id.display_name or "#%s" % target.id
            if name not in freed:
                freed.append(name)
        if not freed:
            if skipped_shared:
                raise UserError(
                    self.env._(
                        "Only shared reservations found for %(product)s in "
                        "%(loc)s; unreserve them manually."
                    )
                    % {
                        "product": self.product_id.display_name,
                        "loc": source.display_name,
                    }
                )
            raise UserError(
                self.env._("No reservations to free for %(product)s in %(loc)s.")
                % {
                    "product": self.product_id.display_name,
                    "loc": source.display_name,
                }
            )
        self._refresh_quant_totals()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Unreserved"),
                "message": self.env._("Reservations freed: %(docs)s.")
                % {"docs": ", ".join(sorted(freed))},
                "type": "success",
                "sticky": False,
            },
        }

    def action_open_forecast(self):
        """Open the standard product forecast report for this line.

        Read-only: the user inspects which documents hold the stock,
        then decides whether to unreserve. The forecast is a client
        action reading the product from ``context.active_id``; the
        calling record here is the wizard line, so the context is
        forced to the product (otherwise the report reads product
        fields such as ``bom_ids`` on the wizard line and crashes).

        @return: forecast window action.
        """
        self.ensure_one()
        action = self.product_id.action_product_forecast_report()
        action["context"] = {
            "active_id": self.product_id.id,
            "active_model": "product.product",
        }
        return action

    def _refresh_quant_totals(self):
        """Re-sum on-hand and reserved amounts for this line position.

        Mirrors the scan domain (product, exact source, lot, package,
        owner, company) so the list shows live values after unreserve.

        @return: None.
        """
        self.ensure_one()
        domain = [
            ("product_id", "=", self.product_id.id),
            ("location_id", "=", self.source_location_id.id),
            ("lot_id", "=", self.lot_id.id if self.lot_id else False),
            (
                "package_id",
                "=",
                self.package_id.id if self.package_id else False,
            ),
            ("owner_id", "=", self.owner_id.id if self.owner_id else False),
        ]
        quantity = 0.0
        reserved = 0.0
        for quant in self.env["stock.quant"].search(domain):
            if quant.company_id and quant.company_id.id != self.company_id.id:
                continue
            quantity += quant.quantity or 0.0
            reserved += quant.reserved_quantity or 0.0
        self.write({"quantity": quantity, "reserved_quantity": reserved})


class PutawayCheckWizard(models.TransientModel):
    """Review misplaced lines and transfer them to putaway locations."""

    _name = "matiamobility.putaway.check.wizard"
    _description = "Putaway Check and Transfer"

    rule_ids = fields.Many2many(
        "stock.putaway.rule", string="Putaway Rules", readonly=True
    )
    line_ids = fields.One2many(
        "matiamobility.putaway.check.wizard.line",
        "wizard_id",
        string="Misplaced Stock",
    )

    @api.depends("line_ids")
    def _compute_display_name(self):
        """Readable wizard title instead of ``model,id`` fallback.

        @return: None (writes display names).
        """
        for wizard in self:
            wizard.display_name = self.env._("Putaway Check (%(count)s lines)") % {
                "count": len(wizard.line_ids)
            }

    def action_unreserve_selected(self):
        """Unreserve blocking reservations for all selected pending lines.

        Each line frees only moves fully contained in its own source
        position (same scope as the per-line button). Lines with
        nothing to free are counted as skipped; at least one freed
        line is required.

        @return: client notification with freed/skipped counts.
        """
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: l.selected and l.state != "done"
        )
        if not lines:
            raise UserError(self.env._("Select at least one pending line first."))
        freed_count = 0
        skipped_count = 0
        for line in lines:
            try:
                line.action_unreserve()
                freed_count += 1
            except UserError:
                skipped_count += 1
                continue
        if not freed_count:
            raise UserError(
                self.env._("No reservations to free for the selected lines.")
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Unreserved"),
                "message": self.env._(
                    "Reservations freed on %(freed)s line(s), "
                    "skipped %(skipped)s line(s)."
                )
                % {"freed": freed_count, "skipped": skipped_count},
                "type": "success",
                "sticky": False,
            },
        }

    def action_transfer(self):
        """Create and validate internal transfers for selected lines.

        Only free (unreserved) quantities move: availability is re-checked
        live per line, so reservations made after the scan are honoured.
        Lines are grouped by (company, source, dest) so each group becomes
        one picking. Lot, package and owner travel on the move lines. Fully
        reserved lines are skipped with a "not moved" reason; groups that
        fail keep their error on the line; the rest commit.

        @return: True (wizard stays open with results).
        """
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.selected and l.state != "done")
        if not lines:
            raise UserError(self.env._("Select at least one pending line first."))
        planned = {}
        for line in lines:
            want = max(
                (line.quantity or 0.0) - (line.reserved_quantity or 0.0), 0.0
            )
            qty = min(want, self._available_now(line))
            if qty <= 0:
                line.write(
                    {
                        "state": "error",
                        "message": self.env._("Reserved %(qty)s not moved.")
                        % {"qty": line.reserved_quantity or 0.0},
                    }
                )
                continue
            planned[line] = (qty, want)
        if not planned:
            return True
        groups = defaultdict(list)
        for line, (qty, _want) in planned.items():
            groups[
                (
                    line.company_id.id,
                    line.source_location_id.id,
                    line.dest_location_id.id,
                )
            ].append((line, qty))
        for (company_id, source_id, dest_id), items in groups.items():
            try:
                picking = self._transfer_group(
                    company_id, source_id, dest_id, items
                )
            except Exception as exc:
                for line, _qty in items:
                    line.write({"state": "error", "message": str(exc)})
                continue
            for line, qty in items:
                want = max(
                    (line.quantity or 0.0) - (line.reserved_quantity or 0.0),
                    0.0,
                )
                if qty < want:
                    message = "%s (%s)" % (
                        picking.name,
                        self.env._("Reserved %(qty)s not moved.") % {"qty": want - qty},
                    )
                else:
                    message = picking.name
                line.write(
                    {
                        "state": "done",
                        "picking_id": picking.id,
                        "message": message,
                    }
                )
        return True

    def _available_now(self, line):
        """Re-check free quantity for a wizard line at transfer time.

        Mirrors the scan domain (product, exact source, lot, package,
        owner) and subtracts current reservations, so stock reserved
        after the scan is never moved.

        @param line: putaway check wizard line (single).
        @return: free quantity (never negative).
        """
        available = 0.0
        for quant in self.env["stock.quant"].search(
            [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", line.source_location_id.id),
                ("lot_id", "=", line.lot_id.id if line.lot_id else False),
                (
                    "package_id",
                    "=",
                    line.package_id.id if line.package_id else False,
                ),
                ("owner_id", "=", line.owner_id.id if line.owner_id else False),
            ]
        ):
            if quant.company_id and quant.company_id.id != line.company_id.id:
                continue
            available += (quant.quantity or 0.0) - (
                quant.reserved_quantity or 0.0
            )
        return max(available, 0.0)

    def _transfer_group(self, company_id, source_id, dest_id, items):
        """Create, confirm and validate one internal picking.

        Only the free quantities in ``items`` move; reservations of other
        documents are never touched.

        @param company_id: res.company id for the picking.
        @param source_id: stock.location id the stock sits at.
        @param dest_id: stock.location putaway destination.
        @param items: list of (wizard line, transfer quantity) tuples.
        @return: validated stock.picking record.
        """
        PickingType = self.env["stock.picking.type"]
        picking_type = PickingType.search(
            [
                ("code", "=", "internal"),
                ("sequence_code", "=", "INT"),
                ("company_id", "=", company_id),
                ("active", "=", True),
            ],
            limit=1,
        )
        if not picking_type:
            picking_type = PickingType.search(
                [
                    ("code", "=", "internal"),
                    ("company_id", "=", company_id),
                    ("active", "=", True),
                ],
                limit=1,
            )
        if not picking_type:
            raise UserError(
                self.env._("No active internal transfer type found for this company.")
            )
        company = self.env["res.company"].browse(company_id)
        source = self.env["stock.location"].browse(source_id)
        dest = self.env["stock.location"].browse(dest_id)
        if source.usage != "internal" or dest.usage != "internal":
            raise UserError(
                self.env._(
                    "Putaway transfer needs internal locations on both ends "
                    "(%(src)s -> %(dest)s)."
                )
                % {"src": source.display_name, "dest": dest.display_name}
            )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": picking_type.id,
                "location_id": source.id,
                "location_dest_id": dest.id,
                "company_id": company.id,
                "origin": self.env._("Putaway fix %(src)s -> %(dest)s")
                % {"src": source.display_name, "dest": dest.display_name},
            }
        )
        by_product = defaultdict(list)
        for line, qty in items:
            by_product[line.product_id.id].append((line, qty))
        Move = self.env["stock.move"]
        for product_id, product_items in by_product.items():
            product = self.env["product.product"].browse(product_id)
            total = sum(qty for _line, qty in product_items)
            # NOTE: do not write move.quantity here. In Odoo 19 quantity is
            # computed from move lines; writing it first auto-creates a line
            # and the manual lines below would double the done quantity
            # (demand 8 -> done 16, oversupply block).
            move = Move.create(
                {
                    "product_id": product.id,
                    "product_uom_qty": total,
                    "product_uom": product.uom_id.id,
                    "location_id": source.id,
                    "location_dest_id": dest.id,
                    "picking_id": picking.id,
                    "company_id": company.id,
                }
            )
            MoveLine = self.env["stock.move.line"]
            for line, qty in product_items:
                MoveLine.create(
                    {
                        "picking_id": picking.id,
                        "move_id": move.id,
                        "product_id": product.id,
                        "product_uom_id": product.uom_id.id,
                        "lot_id": line.lot_id.id if line.lot_id else False,
                        "package_id": line.package_id.id
                        if line.package_id
                        else False,
                        "owner_id": line.owner_id.id if line.owner_id else False,
                        "location_id": source.id,
                        "location_dest_id": dest.id,
                        "company_id": company.id,
                        "quantity": qty,
                        "picked": True,
                    }
                )
        picking.action_confirm()
        # Putaway is never RES over-supply: skip the purchase guard so an
        # internal Stock -> Spare move with an origin is not scanned.
        result = picking.with_context(
            skip_oversupply_check=True
        ).button_validate()
        if isinstance(result, dict):
            # Validation did not complete (backorder wizard): the lines
            # must not be marked done. The confirmed picking stays for
            # manual validation; the caller reports this message.
            raise UserError(
                self.env._(
                    "Putaway transfer %(picking)s needs manual validation "
                    "(backorder or wizard); validate it in Inventory, then "
                    "retry the check."
                )
                % {"picking": picking.name}
            )
        moved = sum(qty for _line, qty in items)
        kept = sum(
            (line.quantity or 0.0) - qty for line, qty in items
        )
        picking.message_post(
            body=self.env._(
                "Putaway fix by %(user)s: moved %(moved)s, "
                "kept %(kept)s reserved, "
                "from %(src)s to %(dest)s."
            )
            % {
                "user": self.env.user.display_name,
                "moved": moved,
                "kept": kept,
                "src": source.display_name,
                "dest": dest.display_name,
            }
        )
        return picking
