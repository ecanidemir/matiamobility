# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from any stock transfer and refresh it on validation."""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..qc_location import resolve_qc_location

_logger = logging.getLogger(__name__)


class StockPicking(models.Model):
    """Add the NCR button to stock transfers and refresh linked NCRs."""

    _inherit = "stock.picking"

    x_has_qc_plan = fields.Boolean(
        string="Has QC Plan",
        compute="_compute_x_has_qc_plan",
        store=False,
        help="Whether the product template has an active inspection plan. "
        "Technical view aid for the QC button; never stored.",
    )
    x_qc_validate_blocked = fields.Boolean(
        string="QC Blocks Validation",
        compute="_compute_x_qc_validate_blocked",
        store=False,
        help="Validation is blocked by unfinished quality control and the "
        "current user cannot bypass it. Refresh the form after finishing "
        "checks; technical view aid, never stored.",
    )

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this transfer.

        :return: wizard window action.
        """
        self.ensure_one()
        if self.state == "cancel":
            raise UserError(
                self.env._(
                    "Cannot open an NCR from a cancelled transfer."
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Open NCR"),
            "res_model": "matiamobility.ncr.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_type": "picking",
                "default_picking_id": self.id,
            },
        }

    def action_open_qc_checks(self):
        """Open the inspection checks of this transfer.

        A single planned unit (product/lot with an active plan) opens
        its check form directly, creating the draft on the spot when
        missing (same find-or-create pattern as the MO button): the
        plan snapshot freezes at creation, so the inspector lands on
        a form that already shows the instruction and criteria. A
        repeat click reopens the same draft instead of duplicating it.
        Several units open the filtered list, where New carries the
        picking defaults. The button stays hidden without a planned
        line; the check guards stay the enforcing fallback for
        direct RPC creates.

        :return: check form action (single unit) or checks list
            action with creation defaults (several units).
        """
        self.ensure_one()
        # Serialize find-or-create against concurrent clicks.
        self.env.cr.execute(
            "SELECT id FROM stock_picking WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        units = self._planned_qc_units()
        if len(units) == 1:
            unit = units[0]
            check_model = self.env["matiamobility.qc.check"]
            check = check_model.search(
                [
                    ("picking_id", "=", self.id),
                    ("product_id", "=", unit["product_id"]),
                    ("lot_id", "=", unit["lot_id"] or False),
                ],
                limit=1,
            )
            if not check:
                check = check_model.create(
                    {
                        "source_type": "picking",
                        "picking_id": self.id,
                        "product_id": unit["product_id"],
                        "lot_id": unit["lot_id"] or False,
                        "product_uom_qty": unit["quantity"],
                        "uom_id": unit["uom_id"],
                        "company_id": self.company_id.id,
                    }
                )
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("QC Check"),
                "res_model": "matiamobility.qc.check",
                "res_id": check.id,
                "view_mode": "form",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("QC Checks"),
            "res_model": "matiamobility.qc.check",
            "view_mode": "list,form",
            "domain": [("picking_id", "=", self.id)],
            "context": {
                "default_source_type": "picking",
                "default_picking_id": self.id,
            },
        }

    def _planned_qc_units(self):
        """List the planned inspection units of this transfer.

        One unit is one product/lot pair whose template owns an active
        inspection plan (the same planned definition the QC button and
        the validation gate use). Moves with processed lines split by
        lot; moves without processed lines fall back to one lot-free
        row with the demand. Quantities prefer the done amount,
        falling back to the demand, so a partial receipt prefills what
        arrived.

        :return: list of dicts with product_id, lot_id (or False),
            quantity, and uom_id, ordered by product then lot.
        """
        self.ensure_one()
        templates = {
            move.product_id.product_tmpl_id.id
            for move in self.move_ids.filtered("product_id")
        }
        planned_templates = set(
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [
                    ("product_tmpl_id", "in", sorted(templates)),
                    ("active", "=", True),
                ]
            )
            .mapped("product_tmpl_id.id")
        )
        grouped = {}
        for move in self.move_ids.filtered(
            lambda m: m.product_id and m.state != "cancel"
        ):
            product = move.product_id
            if product.product_tmpl_id.id not in planned_templates:
                continue
            done_lines = move.move_line_ids.filtered("quantity")
            if done_lines:
                for line in done_lines:
                    lot = line.lot_id.id if line.lot_id else False
                    key = (product.id, lot)
                    if key not in grouped:
                        grouped[key] = {
                            "product_id": product.id,
                            "lot_id": lot,
                            "quantity": 0.0,
                            "uom_id": line.product_uom_id.id,
                        }
                    grouped[key]["quantity"] += line.quantity
            else:
                if product.tracking in ("lot", "serial"):
                    # No lot assigned yet: a lot-less check would be
                    # rejected at creation; wait for assignment.
                    continue
                qty = move.quantity or move.product_uom_qty
                if not qty:
                    continue
                key = (product.id, False)
                if key not in grouped:
                    grouped[key] = {
                        "product_id": product.id,
                        "lot_id": False,
                        "quantity": 0.0,
                        "uom_id": move.product_uom.id,
                    }
                grouped[key]["quantity"] += qty
        return [
            grouped[key]
            for key in sorted(grouped, key=lambda k: (k[0], k[1] or 0))
        ]

    @api.depends("move_ids.product_id", "move_line_ids.product_id")
    def _compute_x_has_qc_plan(self):
        """Flag transfers with at least one planned product line.

        The QC button shows when any move or move line product has an
        active plan; hiding is display-only, the check guards stay the
        enforcing fallback.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"].sudo()
        for picking in self:
            templates = (
                picking.move_ids.mapped("product_id.product_tmpl_id")
                | picking.move_line_ids.mapped("product_id.product_tmpl_id")
            )
            picking.x_has_qc_plan = bool(
                templates
                and plan_model.search(
                    [("product_tmpl_id", "in", templates.ids), ("active", "=", True)],
                    limit=1,
                )
            )

    @api.depends(
        "state",
        "move_ids.quantity",
        "move_ids.state",
        "move_ids.product_id",
        "move_ids.location_dest_id",
    )
    def _compute_x_qc_validate_blocked(self):
        """Hide Validate while the QC gate blocks (display-only aid).

        The server gate in ``button_validate``/``_action_done`` stays
        the enforcing fallback (direct RPC, barcode, wizards all hit
        it); this only hides the two header buttons. Managers keep
        the button to use the logged bypass. The value refreshes when
        the form reloads; finishing a check in another tab needs a
        reload here (checks are separate records the form cannot
        depend on).

        :return: None (writes computed fields).
        """
        bypass = self.env.user._is_ncr_manager_or_admin()
        for picking in self:
            blockers = picking._qc_gate_blockers()
            # Quarantine blockers are structural (they raise even for
            # managers), so they hide the button for everyone; any
            # other blocker keeps the manager bypass display rule.
            picking.x_qc_validate_blocked = any(
                blocker[2] == "quarantine" for blocker in blockers
            ) or (bool(blockers) and not bypass)

    def _qc_create_release_transfer(self, check):
        """Create the draft quarantine-to-stock release for a passed check.

        Called from the check finish write when a receipt check passes.
        The release is an internal transfer out of the QC quarantine
        location whose per-lot destinations come from the warehouse
        putaway strategies (``_get_putaway_strategy`` on the stock
        root), never the stock root itself when a rule applies. It
        stays in draft: the warehouse confirms and validates it, so
        stock becomes reservable only after that validation. The
        origin ``<receipt> / <check>`` makes the creation idempotent
        per check. Receipts whose goods are not sitting in quarantine
        (legacy direct-to-stock receipts) are skipped — there is
        nothing to release from quarantine for them.

        :param check: the finished, passing ``matiamobility.qc.check``.
        :return: the release ``stock.picking`` (existing on repeat),
            or an empty recordset when skipped.
        """
        self.ensure_one()
        empty = self.browse()
        if (
            check.state != "done"
            or check.verdict != "pass"
            or self.picking_type_id.code != "incoming"
            or self.return_id
        ):
            return empty
        warehouse = self.picking_type_id.warehouse_id
        if not warehouse or not warehouse.exists() or not warehouse.lot_stock_id:
            return empty
        qc_location = resolve_qc_location(self.env, warehouse, create=False)
        if not qc_location:
            return empty
        origin = "%s / %s" % (self.name, check.name)
        existing = (
            self.env["stock.picking"]
            .sudo()
            .search(
                [("origin", "=", origin), ("state", "!=", "cancel")],
                limit=1,
            )
        )
        if existing:
            return existing
        receipt_lines = self.move_line_ids.filtered(
            lambda ml: ml.product_id == check.product_id
            and ml.quantity
            and ml.location_dest_id.id == qc_location.id
            and (not check.lot_id or ml.lot_id == check.lot_id)
        )
        product = check.product_id
        base_uom = product.uom_id
        groups = {}
        for line in receipt_lines:
            qty = line.product_uom_id._compute_quantity(
                line.quantity or 0.0, base_uom
            )
            if not qty:
                continue
            key = line.lot_id.id or False
            groups.setdefault(key, []).append((line.lot_id, qty))
        if not groups:
            qty = check.product_uom_qty or 0.0
            if check.uom_id and base_uom:
                qty = check.uom_id._compute_quantity(qty, base_uom)
            if not qty:
                return empty
            groups[check.lot_id.id or False] = [(check.lot_id, qty)]
        internal_type = (
            self.env["stock.picking.type"]
            .sudo()
            .search(
                [
                    ("code", "=", "internal"),
                    ("warehouse_id", "=", warehouse.id),
                    ("company_id", "=", self.company_id.id),
                ],
                limit=1,
            )
        )
        if not internal_type:
            _logger.warning(
                "QC release for %s skipped: no internal operation type "
                "for warehouse %s",
                check.name,
                warehouse.display_name,
            )
            return empty
        stock_root = warehouse.lot_stock_id
        move_vals = []
        dest_names = []
        for lot, lot_lines in groups.items():
            total_qty = sum(qty for _lot, qty in lot_lines)
            dest = stock_root.sudo()._get_putaway_strategy(
                product, total_qty
            )
            if not dest:
                dest = stock_root
            dest_names.append(dest.display_name)
            move_vals.append(
                {
                    "product_id": product.id,
                    "product_uom_qty": total_qty,
                    "product_uom": base_uom.id,
                    "location_id": qc_location.id,
                    "location_dest_id": dest.id,
                    "move_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": product.id,
                                "lot_id": lot or False,
                                "quantity": qty,
                                "product_uom_id": base_uom.id,
                                "location_id": qc_location.id,
                                "location_dest_id": dest.id,
                            },
                        )
                        for _lot, qty in lot_lines
                    ],
                }
            )
        release = self.env["stock.picking"].sudo().create(
            {
                "picking_type_id": internal_type.id,
                "location_id": qc_location.id,
                "location_dest_id": stock_root.id,
                "origin": origin,
                "company_id": self.company_id.id,
                "move_ids": [(0, 0, vals) for vals in move_vals],
            }
        )
        self.message_post(
            body=self.env._(
                "QC check %(check)s passed; release transfer %(transfer)s "
                "to %(location)s created for the warehouse to validate.",
                check=check.name,
                transfer=release.name,
                location=", ".join(sorted(set(dest_names))),
            ),
            subtype_xmlid="mail.mt_note",
        )
        return release

    def button_validate(self):
        """Block receipt validation while planned lines skip quarantine.

        Fail-fast before the backorder wizard: a partial validation moves
        goods too, so the gate runs here as well as in ``_action_done``
        (which also covers the wizard re-entry and direct RPC calls).

        :return: super result.
        """
        self._check_qc_gate()
        return super().button_validate()

    def _action_done(self):
        """Refresh linked NCRs after validation.

        The decision's documents complete outside the NCR: the
        warehouse validates the decision transfer, or the receipt's
        standard Return flow for a receipt-based vendor return. In both
        cases the stored execution badge would stay stale, so after
        validation we refresh it and leave a chatter note. The note only
        promises "can be closed" when the coverage check really passes;
        a short transfer (backorder, reduced quantity) gets a neutral
        note instead. Never breaks the validation itself (failures are
        logged and swallowed).

        The QC gate runs first: planned lines routed anywhere but the
        QC quarantine location never reach the moves below.

        :return: super result.
        """
        self._check_qc_gate(notify_bypass=True)
        res = super()._action_done()
        for picking in self:
            self._notify_decision_transfer(picking)
            self._notify_receipt_return(picking)
        return res

    def _notify_decision_transfer(self, picking):
        """Refresh the NCR that owns this decision transfer.

        :param picking: the just validated transfer.
        :return: None.
        """
        try:
            ncrs = self.env["matiamobility.ncr"].sudo().search(
                [
                    ("return_picking_id", "=", picking.id),
                    ("state", "=", "decided"),
                ]
            )
            if picking.origin:
                # Backorders/top-ups carry the NCR origin but are
                # never the header link: refresh by name as well.
                ncrs |= self.env["matiamobility.ncr"].sudo().search(
                    [
                        ("name", "=", picking.origin),
                        ("state", "=", "decided"),
                    ]
                )
        except Exception:
            _logger.warning(
                "NCR decision transfer notification skipped for %s",
                picking.name,
                exc_info=True,
            )
            return
        for ncr in ncrs:
            try:
                ncr._compute_execution_status()
            except Exception:
                _logger.warning(
                    "NCR execution badge refresh skipped for %s",
                    ncr.name,
                    exc_info=True,
                )
            try:
                if self._ncr_documents_done(ncr, "_check_close_execution"):
                    ncr.message_post(
                        body=self.env._(
                            "Decision transfer %(picking)s was validated by "
                            "%(user)s; %(ncr)s can be closed.",
                            picking=picking.name,
                            user=self.env.user.display_name,
                            ncr=ncr.name,
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
                else:
                    ncr.message_post(
                        body=self.env._(
                            "Decision transfer %(picking)s was validated by "
                            "%(user)s; %(ncr)s still has open execution "
                            "documents.",
                            picking=picking.name,
                            user=self.env.user.display_name,
                            ncr=ncr.name,
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
            except Exception:
                _logger.warning(
                    "NCR decision transfer notification skipped for %s",
                    ncr.name,
                    exc_info=True,
                )

    def _notify_receipt_return(self, picking):
        """Refresh the receipt-based vendor return NCRs.

        A return picking carries ``return_id`` pointing at its source
        receipt; only incoming receipts run the NCR vendor-return flow.

        :param picking: the just validated transfer.
        :return: None.
        """
        receipt = picking.return_id
        if (
            not receipt.exists()
            or receipt.state != "done"
            or receipt.picking_type_id.code != "incoming"
        ):
            return
        try:
            ncrs = self.env["matiamobility.ncr"].sudo().search(
                [
                    ("decision", "=", "vendor_return"),
                    ("state", "=", "decided"),
                    "|",
                    ("picking_id", "=", receipt.id),
                    ("receipt_picking_id", "=", receipt.id),
                ]
            )
        except Exception:
            _logger.warning(
                "NCR vendor return notification skipped for %s",
                picking.name,
                exc_info=True,
            )
            return
        for ncr in ncrs:
            if ncr.return_picking_id:
                continue
            if ncr._effective_return_receipt().id != receipt.id:
                continue
            try:
                ncr._compute_execution_status()
            except Exception:
                _logger.warning(
                    "NCR execution badge refresh skipped for %s",
                    ncr.name,
                    exc_info=True,
                )
            try:
                if self._ncr_documents_done(ncr, "_receipt_return_coverage"):
                    ncr.message_post(
                        body=self.env._(
                            "Vendor return %(picking)s was validated by "
                            "%(user)s; %(ncr)s can be closed.",
                            picking=picking.name,
                            user=self.env.user.display_name,
                            ncr=ncr.name,
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
                else:
                    ncr.message_post(
                        body=self.env._(
                            "Vendor return %(picking)s was validated by "
                            "%(user)s; %(ncr)s still has open execution "
                            "documents.",
                            picking=picking.name,
                            user=self.env.user.display_name,
                            ncr=ncr.name,
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
            except Exception:
                _logger.warning(
                    "NCR vendor return notification skipped for %s",
                    ncr.name,
                    exc_info=True,
                )

    def _ncr_documents_done(self, ncr, check_method):
        """Tell whether the NCR's closing coverage check would pass.

        Only used to choose between the "can be closed" and the neutral
        chatter text; the real gate always runs at closing.

        :param ncr: the linked NCR (sudo recordset).
        :param check_method: name of the coverage check to run.
        :return: True when the check does not raise.
        """
        try:
            getattr(ncr, check_method)()
        except UserError:
            return False
        return True


class StockMoveQcQuarantineRedirect(models.Model):
    """Route planned incoming moves into QC quarantine at creation.

    Create-time only: the destination stays editable afterwards and
    the picking gate blocks validation anywhere but quarantine, so a
    manual reroute fails loudly instead of being silently reverted.
    """

    _inherit = "stock.move"

    @api.model_create_multi
    def create(self, vals_list):
        """Redirect planned receipt moves to the QC quarantine location.

        :param vals_list: move creation values.
        :return: created recordset.
        """
        self._qc_redirect_planned_moves(vals_list)
        return super().create(vals_list)

    def _qc_redirect_planned_moves(self, vals_list):
        """Rewrite stock-bound planned receipt destinations to quarantine.

        One plan search and at most one location resolve per warehouse
        cover the whole batch. Only incoming pickings that are not
        returns count, only products whose template owns an active
        inspection plan, and only destinations inside the warehouse
        stock subtree (the normal receipt targets).

        :param vals_list: move creation values (mutated in place).
        :return: None.
        """
        picking_by_id = {}
        for vals in vals_list:
            picking_id = vals.get("picking_id")
            if picking_id and picking_id not in picking_by_id:
                picking_by_id[picking_id] = self.env["stock.picking"].browse(
                    picking_id
                )
        targets = {
            picking_id: picking
            for picking_id, picking in picking_by_id.items()
            if picking.exists()
            and picking.picking_type_id.code == "incoming"
            and not picking.return_id
        }
        if not targets:
            return
        template_ids = set()
        product_by_id = {}
        for vals in vals_list:
            if vals.get("picking_id") not in targets:
                continue
            product_id = vals.get("product_id")
            if not product_id or product_id in product_by_id:
                continue
            product = self.env["product.product"].browse(product_id)
            if product.exists():
                product_by_id[product_id] = product
                template_ids.add(product.product_tmpl_id.id)
        if not template_ids:
            return
        planned_tmpl_ids = set(
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [
                    ("product_tmpl_id", "in", sorted(template_ids)),
                    ("active", "=", True),
                ]
            )
            .mapped("product_tmpl_id")
            .ids
        )
        if not planned_tmpl_ids:
            return
        stock_subtree_by_warehouse = {}
        qc_by_warehouse = {}
        for vals in vals_list:
            picking = targets.get(vals.get("picking_id"))
            if not picking:
                continue
            product = product_by_id.get(vals.get("product_id"))
            if (
                not product
                or product.product_tmpl_id.id not in planned_tmpl_ids
            ):
                continue
            dest_id = vals.get("location_dest_id")
            if not dest_id:
                continue
            warehouse = picking.picking_type_id.warehouse_id
            if not warehouse or not warehouse.exists():
                continue
            if warehouse.id not in stock_subtree_by_warehouse:
                stock_root = warehouse.lot_stock_id
                if not stock_root:
                    stock_subtree_by_warehouse[warehouse.id] = set()
                    continue
                stock_subtree_by_warehouse[warehouse.id] = set(
                    self.env["stock.location"]
                    .sudo()
                    .search([("id", "child_of", stock_root.id)])
                    .ids
                )
            if dest_id not in stock_subtree_by_warehouse[warehouse.id]:
                continue
            if warehouse.id not in qc_by_warehouse:
                qc_by_warehouse[warehouse.id] = resolve_qc_location(
                    self.env, warehouse, create=True
                )
            qc_location = qc_by_warehouse[warehouse.id]
            if qc_location:
                vals["location_dest_id"] = qc_location.id
