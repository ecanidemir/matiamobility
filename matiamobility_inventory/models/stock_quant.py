# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Cleanup of stray empty quant lines for tracked products.

The Locations list (``stock.view_stock_quant_tree_editable``) used to accept
rows without a lot for lot/serial-tracked products; such rows then lock
themselves (``readonly="id or ..."``) and the automatic zero-quant cleanup
(``_unlink_zero_quants``) skips them once ``user_id`` is set. This helper
removes exactly those rows, nothing else.
"""

from odoo import _, api, models
from odoo.exceptions import AccessError


class StockQuant(models.Model):
    """Remove selected empty lotless quant lines of tracked products.

    Strict scope per line: product tracked by lot/serial, no lot, no
    package, no owner, zero (or NULL) quantity, zero reserved,
    internal/transit location. Selected lines with a pending count
    (``inventory_quantity_set``) or outside the scope are skipped and
    reported, never deleted. Only selected lines are touched.
    """

    _inherit = "stock.quant"

    @api.model
    def action_cleanup_empty_lines(self):
        """Delete selected stray empty lines and report what was done.

        Called from a manager-only server action (single-line ``code``),
        so managers can clean up without model-level unlink rights
        (which core denies to everyone on ``stock.quant``).

        @return: client notification action.
        """
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise AccessError(
                self.env._("Only inventory managers can clean up empty lines.")
            )
        selected = self.env["stock.quant"].browse(
            self.env.context.get("active_ids", [])
        )
        if not selected:
            return self._cleanup_notification(
                "warning", self.env._("Select at least one line first.")
            )
        scope_domain = [
            ("product_id.tracking", "in", ["lot", "serial"]),
            ("lot_id", "=", False),
            ("package_id", "=", False),
            ("owner_id", "=", False),
            "|",
            ("quantity", "=", 0.0),
            ("quantity", "=", False),
            ("reserved_quantity", "=", 0.0),
            ("location_id.usage", "in", ["internal", "transit"]),
        ]
        eligible = self.env["stock.quant"].search(
            [("id", "in", selected.ids)] + scope_domain
        )
        pending = eligible.filtered("inventory_quantity_set")
        todo = eligible - pending
        skipped = selected - eligible
        count = len(todo)
        if not todo:
            return self._cleanup_notification(
                "warning", self.env._("No selected line can be deleted.")
            )
        lines = [
            self.env._("%(product)s / %(location)s")
            % {
                "product": quant.product_id.display_name,
                "location": quant.location_id.display_name,
            }
            for quant in todo[:20]
        ]
        if count > 20:
            lines.append(self.env._("... and %(extra)s more.") % {"extra": count - 20})
        todo.sudo().unlink()
        message = self.env._("Deleted %(count)s empty line(s): %(lines)s") % {
            "count": count,
            "lines": ", ".join(lines),
        }
        skipped_count = len(skipped) + len(pending)
        if skipped_count:
            message += " " + self.env._(
                "Skipped %(count)s selected line(s): not empty or count pending."
            ) % {"count": skipped_count}
        return self._cleanup_notification("success", message)

    @api.model
    def _cleanup_notification(self, notif_type, message):
        """Build a display-notification client action.

        @param notif_type: notification type (success/warning).
        @param message: message text (already translated).
        @return: client notification action.
        """
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Empty Lines Cleanup"),
                "message": message,
                "type": notif_type,
                "sticky": False,
            },
        }
