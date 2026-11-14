# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Wizard listing misplaced putaway stock and transferring free quantities.

The check step only reports on-hand quants under each rule's
``location_in_id`` that sit outside the ``location_out_id`` subtree.
Transfer moves only free (unreserved) quantities: one internal picking per
(company, source, dest) with lot/package/owner preserved. Reserved
quantities stay where they are and are reported per line. No reservation
of other documents is touched.
"""

from collections import defaultdict

from odoo import _, fields, models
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
            raise UserError(_("Select at least one pending line first."))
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
                        "message": _("Reserved %(qty)s not moved.")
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
                        _("Reserved %(qty)s not moved.") % {"qty": want - qty},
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
                _("No active internal transfer type found for this company.")
            )
        company = self.env["res.company"].browse(company_id)
        source = self.env["stock.location"].browse(source_id)
        dest = self.env["stock.location"].browse(dest_id)
        if source.usage != "internal" or dest.usage != "internal":
            raise UserError(
                _(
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
                "origin": _("Putaway fix %(src)s -> %(dest)s")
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
        picking.with_context(skip_oversupply_check=True).button_validate()
        moved = sum(qty for _line, qty in items)
        kept = sum(
            (line.quantity or 0.0) - qty for line, qty in items
        )
        picking.message_post(
            body=_(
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
