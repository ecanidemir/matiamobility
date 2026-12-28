# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Mandatory QC gate: block receipt validation / MO close without a finished QC.

Receipts: a planned line (its template owns an active inspection plan)
validates only into the warehouse QC quarantine location (outside the
stock subtree); validating straight into stock is structurally blocked
for every user. Inspection then runs on the quarantined goods — a pass
releases them through the putaway-target transfer, a fail through the
NCR flow. Manufacturing orders keep the coverage rule: they close only
with a finished, passing inspection whose quantity covers the produced
quantity (a failed inspection bridges only through its closed NCR
lineage); NCR managers may pass anyway there, leaving a chatter note.
Lines without a plan pass freely; outgoing transfers are out of scope.
"""

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero

from ..qc_location import resolve_qc_location


def _decide_unit(checks, bridged_check_ids):
    """Decide one planned unit (product, or product/lot) from its checks.

    Pure helper (no Odoo access): ``checks`` is a list of
    ``(check_id, state, verdict)`` tuples, ``bridged_check_ids`` holds the
    failed-check ids covered by a closed concession NCR.

    :param checks: inspection checks recorded for the unit.
    :param bridged_check_ids: failed checks resolved by a closed NCR.
    :return: ``(status, check_id_or_None)`` with status one of ``pass``,
        ``concession``, ``open``, ``missing`` or ``failed``.
    """
    done = [(cid, verdict) for cid, state, verdict in checks if state == "done"]
    for cid, verdict in done:
        if verdict == "pass":
            return ("pass", cid)
    for cid, verdict in done:
        if cid in bridged_check_ids:
            return ("concession", cid)
    if done:
        return ("failed", done[0][0])
    if checks:
        return ("open", checks[0][0])
    return ("missing", None)


def _covered_qty(checks_qty, bridged_check_ids):
    """Sum the covering inspection quantity of one unit (base UoM).

    Pure helper (no Odoo access): only finished passes and bridged
    (concession) failures count; drafts and unbridged failures count zero.
    Quantities must already be converted to a common UoM by the caller.

    :param checks_qty: list of ``(check_id, state, verdict, qty_base)``.
    :param bridged_check_ids: failed checks resolved by a closed NCR.
    :return: covered quantity as float.
    """
    total = 0.0
    for cid, state, verdict, qty in checks_qty:
        if state != "done":
            continue
        if verdict == "pass":
            total += qty or 0.0
        elif cid in bridged_check_ids:
            total += qty or 0.0
    return total


def _decide_unit_qty(checks_qty, bridged_check_ids, required_qty, rounding):
    """Decide one planned unit with quantity coverage (pure, no Odoo access).

    Presence comes from :func:`_decide_unit`; a passing presence still
    blocks with ``short`` when the covered quantity is below the required
    document quantity. Partial receipts pass naturally because the required
    quantity is the validated (done) amount, so a backorder carries its own
    remainder with its own new check.

    :param checks_qty: list of ``(check_id, state, verdict, qty_base)``.
    :param bridged_check_ids: failed checks resolved by a closed NCR.
    :param required_qty: document quantity in the same base UoM.
    :param rounding: UoM rounding for the near-equal tolerance.
    :return: ``(status, check_id_or_None, covered_qty, missing_qty)`` with
        status one of ``pass``, ``concession``, ``short``, ``open``,
        ``missing`` or ``failed``.
    """
    presence = [(cid, state, verdict) for cid, state, verdict, _qty in checks_qty]
    status, ref = _decide_unit(presence, bridged_check_ids)
    covered = _covered_qty(checks_qty, bridged_check_ids)
    rounding = rounding or 0.01
    if status in ("pass", "concession"):
        if covered >= required_qty or float_is_zero(
            required_qty - covered, precision_rounding=rounding
        ):
            return (status, ref, covered, 0.0)
        return ("short", ref, covered, required_qty - covered)
    missing = required_qty - covered if required_qty > covered else 0.0
    return (status, ref, covered, missing)


def _lineage_covered_check_ids(env, specs):
    """List the failed checks their closed NCR lineage fully covers.

    The lineage of a check is every closed, stock-tracking NCR pointing
    at it — the parent plus its split children (children inherit the
    check link) — except a closed split parent (its quantities live on
    the children; counting it too would double them). Returns and
    vendor returns count whole; scraps count (destroyed units are
    accounted for, not missing); rework counts only with a passing
    verdict (pass or conditional), like the concession it records.
    Lines convert to the product base UoM and must match the check's
    product (and lot, unless the caller pools lots); a check is
    covered only when its matched lineage total reaches the check
    quantity, so a partial NCR no longer bridges the whole check.

    :param env: Odoo environment.
    :param specs: list of ``(check_id, product_id, lot_id_or_False,
        qty_base, match_lot)``; ``match_lot`` False pools every lot
        (MO checks carry no lot).
    :return: set of covered check ids.
    """
    wanted = [spec[0] for spec in specs]
    ncr_rows = (
        env["matiamobility.ncr"]
        .sudo()
        .search_read(
            [("qc_check_id", "in", wanted), ("state", "=", "closed")],
            ["qc_check_id", "decision", "rework_verdict", "track_stock"],
        )
    )
    lineage_of = {}
    for row in ncr_rows:
        if not row.get("track_stock"):
            continue
        decision = row.get("decision")
        if decision == "split":
            continue
        if decision == "rework" and row.get("rework_verdict") not in (
            "pass",
            "conditional",
        ):
            continue
        if decision not in (
            "return_stock",
            "scrap",
            "vendor_return",
            "rework",
        ):
            continue
        lineage_of[row["id"]] = row["qc_check_id"][0]
    if not lineage_of:
        return set()
    line_rows = (
        env["matiamobility.ncr.line"]
        .sudo()
        .search_read(
            [("ncr_id", "in", list(lineage_of))],
            ["ncr_id", "product_id", "lot_id", "product_uom_qty", "uom_id"],
        )
    )
    product_ids = {row["product_id"][0] for row in line_rows}
    bases = {
        product.id: product.uom_id
        for product in env["product.product"].browse(list(product_ids))
    }
    line_uom_ids = {
        row["uom_id"][0] for row in line_rows if row.get("uom_id")
    }
    line_uoms = (
        {unit.id: unit for unit in env["uom.uom"].browse(list(line_uom_ids))}
        if line_uom_ids
        else {}
    )
    totals = {}
    for row in line_rows:
        product_id = row["product_id"][0]
        base = bases.get(product_id)
        if not base:
            continue
        line_uom = line_uoms.get(row["uom_id"][0] if row.get("uom_id") else False)
        qty = row["product_uom_qty"] or 0.0
        qty_base = (
            line_uom._compute_quantity(qty, base) if line_uom else qty
        )
        key = (
            lineage_of[row["ncr_id"][0]],
            product_id,
            row["lot_id"][0] if row["lot_id"] else False,
        )
        totals[key] = totals.get(key, 0.0) + qty_base
    covered = set()
    for check_id, product_id, lot_id, qty_base, match_lot in specs:
        if qty_base <= 0:
            continue
        if match_lot:
            total = totals.get((check_id, product_id, lot_id), 0.0)
        else:
            total = sum(
                qty
                for (cid, pid, _lot), qty in totals.items()
                if cid == check_id and pid == product_id
            )
        base = bases.get(product_id)
        rounding = (base.rounding if base else 0.01) or 0.01
        if total >= qty_base or float_is_zero(
            qty_base - total, precision_rounding=rounding
        ):
            covered.add(check_id)
    return covered


class StockPickingQcGate(models.Model):
    """Compute the QC blockers of a transfer (server-side, batched reads)."""

    _inherit = "stock.picking"

    def _qc_gate_is_execution_doc(self):
        """Tell whether this transfer executes an NCR decision (gate-exempt).

        Decision transfers (``return_picking_id``) and receipt returns that
        run a decided vendor return are the NCR's own hands; gating them
        would deadlock the flow the NCR was opened for.

        :return: True when the transfer must skip the gate.
        """
        self.ensure_one()
        ncr_model = self.env["matiamobility.ncr"].sudo()
        if ncr_model.search_count(
            [
                ("return_picking_id", "=", self.id),
                ("state", "in", ("decided", "closed")),
            ],
            limit=1,
        ):
            return True
        if self.return_id and ncr_model.search_count(
            [
                ("picking_id", "=", self.return_id.id),
                ("decision", "=", "vendor_return"),
                ("state", "in", ("decided", "closed")),
            ],
            limit=1,
        ):
            return True
        return False

    def _qc_gate_blockers(self):
        """List the planned received moves not routed to QC quarantine.

        Receipts validate freely INTO the warehouse QC quarantine
        location (outside the stock subtree): inspection happens on
        the quarantined goods, a pass releases them through the
        putaway-target transfer and a fail goes through the NCR flow.
        A planned incoming move whose destination is anywhere else
        (above all straight into stock) is a structural blocker with
        status ``quarantine`` — it blocks every user, managers
        included, because the goods would become reservable stock
        without ever seeing quarantine. Unplanned lines never block.
        Returns and NCR execution documents stay exempt, exactly as
        before.

        :return: list of ``(label, check_name_or_None, status,
            covered_qty, required_qty, uom_name)`` blockers (status
            always ``quarantine`` here; empty when the transfer may
            pass — including every fully quarantined receipt).
        """
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return []
        if self.picking_type_id.code != "incoming":
            return []
        if self.return_id:
            # Returns ship back out; the gate ran on the source receipt.
            return []
        if self._qc_gate_is_execution_doc():
            return []
        moves = self.move_ids.filtered(
            lambda m: m.product_id
            and m.state not in ("done", "cancel")
            and not float_is_zero(
                m.product_uom_qty or 0.0,
                precision_rounding=m.product_uom.rounding,
            )
        )
        if not moves:
            return []
        products = moves.mapped("product_id")
        tmpl_of = {p.id: p.product_tmpl_id.id for p in products}
        planned_tmpl_ids = set(
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [
                    ("product_tmpl_id", "in", list(set(tmpl_of.values()))),
                    ("active", "=", True),
                    ("plan_type", "in", ("incoming", "production_control")),
                ]
            )
            .mapped("product_tmpl_id")
            .ids
        )
        planned_moves = moves.filtered(
            lambda m: tmpl_of[m.product_id.id] in planned_tmpl_ids
        )
        if not planned_moves:
            return []
        warehouse = self.picking_type_id.warehouse_id
        qc_location = (
            resolve_qc_location(self.env, warehouse, create=True)
            if warehouse and warehouse.exists()
            else self.env["stock.location"].browse()
        )
        # Fail closed: without a resolvable quarantine location every
        # planned move blocks (qc_location_id stays False, so no
        # destination can match it). A warehouse/type misconfiguration
        # must never silently reopen the direct-to-stock path.
        qc_location_id = qc_location.id or False
        blockers = []
        seen_labels = set()
        for move in planned_moves:
            if qc_location_id and move.location_dest_id.id == qc_location_id:
                wrong_line = any(
                    line.quantity
                    and line.location_dest_id.id != qc_location_id
                    for line in move.move_line_ids
                )
                if not wrong_line:
                    continue
            product = move.product_id
            base = product.uom_id
            required = move.product_uom._compute_quantity(
                move.product_uom_qty or 0.0, base
            )
            label = product.display_name
            if label in seen_labels:
                continue
            seen_labels.add(label)
            blockers.append(
                (label, None, "quarantine", 0.0, required, base.name or "")
            )
        return blockers

    def _check_qc_gate(self, notify_bypass=False):
        """Raise unless every planned received line routes to quarantine.

        ``quarantine`` blockers are structural: goods headed anywhere
        but the QC location would become reservable stock unseen, so
        they raise for every user, NCR managers included. (The picking
        gate emits no other status any more; the manager-bypass note
        below survives for symmetry with the MO gate and stays
        unreachable for receipts.)

        :param notify_bypass: post the manager bypass note (True only at
            the lowest entry point, so the note lands exactly once).
        :raises UserError: when any blocker remains.
        :return: None.
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        bypassed = []
        for picking in self:
            blockers = picking._qc_gate_blockers()
            if not blockers:
                continue
            quarantine_blockers = [
                blocker for blocker in blockers if blocker[2] == "quarantine"
            ]
            if quarantine_blockers:
                raise UserError(
                    self.env._(
                        "Cannot validate %(picking)s: planned products "
                        "must land in the Quality Control quarantine "
                        "location first. %(details)s",
                        picking=picking.display_name,
                        details=picking._qc_gate_details(quarantine_blockers),
                    )
                )
            if manager_or_admin:
                bypassed.append((picking, blockers))
                continue
            raise UserError(
                self.env._(
                    "Cannot validate %(picking)s: quality control is "
                    "incomplete. %(details)s",
                    picking=picking.display_name,
                    details=picking._qc_gate_details(blockers),
                )
            )
        if notify_bypass:
            for picking, blockers in bypassed:
                picking.message_post(
                    body=self.env._(
                        "QC gate bypassed by %(user)s (NCR Manager). Units "
                        "without a passing inspection: %(details)s",
                        user=self.env.user.display_name,
                        details=picking._qc_gate_details(blockers),
                    ),
                    subtype_xmlid="mail.mt_note",
                )

    def _qc_gate_details(self, blockers):
        """Render the blocker list for errors and bypass notes.

        :param blockers: ``_qc_gate_blockers`` output.
        :return: semicolon-joined per-unit fragments.
        """
        self.ensure_one()
        fragments = []
        for label, check_name, status, covered, required, uom_name in blockers:
            if status == "quarantine":
                fragments.append(
                    self.env._(
                        "%(label)s: route this receipt line to the Quality "
                        "Control quarantine location before validating",
                        label=label,
                    )
                )
            elif status == "short":
                missing = required - covered
                fragments.append(
                    self.env._(
                        "%(label)s: only %(covered)s of %(required)s %(uom)s "
                        "inspected (%(missing)s %(uom)s still waiting)",
                        label=label,
                        covered="%g" % (covered or 0.0),
                        required="%g" % (required or 0.0),
                        missing="%g" % (missing or 0.0),
                        uom=uom_name or "",
                    )
                )
            elif status == "missing":
                fragments.append(
                    self.env._(
                        "%(label)s: no finished inspection (open QC Checks "
                        "and finish it)",
                        label=label,
                    )
                )
            elif status == "open":
                fragments.append(
                    self.env._(
                        "%(label)s: inspection %(check)s is still in progress",
                        label=label,
                        check=check_name,
                    )
                )
            else:
                fragments.append(
                    self.env._(
                        "%(label)s: inspection %(check)s failed (close a "
                        "concession NCR first)",
                        label=label,
                        check=check_name,
                    )
                )
        return "; ".join(fragments)


class MrpProductionQcGate(models.Model):
    """Compute the QC blockers of a manufacturing order (server-side)."""

    _inherit = "mrp.production"

    def _qc_gate_blockers(self):
        """List the missing QC of this order (empty when it may close).

        One plan search plus one check search (plus one NCR search and
        one batch-line search only when a failed check exists). Quantity
        coverage is enforced: the finished passes (plus bridged
        concessions, UoM-converted) must cover the produced quantity. A
        failed check bridges only through its closed NCR lineage, like
        receipts. A backorder remainder carries its own check, symmetric
        with partial receipts.

        :return: list of ``(label, check_name_or_None, status, covered_qty,
            required_qty, uom_name)``.
        """
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return []
        template = self.product_id.product_tmpl_id
        active_plans = (
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [("product_tmpl_id", "=", template.id), ("active", "=", True)]
            )
        )
        if not active_plans:
            return []
        # Type-aware gate: the production tracking ring (when a
        # tracking plan exists) and the final control ring must pass
        # on their own checks. Incoming quality and production
        # control form a pair (one control plan serves receipts and
        # the final MO check), so the final ring is required as
        # production control whenever either type has an active
        # plan. Instruction plans are documents, not gates.
        plan_types = set(active_plans.mapped("plan_type"))
        required_types = []
        if "production_tracking" in plan_types:
            required_types.append("production_tracking")
        if plan_types & {"incoming", "production_control"}:
            required_types.append("production_control")
        if not required_types:
            return []
        check_rows = (
            self.env["matiamobility.qc.check"]
            .sudo()
            .search_read(
                [
                    ("production_id", "=", self.id),
                ],
                [
                    "state",
                    "verdict",
                    "name",
                    "product_uom_qty",
                    "uom_id",
                    "plan_id",
                    "plan_type",
                ],
            )
        )
        base = self.product_id.uom_id
        rounding = base.rounding or 0.01
        check_uom_ids = {
            row["uom_id"][0] for row in check_rows if row.get("uom_id")
        }
        check_uoms = (
            {u.id: u for u in self.env["uom.uom"].browse(list(check_uom_ids))}
            if check_uom_ids
            else {}
        )
        names = {row["id"]: row["name"] for row in check_rows}
        required = self.product_uom_id._compute_quantity(self.qty_produced, base)
        blockers = []
        type_labels = {
            "incoming": self.env._("Incoming Control"),
            "production_tracking": self.env._("Production Tracking"),
            "production_control": self.env._("Production Control"),
        }
        for ptype in required_types:
            rows_t = [
                row
                for row in check_rows
                if row.get("plan_id")
                and (
                    row.get("plan_type") in ("incoming", "production_control")
                    if ptype == "production_control"
                    else row.get("plan_type") == ptype
                )
            ]
            checks_qty = []
            for row in rows_t:
                check_uom = check_uoms.get(
                    row["uom_id"][0] if row.get("uom_id") else False
                )
                if check_uom:
                    qty_base = check_uom._compute_quantity(
                        row["product_uom_qty"] or 0.0, base
                    )
                else:
                    qty_base = row["product_uom_qty"] or 0.0
                checks_qty.append(
                    (row["id"], row["state"], row["verdict"], qty_base)
                )
            qty_by_check = {
                cid: qty for cid, _state, _verdict, qty in checks_qty
            }
            failed_ids = [
                cid
                for cid, state, verdict, _qty in checks_qty
                if state == "done" and verdict != "pass"
            ]
            bridged = set()
            if failed_ids:
                specs = [
                    (
                        row["id"],
                        self.product_id.id,
                        False,
                        qty_by_check[row["id"]],
                        False,
                    )
                    for row in rows_t
                    if row["id"] in failed_ids
                ]
                bridged = _lineage_covered_check_ids(self.env, specs)
            status, ref, covered, _missing = _decide_unit_qty(
                checks_qty, bridged, required, rounding
            )
            if status in ("pass", "concession"):
                continue
            blockers.append(
                (
                    f"{self.product_id.display_name} ({type_labels.get(ptype, ptype)})",
                    names.get(ref),
                    status,
                    covered,
                    required,
                    base.name,
                )
            )
        return blockers

    def _check_qc_gate(self, notify_bypass=True):
        """Raise unless the order's QC finished with a pass (or concession).

        :param notify_bypass: post the manager bypass note.
        :raises UserError: when a non-manager closes with blockers.
        :return: None.
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for order in self:
            blockers = order._qc_gate_blockers()
            if not blockers:
                continue
            if manager_or_admin:
                if notify_bypass:
                    order.message_post(
                        body=self.env._(
                            "QC gate bypassed by %(user)s (NCR Manager). Units "
                            "without a passing inspection: %(details)s",
                            user=self.env.user.display_name,
                            details=order._qc_gate_details(blockers),
                        ),
                        subtype_xmlid="mail.mt_note",
                    )
                continue
            raise UserError(
                self.env._(
                    "Cannot close %(order)s: quality control is incomplete. "
                    "%(details)s",
                    order=order.display_name,
                    details=order._qc_gate_details(blockers),
                )
            )

    def _qc_gate_details(self, blockers):
        """Render the blocker list for errors and bypass notes.

        :param blockers: ``_qc_gate_blockers`` output.
        :return: semicolon-joined per-unit fragments.
        """
        self.ensure_one()
        fragments = []
        for label, check_name, status, covered, required, uom_name in blockers:
            if status == "short":
                missing = required - covered
                fragments.append(
                    self.env._(
                        "%(label)s: only %(covered)s of %(required)s %(uom)s "
                        "inspected (%(missing)s %(uom)s still waiting)",
                        label=label,
                        covered="%g" % (covered or 0.0),
                        required="%g" % (required or 0.0),
                        missing="%g" % (missing or 0.0),
                        uom=uom_name or "",
                    )
                )
            elif status == "missing":
                fragments.append(
                    self.env._(
                        "%(label)s: no finished inspection (open QC Checks "
                        "and finish it)",
                        label=label,
                    )
                )
            elif status == "open":
                fragments.append(
                    self.env._(
                        "%(label)s: inspection %(check)s is still in progress",
                        label=label,
                        check=check_name,
                    )
                )
            else:
                fragments.append(
                    self.env._(
                        "%(label)s: inspection %(check)s failed (close a "
                        "concession NCR first)",
                        label=label,
                        check=check_name,
                    )
                )
        return "; ".join(fragments)
