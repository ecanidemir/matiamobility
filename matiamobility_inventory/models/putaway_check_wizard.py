# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Wizard listing misplaced putaway stock and transferring it home.

The check step only reports on-hand quants under each rule's
``location_in_id`` that sit outside the ``location_out_id`` subtree.
Transfer groups lines by (company, source, dest), unreserves open moves
holding the same product at the source, then creates, confirms and validates
one internal picking per group with lot/package/owner preserved. Per-group
failures stay on their lines as warnings; successful groups commit.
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

        Lines are grouped by (company, source, dest) so each group becomes
        one picking. Open moves reserving the same product at the source are
        unreserved first (best effort). Lot, package and owner travel on the
        move lines. Groups that fail keep their error on the line; the rest
        commit.

        @return: True (wizard stays open with results).
        """
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.selected and l.state != "done")
        if not lines:
            raise UserError(_("Select at least one pending line first."))
        groups = defaultdict(list)
        for line in lines:
            if not line.quantity or line.quantity <= 0:
                line.write(
                    {"state": "error", "message": _("Nothing to transfer.")}
                )
                continue
            groups[
                (
                    line.company_id.id,
                    line.source_location_id.id,
                    line.dest_location_id.id,
                )
            ].append(line)
        for (company_id, source_id, dest_id), group_lines in groups.items():
            try:
                picking = self._transfer_group(
                    company_id, source_id, dest_id, group_lines
                )
            except Exception as exc:
                for line in group_lines:
                    line.write({"state": "error", "message": str(exc)})
                continue
            for line in group_lines:
                line.write(
                    {
                        "state": "done",
                        "picking_id": picking.id,
                        "message": picking.name,
                    }
                )
        return True

    def _transfer_group(self, company_id, source_id, dest_id, group_lines):
        """Unreserve, create, confirm and validate one internal picking.

        @param company_id: res.company id for the picking.
        @param source_id: stock.location id the stock sits at.
        @param dest_id: stock.location putaway destination.
        @param group_lines: wizard lines in this group.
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
        self._unreserve_blockers(company_id, source_id, group_lines)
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
        for line in group_lines:
            by_product[line.product_id.id].append(line)
        Move = self.env["stock.move"]
        for product_id, product_lines in by_product.items():
            product = self.env["product.product"].browse(product_id)
            total = sum(l.quantity for l in product_lines)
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
            move.quantity = total
            MoveLine = self.env["stock.move.line"]
            for line in product_lines:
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
                        "quantity": line.quantity,
                        "picked": True,
                    }
                )
        picking.action_confirm()
        picking.button_validate()
        picking.message_post(
            body=_(
                "Putaway fix by %(user)s: moved %(n)s position(s) "
                "from %(src)s to %(dest)s."
            )
            % {
                "user": self.env.user.display_name,
                "n": len(group_lines),
                "src": source.display_name,
                "dest": dest.display_name,
            }
        )
        return picking

    def _unreserve_blockers(self, company_id, source_id, group_lines):
        """Unreserve open moves holding the grouped products at source.

        Only non-picked reservation lines are released (core
        ``_do_unreserve`` skips picked lines by design). Failures here are
        best effort: the transfer still attempts with on-hand stock.

        @param company_id: res.company id.
        @param source_id: stock.location source id.
        @param group_lines: wizard lines in the transfer group.
        @return: None.
        """
        product_ids = list({l.product_id.id for l in group_lines})
        open_states = ["confirmed", "assigned", "partially_available", "waiting"]
        for product_id in product_ids:
            lines = self.env["stock.move.line"].search(
                [
                    ("product_id", "=", product_id),
                    ("location_id", "=", source_id),
                    ("company_id", "=", company_id),
                    ("state", "not in", ["done", "cancel"]),
                ]
            )
            moves = lines.move_id.filtered(lambda m: m.state in open_states)
            direct = self.env["stock.move"].search(
                [
                    ("product_id", "=", product_id),
                    ("location_id", "=", source_id),
                    ("company_id", "=", company_id),
                    ("state", "in", open_states),
                ]
            )
            for move in (moves | direct):
                try:
                    move._do_unreserve()
                except Exception:
                    continue
