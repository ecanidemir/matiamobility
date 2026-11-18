# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Mandatory QC gate: block receipt validation / MO close without a finished QC.

A planned line (its template owns an active inspection plan) validates or
closes only with a finished, passing inspection. A failed inspection passes
through a closed concession NCR (return to stock, or a repair closed with a
pass / conditional pass); anything else blocks with a concrete message naming
the product (and lot) plus the missing step. Lines without a plan pass freely;
outgoing transfers are out of scope. NCR managers may pass anyway; the bypass
leaves a chatter note listing the unbypassed units (fixed text, no new UI).
"""

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero

_MANAGER_GROUP_XMLID = "matiamobility_qc.group_ncr_manager"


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
        """List the planned received units still missing a passing QC.

        One plan search, one check search and (only when failed checks
        exist) one NCR search per transfer; no per-line queries.

        :return: list of ``(label, check_name_or_None, status)`` for the
            units that block validation (empty when the transfer may pass).
        """
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return []
        if self.picking_type_id.code != "incoming":
            return []
        if self._qc_gate_is_execution_doc():
            return []
        moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
            and not float_is_zero(m.quantity, precision_rounding=m.product_uom.rounding)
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
                ]
            )
            .mapped("product_tmpl_id")
            .ids
        )
        planned = [p for p in products if tmpl_of[p.id] in planned_tmpl_ids]
        if not planned:
            return []
        check_rows = (
            self.env["matiamobility.qc.check"]
            .sudo()
            .search_read(
                [("picking_id", "=", self.id)],
                ["product_id", "lot_id", "state", "verdict", "name"],
            )
        )
        by_unit = {}
        names = {}
        for row in check_rows:
            key = (row["product_id"][0], row["lot_id"][0] if row["lot_id"] else False)
            by_unit.setdefault(key, []).append(
                (row["id"], row["state"], row["verdict"])
            )
            names[row["id"]] = row["name"]
        failed_ids = [
            row["id"]
            for row in check_rows
            if row["state"] == "done" and row["verdict"] != "pass"
        ]
        bridged = set()
        if failed_ids:
            bridged = {
                row["qc_check_id"][0]
                for row in self.env["matiamobility.ncr"]
                .sudo()
                .search_read(
                    [
                        ("qc_check_id", "in", failed_ids),
                        ("state", "=", "closed"),
                        "|",
                        ("decision", "=", "return_stock"),
                        "&",
                        ("decision", "=", "rework"),
                        ("rework_verdict", "in", ["pass", "conditional"]),
                    ],
                    ["qc_check_id"],
                )
            }
        line_lots = {}
        for line in moves.mapped("move_line_ids").filtered(
            lambda ml: ml.lot_id
            and not float_is_zero(ml.quantity, precision_rounding=ml.product_uom_id.rounding)
        ):
            line_lots.setdefault(line.product_id.id, {})[line.lot_id.id] = line.lot_id.display_name
        display = {p.id: p.display_name for p in planned}
        blockers = []
        for product in planned:
            tracked = product.tracking in ("lot", "serial")
            lots = line_lots.get(product.id, {}) if tracked else {}
            units = (
                [(lot_id, lot_name) for lot_id, lot_name in lots.items()]
                if lots
                else [(False, False)]
            )
            for lot_id, lot_name in units:
                if lot_id:
                    label = "%s / %s" % (display[product.id], lot_name)
                else:
                    label = display[product.id]
                status, ref = _decide_unit(
                    by_unit.get((product.id, lot_id), []), bridged
                )
                if status in ("pass", "concession"):
                    continue
                blockers.append((label, names.get(ref), status))
        return blockers

    def _check_qc_gate(self, notify_bypass=False):
        """Raise unless every planned received line has a passing QC.

        Managers bypass with a chatter note (fixed text listing the units
        the gate would have held); everyone else gets one UserError naming
        every blocking unit and its missing step.

        :param notify_bypass: post the manager bypass note (True only at
            the lowest entry point, so the note lands exactly once).
        :raises UserError: when a non-manager validates with blockers.
        :return: None.
        """
        manager = self.env.user.has_group(_MANAGER_GROUP_XMLID)
        bypassed = []
        for picking in self:
            blockers = picking._qc_gate_blockers()
            if not blockers:
                continue
            if manager:
                bypassed.append((picking, blockers))
                continue
            raise UserError(
                _(
                    "Cannot validate %(picking)s: quality control is "
                    "incomplete. %(details)s",
                    picking=picking.display_name,
                    details=picking._qc_gate_details(blockers),
                )
            )
        if notify_bypass:
            for picking, blockers in bypassed:
                picking.message_post(
                    body=_(
                        "QC gate bypassed by %(user)s (NCR Manager). Units "
                        "without a passing inspection: %(details)s",
                        user=self.env.user.display_name,
                        details=picking._qc_gate_details(blockers),
                    )
                )

    def _qc_gate_details(self, blockers):
        """Render the blocker list for errors and bypass notes.

        :param blockers: ``_qc_gate_blockers`` output.
        :return: semicolon-joined per-unit fragments.
        """
        self.ensure_one()
        fragments = []
        for label, check_name, status in blockers:
            if status == "missing":
                fragments.append(
                    _(
                        "%(label)s: no finished inspection (open QC Checks "
                        "and finish it)",
                        label=label,
                    )
                )
            elif status == "open":
                fragments.append(
                    _(
                        "%(label)s: inspection %(check)s is still in progress",
                        label=label,
                        check=check_name,
                    )
                )
            else:
                fragments.append(
                    _(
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

        One plan search plus one check search (plus one NCR search only
        when a failed check exists).

        :return: list of ``(label, check_name_or_None, status)``.
        """
        self.ensure_one()
        if self.state in ("done", "cancel"):
            return []
        template = self.product_id.product_tmpl_id
        planned = (
            self.env["matiamobility.qc.plan"]
            .sudo()
            .search(
                [("product_tmpl_id", "=", template.id), ("active", "=", True)],
                limit=1,
            )
        )
        if not planned:
            return []
        check_rows = (
            self.env["matiamobility.qc.check"]
            .sudo()
            .search_read(
                [("production_id", "=", self.id)],
                ["state", "verdict", "name"],
            )
        )
        checks = [(row["id"], row["state"], row["verdict"]) for row in check_rows]
        names = {row["id"]: row["name"] for row in check_rows}
        failed_ids = [cid for cid, state, verdict in checks if state == "done" and verdict != "pass"]
        bridged = set()
        if failed_ids:
            bridged = {
                row["qc_check_id"][0]
                for row in self.env["matiamobility.ncr"]
                .sudo()
                .search_read(
                    [
                        ("qc_check_id", "in", failed_ids),
                        ("state", "=", "closed"),
                        "|",
                        ("decision", "=", "return_stock"),
                        "&",
                        ("decision", "=", "rework"),
                        ("rework_verdict", "in", ["pass", "conditional"]),
                    ],
                    ["qc_check_id"],
                )
            }
        status, ref = _decide_unit(checks, bridged)
        if status in ("pass", "concession"):
            return []
        return [(self.product_id.display_name, names.get(ref), status)]

    def _check_qc_gate(self, notify_bypass=True):
        """Raise unless the order's QC finished with a pass (or concession).

        :param notify_bypass: post the manager bypass note.
        :raises UserError: when a non-manager closes with blockers.
        :return: None.
        """
        manager = self.env.user.has_group(_MANAGER_GROUP_XMLID)
        for order in self:
            blockers = order._qc_gate_blockers()
            if not blockers:
                continue
            if manager:
                if notify_bypass:
                    order.message_post(
                        body=_(
                            "QC gate bypassed by %(user)s (NCR Manager). Units "
                            "without a passing inspection: %(details)s",
                            user=self.env.user.display_name,
                            details=order._qc_gate_details(blockers),
                        )
                    )
                continue
            raise UserError(
                _(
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
        for label, check_name, status in blockers:
            if status == "missing":
                fragments.append(
                    _(
                        "%(label)s: no finished inspection (open QC Checks "
                        "and finish it)",
                        label=label,
                    )
                )
            elif status == "open":
                fragments.append(
                    _(
                        "%(label)s: inspection %(check)s is still in progress",
                        label=label,
                        check=check_name,
                    )
                )
            else:
                fragments.append(
                    _(
                        "%(label)s: inspection %(check)s failed (close a "
                        "concession NCR first)",
                        label=label,
                        check=check_name,
                    )
                )
        return "; ".join(fragments)
