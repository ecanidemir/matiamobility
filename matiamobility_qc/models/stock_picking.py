# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from any stock transfer and refresh it on validation."""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..qc_location import resolve_qc_location

_logger = logging.getLogger(__name__)


def _is_unique_violation(exc):
    """Whether an exception chain carries a DB unique violation.

    Odoo 19 wraps driver errors before they reach model code, so
    class-matching alone proved unreliable live (the violation
    escaped both psycopg2 and psycopg3 handlers). The SQLSTATE
    (23505) and our index name survive wrapping in the chain.

    :param exc: the exception to inspect.
    :return: True when the chain shows a unique violation.
    """
    current = exc
    for _attempt in range(8):
        if current is None:
            return False
        if getattr(current, "pgcode", None) == "23505":
            return True
        if getattr(current, "sqlstate", None) == "23505":
            return True
        if "matiamobility_qc_check_picking_product_lot_uniq" in str(current):
            return True
        current = current.__cause__ or current.__context__
    return False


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
    x_qc_has_quarantine_stock = fields.Boolean(
        string="Has Quarantine Stock",
        compute="_compute_x_qc_has_quarantine_stock",
        store=False,
        help="This receipt holds goods in the QC quarantine location "
        "awaiting a pass release or a manager release without "
        "inspection. Technical view aid for the release button; "
        "never stored.",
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

        Every planned unit (product/lot with an active plan; tracked
        units only once a lot is assigned) gets its draft check
        through the same find-or-create pattern (as the MO button):
        the plan snapshot freezes at creation, so the
        inspector lands on checks that already show the instruction
        and criteria. A repeat click reopens the existing drafts
        instead of duplicating them; a still-draft check is synced to
        the quantity currently planned on this transfer, because a
        check created before validation freezes the demand quantity
        and a partial receipt/backorder would leave it stale. A single
        planned unit opens its
        check form directly; several units open the filtered list,
        now prefilled with one draft per planned unit (New still
        carries the picking defaults). The button stays hidden
        without a planned line; the check guards stay the enforcing
        fallback for direct RPC creates.

        :return: check form action (single unit) or checks list
            action with creation defaults (several units).
        """
        self.ensure_one()
        # Serialize find-or-create against concurrent clicks (first
        # layer; the partial unique index from the post-init hook is
        # the hard guarantee when live RPC transactions raced past
        # this lock on staging).
        self.env.cr.execute(
            "SELECT id FROM stock_picking WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        units = self._planned_qc_units()
        check_model = self.env["matiamobility.qc.check"]
        checks = []
        for unit in units:
            check = check_model.search(
                [
                    ("picking_id", "=", self.id),
                    ("product_id", "=", unit["product_id"]),
                    ("lot_id", "=", unit["lot_id"] or False),
                ],
                limit=1,
            )
            if not check:
                try:
                    with self.env.cr.savepoint():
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
                except Exception as exc:
                    if not _is_unique_violation(exc):
                        raise
                    # A concurrent click created the check first and
                    # the partial unique index rejected ours. This
                    # transaction runs REPEATABLE READ, so its
                    # snapshot cannot see the winner yet: skip the
                    # unit and fall back to the list action below,
                    # whose fresh request shows the winner's check.
                    continue
            elif check.state == "draft" and (
                check.product_uom_qty != unit["quantity"]
                or check.uom_id.id != unit["uom_id"]
            ):
                check.write(
                    {
                        "product_uom_qty": unit["quantity"],
                        "uom_id": unit["uom_id"],
                    }
                )
            checks.append(check)
        if len(units) == 1 and len(checks) == 1:
            return {
                "type": "ir.actions.act_window",
                "name": self.env._("Incoming Control"),
                "res_model": "matiamobility.qc.check",
                "res_id": checks[0].id,
                "view_mode": "form",
            }
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Incoming Controls"),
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
        lot; lot-less tracked units are skipped, in the processed
        branch as in the fallback, because a lot-less check would be
        rejected at creation. Moves without processed lines fall back
        to one lot-free row with the demand. Quantities prefer the
        done amount, falling back to the demand, so a partial receipt
        prefills what arrived.

        :return: list of dicts with product_id, lot_id (or False),
            quantity, and uom_id, ordered by product then lot.
        """
        self.ensure_one()
        if (
            self.picking_type_id.code != "incoming"
            or self.return_id
        ):
            return []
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
                    ("plan_type", "in", ("incoming", "production_control")),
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
                    if (
                        product.tracking in ("lot", "serial")
                        and not line.lot_id
                    ):
                        # No lot assigned yet: a lot-less check would
                        # be rejected at creation; wait for assignment.
                        continue
                    lot = line.lot_id.id if line.lot_id else False
                    key = (product.id, lot)
                    if key not in grouped:
                        grouped[key] = {
                            "product_id": product.id,
                            "lot_id": lot,
                            "quantity": 0.0,
                            "uom_id": product.uom_id.id,
                        }
                    grouped[key]["quantity"] += (
                        line.product_uom_id._compute_quantity(
                            line.quantity, product.uom_id
                        )
                    )
            else:
                if product.tracking in ("lot", "serial"):
                    # No lot assigned yet: a lot-less check would be
                    # rejected at creation; wait for assignment.
                    continue
                qty = move.product_uom._compute_quantity(
                    move.quantity or move.product_uom_qty, product.uom_id
                )
                if not qty:
                    continue
                key = (product.id, False)
                if key not in grouped:
                    grouped[key] = {
                        "product_id": product.id,
                        "lot_id": False,
                        "quantity": 0.0,
                        "uom_id": product.uom_id.id,
                    }
                grouped[key]["quantity"] += qty
        return [
            grouped[key]
            for key in sorted(grouped, key=lambda k: (k[0], k[1] or 0))
        ]

    @api.depends(
        "move_ids.product_id",
        "move_line_ids.product_id",
        "picking_type_id.code",
        "return_id",
    )
    def _compute_x_has_qc_plan(self):
        """Flag transfers with at least one planned product line.

        The QC button shows when any move or move line product has an
        active plan; hiding is display-only, the check guards stay the
        enforcing fallback.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"].sudo()
        for picking in self:
            if (
                picking.picking_type_id.code != "incoming"
                or picking.return_id
            ):
                picking.x_has_qc_plan = False
                continue
            templates = (
                picking.move_ids.mapped("product_id.product_tmpl_id")
                | picking.move_line_ids.mapped("product_id.product_tmpl_id")
            )
            picking.x_has_qc_plan = bool(
                templates
                and plan_model.search(
                    [
                        ("product_tmpl_id", "in", templates.ids),
                        ("active", "=", True),
                        (
                            "plan_type",
                            "in",
                            ("incoming", "production_control"),
                        ),
                    ],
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

    @api.depends(
        "state",
        "picking_type_id.code",
        "picking_type_id.warehouse_id",
        "move_line_ids.quantity",
        "move_line_ids.location_dest_id",
    )
    def _compute_x_qc_has_quarantine_stock(self):
        """Flag done receipts still holding goods in QC quarantine.

        The release button shows only then: a done incoming receipt
        with processed lines whose destination is the warehouse QC
        location. Resolution never creates the location on this read
        path.

        :return: None (writes computed fields).
        """
        for picking in self:
            picking.x_qc_has_quarantine_stock = False
            if (
                picking.state != "done"
                or picking.picking_type_id.code != "incoming"
            ):
                continue
            warehouse = picking.picking_type_id.warehouse_id
            if not warehouse or not warehouse.exists():
                continue
            qc_location = resolve_qc_location(
                self.env, warehouse, create=False
            )
            if not qc_location:
                continue
            picking.x_qc_has_quarantine_stock = bool(
                picking.move_line_ids.filtered(
                    lambda ml: ml.quantity
                    and ml.location_dest_id.id == qc_location.id
                )
            )

    def _qc_quarantine_line_groups(self, qc_location, product=None, lot=None):
        """Group this receipt's done QC-location lines by product/lot.

        :param qc_location: ``stock.location`` record of quarantine.
        :param product: optional ``product.product`` to limit to.
        :param lot: optional ``stock.lot`` to limit to.
        :return: list of dicts with product, lot (record or empty),
            total qty in the product UoM, and per-line
            (lot, qty, package) triples. The group key stays
            (product, lot): the same lot split over several packages
            keeps one triple per receipt line, and the release
            builder opens one move line per triple, so package
            fidelity survives without widening the key.
        """
        self.ensure_one()
        lines = self.move_line_ids.filtered(
            lambda ml: ml.quantity
            and ml.location_dest_id.id == qc_location.id
            and (not product or ml.product_id == product)
            and (not lot or ml.lot_id == lot)
        )
        groups = {}
        for line in lines:
            base_uom = line.product_id.uom_id
            qty = line.product_uom_id._compute_quantity(
                line.quantity or 0.0, base_uom
            )
            if not qty:
                continue
            key = (line.product_id.id, line.lot_id.id or False)
            group = groups.setdefault(
                key,
                {
                    "product": line.product_id,
                    "lot": line.lot_id,
                    "qty": 0.0,
                    "lines": [],
                },
            )
            group["qty"] += qty
            group["lines"].append(
                (line.lot_id, qty, line.result_package_id or line.package_id)
            )
        # Net out what a validated QC release of this receipt already
        # moved out (pass origins "<receipt> / <check>", manual origin
        # "<receipt> / MANUAL-RELEASE"): this receipt's done lines are
        # historical and never shrink, so without netting a second
        # release path (manual after pass, pass after manual) would
        # rebuild quantities that are no longer in quarantine.
        escaped_name = (
            self.name.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        done_releases = self.env["stock.picking"].sudo().search(
            [
                ("origin", "like", escaped_name + " / %"),
                ("company_id", "=", self.company_id.id),
                ("state", "=", "done"),
            ]
        )
        released = {}
        for rel_line in done_releases.mapped("move_line_ids"):
            if not rel_line.quantity:
                continue
            rel_key = (rel_line.product_id.id, rel_line.lot_id.id or False)
            released[rel_key] = released.get(rel_key, 0.0) + (
                rel_line.product_uom_id._compute_quantity(
                    rel_line.quantity, rel_line.product_id.uom_id
                )
            )
        # NCR segregations of this receipt's checks also leave QC
        # without a release picking; net them too or a later manual
        # release rebuilds segregated quantities and faults with
        # "Not enough stock" (live repro on a fail-segregated lot).
        linked_checks = self.env["matiamobility.qc.check"].sudo().search(
            [("picking_id", "=", self.id)]
        )
        seg_moves = linked_checks.mapped(
            "ncr_ids.line_ids.segregate_move_id"
        ).filtered(
            lambda move: move.state == "done"
            and move.location_id.id == qc_location.id
        )
        for seg_line in seg_moves.mapped("move_line_ids"):
            if not seg_line.quantity:
                continue
            seg_key = (seg_line.product_id.id, seg_line.lot_id.id or False)
            released[seg_key] = released.get(seg_key, 0.0) + (
                seg_line.product_uom_id._compute_quantity(
                    seg_line.quantity, seg_line.product_id.uom_id
                )
            )
        for key, group in list(groups.items()):
            to_net = released.get(key, 0.0)
            if not to_net:
                continue
            kept_lines = []
            for lot, qty, package in group["lines"]:
                if to_net <= 0:
                    kept_lines.append((lot, qty, package))
                    continue
                take = min(qty, to_net)
                to_net -= take
                if qty - take > 0:
                    # The remainder stays in its package; the moved
                    # portion necessarily loses the package identity.
                    kept_lines.append((lot, qty - take, package))
            group["lines"] = kept_lines
            group["qty"] = sum(
                line_qty for _lot, line_qty, _pkg in kept_lines
            )
            if not group["qty"]:
                del groups[key]
        return list(groups.values())

    def _qc_build_release_picking(self, groups, origin):
        """Create the draft QC-to-stock release picking for line groups.

        Destinations come from the warehouse putaway strategies
        (``_get_putaway_strategy`` on the stock root), so a ruled
        product lands on its shelf, never the stock root itself. The
        picking starts as a draft; callers validate it automatically
        (the pass attempt helper / the manual release action) and
        retain the draft for the warehouse when validation fails.

        :param groups: output of ``_qc_quarantine_line_groups``.
        :param origin: picking origin (idempotency key, unique per
            release reason).
        :return: the release ``stock.picking``, or an empty
            recordset when no internal operation type exists.
        """
        self.ensure_one()
        warehouse = self.picking_type_id.warehouse_id
        qc_location = resolve_qc_location(self.env, warehouse, create=False)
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
                origin,
                warehouse.display_name,
            )
            return self.browse(), ""
        stock_root = warehouse.lot_stock_id
        move_vals = []
        dest_names = []
        # Core refuses to split one package into two locations, so
        # the result package is kept only when the whole package
        # content at QC moves; a partial line unpacks at the
        # destination and the remainder keeps the package in
        # quarantine. Totals are measured on the quants actually at
        # QC (not on these post-cap release lines, which would
        # always equal themselves).
        package_totals = {}
        for group in groups:
            for _lot, _line_qty, package in group["lines"]:
                if package and package.id not in package_totals:
                    quants = self.env["stock.quant"].sudo().search(
                        [
                            ("package_id", "=", package.id),
                            ("location_id", "=", qc_location.id),
                            ("quantity", ">", 0),
                        ]
                    )
                    package_totals[package.id] = sum(
                        quants.mapped("quantity")
                    )
        for group in groups:
            product = group["product"]
            base_uom = product.uom_id
            dest = stock_root.sudo()._get_putaway_strategy(
                product, group["qty"]
            )
            if not dest:
                dest = stock_root
            dest_names.append(dest.display_name)
            move_vals.append(
                {
                    "product_id": product.id,
                    # Moves must carry the receipt company: without it
                    # they fall back to the env company and the
                    # negative-stock guard filters out this company's
                    # quants (live WHUS release 2208: move company 1
                    # vs picking/quant company 2).
                    "company_id": self.company_id.id,
                    "product_uom_qty": group["qty"],
                    "product_uom": base_uom.id,
                    "location_id": qc_location.id,
                    "location_dest_id": dest.id,
                    "move_line_ids": [
                        (
                            0,
                            0,
                            {
                                "product_id": product.id,
                                "lot_id": lot.id or False,
                                "package_id": package.id or False,
                                "result_package_id": (
                                    package.id or False
                                )
                                if package
                                and abs(qty - package_totals.get(package.id, 0.0))
                                < 1e-9
                                else False,
                                "quantity": qty,
                                "product_uom_id": base_uom.id,
                                "location_id": qc_location.id,
                                "location_dest_id": dest.id,
                            },
                        )
                        for lot, qty, package in group["lines"]
                    ],
                }
            )
        # Moves are created directly (not nested in the picking
        # create): nested move_line_ids commands are not reliably
        # materialized by picking creation in this core version —
        # direct move creation keeps the lot lines verbatim.
        release = self.env["stock.picking"].sudo().create(
            {
                "picking_type_id": internal_type.id,
                "location_id": qc_location.id,
                "location_dest_id": stock_root.id,
                "origin": origin,
                "company_id": self.company_id.id,
            }
        )
        for vals in move_vals:
            vals["picking_id"] = release.id
            # move_line.picking_id is a plain stored field (not
            # related): core flows set it explicitly, x2many-created
            # lines do not get it for free.
            for command in vals.get("move_line_ids") or []:
                if (
                    isinstance(command, (list, tuple))
                    and len(command) == 3
                    and isinstance(command[2], dict)
                ):
                    command[2]["picking_id"] = release.id
            self.env["stock.move"].sudo().create(vals)
        return release, ", ".join(sorted(set(dest_names)))

    def _qc_create_release_transfer(self, check):
        """Create the draft quarantine-to-stock release for a passed check.

        Called from the check finish write when a receipt check passes.
        Only goods physically sitting in quarantine release; a receipt
        whose lines are not there (legacy direct-to-stock receipts)
        has nothing to release and is skipped. The origin
        ``<receipt> / <check>`` makes creation idempotent per check.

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
                [
                    ("origin", "=", origin),
                    ("company_id", "=", self.company_id.id),
                    ("state", "!=", "cancel"),
                ],
                limit=1,
            )
        )
        if existing:
            return existing
        if self.state != "done":
            _logger.info(
                "QC release for %s skipped: receipt %s is %s, not "
                "validated yet",
                check.name,
                self.name,
                self.state,
            )
            return empty
        groups = self._qc_quarantine_line_groups(
            qc_location, product=check.product_id, lot=check.lot_id or None
        )
        if not groups:
            _logger.warning(
                "QC release for %s skipped: no quarantined lines for "
                "this check on %s",
                check.name,
                self.name,
            )
            return empty
        product = check.product_id
        releasable = (check.uom_id or product.uom_id)._compute_quantity(
            check.product_uom_qty or 0.0, product.uom_id
        )
        if releasable <= 0:
            _logger.warning(
                "QC release for %s skipped: checked quantity %s for "
                "product %s leaves nothing releasable on %s",
                check.name,
                check.product_uom_qty,
                product.display_name,
                self.name,
            )
            return empty
        physical = sum(group["qty"] for group in groups)
        if physical > releasable:
            _logger.info(
                "QC release for %s capped: physical quarantine qty %s "
                "exceeds checked releasable qty %s; only the checked "
                "quantity releases from %s",
                check.name,
                physical,
                releasable,
                self.name,
            )
            remaining = releasable
            capped_groups = []
            for group in groups:
                if remaining <= 0:
                    break
                take = min(group["qty"], remaining)
                lines = []
                lines_remaining = take
                for lot, qty, package in group["lines"]:
                    if lines_remaining <= 0:
                        break
                    line_qty = min(qty, lines_remaining)
                    if line_qty > 0:
                        lines.append((lot, line_qty, package))
                        lines_remaining -= line_qty
                if lines:
                    capped = dict(group)
                    capped["qty"] = take
                    capped["lines"] = lines
                    capped_groups.append(capped)
                remaining -= take
            groups = capped_groups
            if not groups:
                _logger.warning(
                    "QC release for %s skipped: checked quantity %s "
                    "leaves no releasable lines on %s",
                    check.name,
                    releasable,
                    self.name,
                )
                return empty
        release, _dest_names = self._qc_build_release_picking(groups, origin)
        if not release:
            return empty
        return release

    def _qc_post_pass_release_note(self, record, body):
        """Post a pass-release outcome note without ever raising.

        The receipt note is the audit trail for the release; the check
        note is best-effort because a finished check rejects writes, so
        a blocked note is logged and skipped instead of rolling back
        the release attempt that produced it.

        :param record: ``stock.picking`` or ``matiamobility.qc.check``.
        :param body: already translated note body.
        :return: None.
        """
        try:
            with self.env.cr.savepoint():
                record.message_post(
                    body=body, subtype_xmlid="mail.mt_note"
                )
        except Exception:
            _logger.warning(
                "QC release note skipped for %s %s",
                record._name,
                record.display_name,
                exc_info=True,
            )

    def _qc_attempt_pass_release(self, check):
        """Create and validate the release of a passing check.

        Shared by the check finish hook and the receipt validation
        retry: creation and validation each run in a savepoint, and
        the outcome note on this receipt and on the check is posted
        only after the real validation result is known, so the
        chatter never claims an automatic validation that did not
        happen. A failed validation keeps the draft release for the
        warehouse; failures are logged and noted, never raised.

        :param check: the finished, passing ``matiamobility.qc.check``.
        :return: the release ``stock.picking``, or an empty
            recordset when nothing was created.
        """
        self.ensure_one()
        empty = self.browse()
        try:
            with self.env.cr.savepoint():
                release = self._qc_create_release_transfer(check)
        except Exception:
            _logger.warning(
                "QC release transfer creation failed for %s",
                check.name,
                exc_info=True,
            )
            body = self.env._(
                "QC check %(check)s passed, but its release transfer "
                "could not be created automatically; please release "
                "the quarantined goods manually.",
                check=check.name,
            )
            self._qc_post_pass_release_note(self, body)
            self._qc_post_pass_release_note(check, body)
            return empty
        if not release:
            if self.state == "done":
                body = self.env._(
                    "QC check %(check)s passed, but its release transfer "
                    "could not be created automatically; please release "
                    "the quarantined goods manually.",
                    check=check.name,
                )
                self._qc_post_pass_release_note(self, body)
                self._qc_post_pass_release_note(check, body)
            return empty
        was_done = release.state == "done"
        if release.state not in ("done", "cancel"):
            try:
                with self.env.cr.savepoint():
                    release.button_validate()
            except Exception:
                _logger.warning(
                    "QC release transfer validation failed for %s",
                    check.name,
                    exc_info=True,
                )
            release.invalidate_recordset()
        if release.state == "done":
            dest_names = ", ".join(
                sorted(
                    set(
                        release.move_ids.mapped(
                            "location_dest_id"
                        ).mapped("display_name")
                    )
                )
            )
            body = self.env._(
                "QC check %(check)s passed; release transfer %(transfer)s "
                "to %(location)s created and validated automatically.",
                check=check.name,
                transfer=release.name,
                location=dest_names,
            )
            if not was_done:
                self._qc_post_pass_release_note(self, body)
                self._qc_post_pass_release_note(check, body)
        elif release.state != "cancel":
            body = self.env._(
                "QC check %(check)s passed, but release transfer "
                "%(transfer)s could not be validated automatically; "
                "the draft release stays in Quality Control for the "
                "warehouse to validate.",
                check=check.name,
                transfer=release.name,
            )
            self._qc_post_pass_release_note(self, body)
            self._qc_post_pass_release_note(check, body)
        return release

    def _qc_retry_pass_releases(self):
        """Attempt releases for done passing checks not yet released.

        A check finished before its receipt validated cannot release
        anything (the goods are not in quarantine yet), so receipt
        validation retries it here: every finished passing check of
        this receipt without a done release gets one attempt in its
        own savepoint, so one bad check cannot break the validation
        that just succeeded.

        :return: None.
        """
        self.ensure_one()
        if (
            self.state != "done"
            or self.picking_type_id.code != "incoming"
            or self.return_id
        ):
            return
        checks = self.env["matiamobility.qc.check"].sudo().search(
            [
                ("picking_id", "=", self.id),
                ("state", "=", "done"),
                ("verdict", "=", "pass"),
            ]
        )
        for check in checks:
            origin = "%s / %s" % (self.name, check.name)
            existing = (
                self.env["stock.picking"]
                .sudo()
                .search(
                    [
                        ("origin", "=", origin),
                        ("company_id", "=", self.company_id.id),
                        ("state", "!=", "cancel"),
                    ],
                    limit=1,
                )
            )
            if existing and existing.state == "done":
                continue
            try:
                with self.env.cr.savepoint():
                    self._qc_attempt_pass_release(check)
            except Exception:
                _logger.warning(
                    "QC pass release retry skipped for %s on %s",
                    check.name,
                    self.name,
                    exc_info=True,
                )

    def _qc_post_manual_release_notes(self, release, validated):
        """Note a manual no-inspection release on every visible record.

        The outcome (validated automatically vs left as draft) is
        stated as it actually happened, on the release transfer, on
        this source receipt and on every linked QC check. Each note
        is best-effort: a failed note is logged and skipped, never
        allowed to fail the release itself.

        :param release: the manual release ``stock.picking``.
        :param validated: whether the release validated during this
            call.
        :return: None.
        """
        user = self.env.user.display_name
        dest_names = ", ".join(
            sorted(
                set(
                    release.move_ids.mapped("location_dest_id").mapped(
                        "display_name"
                    )
                )
            )
        )
        if not dest_names:
            dest_names = release.location_dest_id.display_name
        if validated:
            release_body = self.env._(
                "Released from quarantine without inspection by "
                "%(user)s from %(receipt)s to %(destinations)s; "
                "validated automatically.",
                user=user,
                receipt=self.name,
                destinations=dest_names,
            )
            receipt_body = self.env._(
                "Quarantine released without inspection by %(user)s; "
                "release transfer %(transfer)s to %(destinations)s "
                "validated automatically.",
                user=user,
                transfer=release.name,
                destinations=dest_names,
            )
            check_body = self.env._(
                "Quarantined goods of this check were released to "
                "stock without inspection by %(user)s; release "
                "transfer %(transfer)s to %(destinations)s validated "
                "automatically.",
                user=user,
                transfer=release.name,
                destinations=dest_names,
            )
        else:
            release_body = self.env._(
                "Released from quarantine without inspection by "
                "%(user)s from %(receipt)s to %(destinations)s; "
                "validation failed, the draft transfer stays for "
                "the warehouse to validate.",
                user=user,
                receipt=self.name,
                destinations=dest_names,
            )
            receipt_body = self.env._(
                "Quarantine released without inspection by %(user)s; "
                "release transfer %(transfer)s to %(destinations)s "
                "was created as a draft because automatic validation "
                "failed; the warehouse must validate it manually.",
                user=user,
                transfer=release.name,
                destinations=dest_names,
            )
            check_body = self.env._(
                "Quarantined goods of this check were released to "
                "stock without inspection by %(user)s; release "
                "transfer %(transfer)s to %(destinations)s left as "
                "draft for the warehouse to validate.",
                user=user,
                transfer=release.name,
                destinations=dest_names,
            )
        self._qc_post_pass_release_note(release, release_body)
        self._qc_post_pass_release_note(self, receipt_body)
        checks = self.env["matiamobility.qc.check"].sudo().search(
            [("picking_id", "=", self.id)]
        )
        for check in checks:
            self._qc_post_pass_release_note(check, check_body)

    def action_qc_release_quarantine(self):
        """Release quarantined goods to stock without an inspection.

        The sanctioned skip path: for products whose inspection step
        is deliberately bypassed — including plans deactivated after
        the receipt already landed in quarantine, where no check can
        pass any more. NCR managers only, on incoming receipts only;
        creates the putaway release, validates it automatically and
        notes the actual outcome on the release transfer, on this
        receipt and on every linked check. Idempotent per receipt: a
        repeat call on an already validated release just reopens it,
        while a still-draft release gets another validation attempt.

        :raises UserError: for non-managers, for non-incoming or
            return transfers, or when nothing sits in quarantine on
            this receipt.
        :return: window action opening the release transfer.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only an NCR Manager can release quarantined goods "
                    "without inspection."
                )
            )
        if self.picking_type_id.code != "incoming" or self.return_id:
            raise UserError(
                self.env._(
                    "Quarantined goods can only be released from an "
                    "incoming receipt."
                )
            )
        if self.state != "done":
            raise UserError(
                self.env._(
                    "No quarantined stock on %(picking)s to release.",
                    picking=self.display_name,
                )
            )
        warehouse = self.picking_type_id.warehouse_id
        qc_location = (
            resolve_qc_location(self.env, warehouse, create=False)
            if warehouse and warehouse.exists()
            else self.env["stock.location"].browse()
        )
        origin = "%s / MANUAL-RELEASE" % self.name
        existing = (
            self.env["stock.picking"]
            .sudo()
            .search(
                [
                    ("origin", "=", origin),
                    ("company_id", "=", self.company_id.id),
                    ("state", "!=", "cancel"),
                ],
                limit=1,
            )
        )
        transitioned = False
        if existing:
            release = existing
        else:
            groups = (
                self._qc_quarantine_line_groups(qc_location)
                if qc_location
                else []
            )
            if not groups:
                raise UserError(
                    self.env._(
                        "No quarantined stock on %(picking)s to release.",
                        picking=self.display_name,
                    )
                )
            release, _dest_names = self._qc_build_release_picking(
                groups, origin
            )
            if not release:
                raise UserError(
                    self.env._(
                        "No quarantined stock on %(picking)s to release.",
                        picking=self.display_name,
                    )
                )
            transitioned = True
        if release.state not in ("done", "cancel"):
            transitioned = True
            try:
                with self.env.cr.savepoint():
                    release.button_validate()
            except Exception:
                _logger.exception(
                    "Manual quarantine release validation failed for %s",
                    release.name,
                )
            release.invalidate_recordset()
        if transitioned and release.state != "cancel":
            self._qc_post_manual_release_notes(
                release, release.state == "done"
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Release Transfer"),
            "res_model": "stock.picking",
            "res_id": release.id,
            "view_mode": "form",
        }

    @api.model_create_multi
    def create(self, vals_list):
        """Create transfers, then reroute planned receipt moves to QC.

        Safety net behind the move-create redirect: nested picking
        creation may not inject ``picking_id`` into move values before
        ``stock.move.create`` runs (core-version dependent), so after
        creation any planned incoming move — or its lines — still
        bound for the stock subtree is rerouted to quarantine here.
        Later manual destination edits stay the user's choice; the
        gate enforces at validation.

        :param vals_list: picking creation values.
        :return: created recordset.
        """
        pickings = super().create(vals_list)
        pickings._qc_fix_planned_dests()
        return pickings

    def _qc_fix_planned_dests(self):
        """Reroute stock-bound planned moves/lines of new receipts to QC.

        :return: None.
        """
        targets = self.filtered(
            lambda p: p.picking_type_id.code == "incoming" and not p.return_id
        )
        if not targets:
            return
        templates = set()
        for picking in targets:
            templates.update(
                picking.move_ids.mapped("product_id.product_tmpl_id").ids
            )
        if not templates:
            return
        planned_tmpl_ids = set(
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [
                    ("product_tmpl_id", "in", sorted(templates)),
                    ("active", "=", True),
                    ("plan_type", "in", ("incoming", "production_control")),
                ]
            )
            .mapped("product_tmpl_id")
            .ids
        )
        if not planned_tmpl_ids:
            return
        per_warehouse = {}
        for picking in targets:
            warehouse = picking.picking_type_id.warehouse_id
            if not warehouse or not warehouse.exists():
                continue
            if warehouse.id not in per_warehouse:
                stock_root = warehouse.lot_stock_id
                if not stock_root:
                    per_warehouse[warehouse.id] = (set(), False)
                    continue
                subtree = set(
                    self.env["stock.location"]
                    .sudo()
                    .search([("id", "child_of", stock_root.id)])
                    .ids
                )
                qc_location = resolve_qc_location(
                    self.env, warehouse, create=True
                )
                per_warehouse[warehouse.id] = (
                    subtree,
                    qc_location.id or False,
                )
            subtree, qc_location_id = per_warehouse[warehouse.id]
            if not qc_location_id:
                continue
            for move in picking.move_ids.filtered(
                lambda m: m.product_id
                and m.product_id.product_tmpl_id.id in planned_tmpl_ids
            ):
                if (
                    move.location_dest_id.id in subtree
                    and move.location_dest_id.id != qc_location_id
                ):
                    # System reroute, not the creator's intent: sudo so
                    # a purchase-only creator cannot fail the whole
                    # receipt create on stock-move write ACLs.
                    move.sudo().write(
                        {"location_dest_id": qc_location_id}
                    )
                for line in move.move_line_ids:
                    if (
                        line.location_dest_id.id in subtree
                        and line.location_dest_id.id != qc_location_id
                    ):
                        line.sudo().write(
                            {"location_dest_id": qc_location_id}
                        )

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
        # Snapshot execution statuses BEFORE validation: the stored
        # compute may already refresh during the validation flush,
        # and the post-validation hooks need the pre-change value
        # to fire the changed-to notification exactly once.
        old_statuses = self._ncr_exec_old_statuses()
        res = super()._action_done()
        # Backorder split moves recompute their destination from the
        # backorder picking header (stock root) when their picking_id
        # changes, losing the quarantine routing of the original
        # move. Reroute them (and their lines) back to quarantine.
        (self | self.mapped("backorder_ids"))._qc_fix_planned_dests()
        for picking in self:
            self._notify_decision_transfer(picking, old_statuses)
            self._notify_receipt_return(picking, old_statuses)
            # A passing check finished before this validation could
            # not release yet; retry it now that the goods sit in
            # quarantine. Destinations are final (_qc_fix_planned_dests
            # ran above); failures are logged per check, never raised.
            try:
                picking._qc_retry_pass_releases()
            except Exception:
                _logger.warning(
                    "QC pass release retry skipped for %s",
                    picking.name,
                    exc_info=True,
                )
        return res

    def _ncr_exec_old_statuses(self):
        """Snapshot execution_status of NCRs this validation touches.

        Covers decision-transfer NCRs (header link and backorder
        origin) and receipt-based vendor-return NCRs (source
        receipt). On failure the snapshot is empty and the hooks
        fall back to the current status, so nothing fires spuriously.

        :return: dict mapping NCR id to its execution_status.
        """
        try:
            pickings = self | self.mapped("backorder_ids")
            ncrs = self.env["matiamobility.ncr"].sudo().search(
                [
                    ("return_picking_id", "in", pickings.ids),
                    ("state", "=", "decided"),
                ]
            )
            origins = [o for o in pickings.mapped("origin") if o]
            if origins:
                ncrs |= self.env["matiamobility.ncr"].sudo().search(
                    [
                        ("name", "in", origins),
                        ("state", "=", "decided"),
                    ]
                )
            receipt_ids = [
                r.id
                for r in pickings.mapped("return_id")
                if r and r.picking_type_id.code == "incoming"
            ]
            if receipt_ids:
                ncrs |= self.env["matiamobility.ncr"].sudo().search(
                    [
                        ("decision", "=", "vendor_return"),
                        ("state", "=", "decided"),
                        "|",
                        ("picking_id", "in", receipt_ids),
                        ("receipt_picking_id", "in", receipt_ids),
                    ]
                )
            return {ncr.id: ncr.execution_status for ncr in ncrs}
        except Exception:
            _logger.warning(
                "NCR execution status snapshot skipped", exc_info=True
            )
            return {}

    def _notify_decision_transfer(self, picking, old_statuses=None):
        """Refresh the NCR that owns this decision transfer.

        :param picking: the just validated transfer.
        :param old_statuses: pre-validation execution_status by NCR id.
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
                ncr._notify_exec_change(
                    (old_statuses or {}).get(ncr.id, ncr.execution_status),
                    ncr.execution_status,
                )
            except Exception:
                _logger.warning(
                    "NCR execution status notification skipped for %s",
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

    def _notify_receipt_return(self, picking, old_statuses=None):
        """Refresh the receipt-based vendor return NCRs.

        A return picking carries ``return_id`` pointing at its source
        receipt; only incoming receipts run the NCR vendor-return flow.

        :param picking: the just validated transfer.
        :param old_statuses: pre-validation execution_status by NCR id.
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
                ncr._notify_exec_change(
                    (old_statuses or {}).get(ncr.id, ncr.execution_status),
                    ncr.execution_status,
                )
            except Exception:
                _logger.warning(
                    "NCR execution status notification skipped for %s",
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
                    ("plan_type", "in", ("incoming", "production_control")),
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
                # Nested move lines bound for stock must follow the
                # move: quant destinations come from the lines, so
                # rewriting only the move would strand them in stock.
                for command in vals.get("move_line_ids") or []:
                    if (
                        isinstance(command, (list, tuple))
                        and len(command) == 3
                        and isinstance(command[2], dict)
                        and command[2].get("location_dest_id")
                        in stock_subtree_by_warehouse[warehouse.id]
                    ):
                        command[2]["location_dest_id"] = qc_location.id
