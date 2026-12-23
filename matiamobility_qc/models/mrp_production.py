# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from a manufacturing order."""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MrpProduction(models.Model):
    """Add the NCR button to manufacturing orders."""

    _inherit = "mrp.production"

    x_has_qc_plan = fields.Boolean(
        string="Has QC Plan",
        compute="_compute_x_has_qc_plan",
        store=False,
        help="Whether the product template has an active inspection plan. "
        "Technical view aid for the QC button; never stored.",
    )
    x_release_dt = fields.Datetime(
        string="Released to Operator",
        readonly=True,
        help="When the production manager released this order to the "
        "shop floor (quantity chosen, materials prepared).",
    )
    x_release_by = fields.Many2one(
        string="Released By",
        comodel_name="res.users",
        readonly=True,
        help="Manager who released this order to the operator page.",
    )

    def action_release_to_operator(self):
        """Release this order to the operator page (shop floor).

        The manager first sets the quantity to produce now
        (``qty_producing``), checks component availability and prints
        the order form; releasing stamps the hand-off so the work
        orders appear on the operator page. Only the production
        manager or the order's responsible user may release.

        :raises UserError: when already released, wrong state, no
            quantity set, or the user may not release.
        :return: True.
        """
        self.ensure_one()
        if self.x_release_dt:
            raise UserError(self.env._("This order is already released."))
        if self.state not in ("confirmed", "progress"):
            raise UserError(
                self.env._("Only a confirmed order can be released.")
            )
        if not self.qty_producing or self.qty_producing <= 0:
            raise UserError(
                self.env._(
                    "Set the quantity to produce now (Qty Producing) "
                    "before releasing to the operator."
                )
            )
        if not (
            self.env.user.has_group("mrp.group_mrp_manager")
            or self.env.user == self.user_id
        ):
            raise UserError(
                self.env._(
                    "Only the production manager or the order responsible "
                    "can release this order."
                )
            )
        self.write(
            {
                "x_release_dt": fields.Datetime.now(),
                "x_release_by": self.env.user.id,
            }
        )
        return True

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this order.

        The button is hidden on cancelled orders; the guard below
        closes the RPC remainder with a concrete message.

        :return: wizard window action.
        :raises UserError: on a cancelled manufacturing order.
        """
        self.ensure_one()
        if self.state == "cancel":
            raise UserError(
                self.env._(
                    "Cannot open an NCR from a cancelled manufacturing "
                    "order."
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Open NCR"),
            "res_model": "matiamobility.ncr.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_type": "production",
                "default_production_id": self.id,
            },
        }

    def action_open_qc_check(self):
        """Open the inspection check of this order (create if missing).

        The button is hidden without an active plan; the guard below
        closes the RPC remainder with a concrete message.

        :return: check form action.
        """
        self.ensure_one()
        # Serialize find-or-create against concurrent clicks.
        self.env.cr.execute(
            "SELECT id FROM mrp_production WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(["qty_producing", "product_qty"])
        check_model = self.env["matiamobility.qc.check"]
        checks = check_model.search([("production_id", "=", self.id)])
        check = checks.filtered(lambda c: c.state == "draft")[:1]
        if not check:
            # Follow-up check for whatever the done checks do not
            # cover yet (MO raised after the first check finished).
            covered = 0.0
            for sibling in checks.filtered(lambda c: c.state == "done"):
                qty = sibling.product_uom_qty
                if sibling.uom_id != sibling.product_id.uom_id:
                    qty = sibling.uom_id._compute_quantity(
                        qty, sibling.product_id.uom_id
                    )
                covered += qty
            produced = self.qty_producing or self.product_qty or 0.0
            remainder = produced - covered
            if remainder > 0:
                check = check_model.create(
                    {
                        "source_type": "production",
                        "production_id": self.id,
                        "product_id": self.product_id.id,
                        "product_uom_qty": remainder,
                        "uom_id": self.product_id.uom_id.id,
                        "company_id": self.company_id.id,
                    }
                )
            elif checks:
                check = checks[:1]
            else:
                raise UserError(
                    self.env._(
                        "Produce a quantity first, then open the QC check."
                    )
                )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("QC Check"),
            "res_model": "matiamobility.qc.check",
            "res_id": check.id,
            "view_mode": "form",
        }

    def button_mark_done(self):
        """Block closing while the order's QC lacks a pass (or concession).

        Runs before the controlled-produce wizard path, so both the wizard
        confirm and direct closes pass the same server-side gate (RPC-safe).
        A manager bypass leaves an audit note on the wizard confirm
        (which re-enters with ``skip_produce_wizard`` in context); the
        first click, which only opens the wizard, checks silently.

        :return: super result.
        """
        self._check_qc_gate(
            notify_bypass=bool(
                self.env.context.get("skip_produce_wizard")
            )
        )
        return super().button_mark_done()

    @api.depends("product_id", "product_tmpl_id")
    def _compute_x_has_qc_plan(self):
        """Flag orders whose template has an active inspection plan.

        The QC button shows only when a plan exists; hiding is
        display-only, the check guards stay the enforcing fallback.

        :return: None (writes computed fields).
        """
        plan_model = self.env["matiamobility.qc.plan"].sudo()
        for order in self:
            template = order.product_tmpl_id or order.product_id.product_tmpl_id
            order.x_has_qc_plan = bool(
                template
                and plan_model.search(
                    [("product_tmpl_id", "=", template.id), ("active", "=", True)],
                    limit=1,
                )
            )
