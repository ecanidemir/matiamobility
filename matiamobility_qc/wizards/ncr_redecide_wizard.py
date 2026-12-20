# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Re-decision wizard: a new decision on a decided repair NCR.

The NCR stays decided; the wizard collects the new decision plus its
inputs (rationale, return type, repair instructions, vendor answer) and
the confirm calls the NCR's re-decision with the manager's button
context. Repair hides the rationale input: the adverse effect is
mandatory and is copied onto the NCR's decision note. History
(consumed parts, labor, finished jobs, previous stamps in chatter) is
never touched here.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class NcrRedecideWizard(models.TransientModel):
    """Collect the new decision for a decided repair NCR."""

    _name = "matiamobility.ncr.redecide.wizard"
    _description = "NCR Record New Decision"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Decided repair NCR receiving a new decision.",
    )
    new_decision = fields.Selection(
        string="New Decision",
        selection=[
            ("return_stock", "Conditional Acceptance"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Repair"),
            ("split", "Split into Child NCRs"),
        ],
        required=True,
        help="New decision for the decided NCR. Repair starts a fresh "
        "round; Split opens the split wizard so each batch (or part of "
        "it) can end differently; any other decision rebuilds its "
        "ready execution documents.",
    )
    decision_note = fields.Text(
        string="New Decision Justification",
        help="Why the new decision replaces the repair outcome "
        "(hidden for Repair: the adverse effect below is copied "
        "instead). "
        "Guide: Facts / Options considered / Why this decision: ... "
        "Fill in the template or delete it.",
    )
    return_type = fields.Selection(
        string="Return Type",
        selection=[
            ("return", "Return"),
            ("exchange", "Return for Exchange"),
        ],
        help="Vendor return mode: a plain return, or a return whose "
        "replacement is expected separately.",
    )
    supplier_related = fields.Selection(
        string="Supplier Related",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Choose Yes when the fault comes from a supplier; the "
        "vendor below becomes mandatory.",
    )
    vendor_id = fields.Many2one(
        string="Vendor",
        comodel_name="res.partner",
        domain="[('is_company', '=', True)]",
        help="Responsible vendor (mandatory for a vendor return).",
    )
    receipt_picking_id = fields.Many2one(
        string="Vendor Return Receipt",
        comodel_name="stock.picking",
        domain="[('state', '=', 'done'), ('picking_type_id.code', '=', 'incoming')]",
        help="Done incoming receipt running the vendor return through "
        "its standard Return flow. The source transfer counts when it "
        "is a done incoming receipt.",
    )
    rework_instructions = fields.Text(
        string="Repair Instructions",
        help="Step-by-step repair instructions for the shop floor. "
        "Guide: Step 1 / Step 2 / Verify: ... "
        "Fill in the template or delete it.",
    )
    rework_adverse_effect = fields.Text(
        string="Evaluation of any Adverse Effect",
        help="Potential adverse effects of the repair on safety, "
        "performance, or compliance (ISO 13485 §8.3.4). Describe the "
        "effect here. Mandatory for Repair; copied onto the NCR's "
        "decision note.",
    )

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        """Hide vendor return for finished, outgoing, or field NCRs.

        Selection fields cannot vary per record in the view, so the
        ``vendor_return`` option is filtered here when the target NCR
        must not offer it (same rule as ``_hide_vendor_return_option``).
        The NCR is read from the ``default_ncr_id`` context (same source
        ``default_get`` uses); when it cannot be resolved all four
        options are shown (never block). Supplier answers stay visible:
        a non-Yes answer is blocked at Confirm instead.

        :param allfields: field names to describe (None for all).
        :param attributes: attributes to include per field.
        :return: field descriptions, with ``vendor_return`` removed for
            finished, outgoing, or field NCRs.
        """
        res = super().fields_get(allfields=allfields, attributes=attributes)
        if "new_decision" not in res:
            return res
        try:
            ncr_id = self.env.context.get("default_ncr_id")
            if isinstance(ncr_id, (list, tuple)):
                ncr_id = ncr_id[0] if ncr_id else False
            if not ncr_id:
                return res
            ncr = self.env["matiamobility.ncr"].browse(ncr_id)
            if not ncr.exists():
                return res
            if not ncr._hide_vendor_return_option():
                return res
            selection = res["new_decision"].get("selection") or []
            res["new_decision"]["selection"] = [
                opt for opt in selection if opt[0] != "vendor_return"
            ]
        except Exception:
            return res
        return res

    @api.model
    def default_get(self, fields_list):
        """Prefill contextual answers from the NCR (rationale stays empty).

        Vendor, supplier answer, receipt, and repair instructions carry
        over so the manager only corrects what changes; the new rationale
        must always be written fresh (for Repair it is copied from the
        adverse effect at confirm). The receipt defaults to the
        effective return receipt, so a done incoming source transfer
        already shows as the receipt instead of asking again.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            defaults["supplier_related"] = parent.supplier_related
            defaults["vendor_id"] = parent.vendor_id.id or False
            defaults["receipt_picking_id"] = (
                parent._effective_return_receipt().id or False
            )
            defaults["rework_instructions"] = parent.rework_instructions
            defaults["rework_adverse_effect"] = parent.rework_adverse_effect
        return defaults

    def action_confirm_redecide(self):
        """Record the new decision through the NCR's re-decision.

        :return: action opening the re-decided NCR, or a relabel warning
            opening it next when the return carries repaired lots.
        :raises UserError: on missing rights, wrong state, open jobs,
            missing verification, or missing new inputs.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can record a new "
                    "decision on %(ncr)s.",
                    ncr=self.ncr_id.name,
                )
            )
        options = {
            "decision_note": self.decision_note,
        }
        if self.new_decision == "vendor_return":
            options["return_type"] = self.return_type or False
            options["supplier_related"] = self.supplier_related or False
            options["vendor_id"] = self.vendor_id.id or False
            receipt_id = self.receipt_picking_id.id or False
            source_id = self.ncr_id.picking_id.id or False
            if receipt_id and source_id and receipt_id == source_id:
                receipt_id = False
            options["receipt_picking_id"] = receipt_id
        if self.new_decision == "rework":
            # Repair hides the rationale input: the adverse effect is the
            # rationale (the server repeats this copy for direct API
            # callers, so the wizard and the API agree).
            options["decision_note"] = self.rework_adverse_effect
            options["rework_instructions"] = self.rework_instructions
            options["rework_adverse_effect"] = self.rework_adverse_effect
        self.ncr_id.action_redecide(self.new_decision, options)
        if self.new_decision == "split":
            return self.ncr_id.action_open_split()
        form = {
            "type": "ir.actions.act_window",
            "name": self.ncr_id.name,
            "res_model": "matiamobility.ncr",
            "res_id": self.ncr_id.id,
            "views": [[False, "form"]],
            "view_mode": "form",
        }
        pairs = self.ncr_id._relabel_pairs()
        if not pairs:
            return form
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Relabel required"),
                "message": self.env._(
                    "Change the physical labels on the parts: "
                    "%(pairs)s. The return transfer carries the new "
                    "lots.",
                    pairs=", ".join(
                        "%s -> %s" % (old, new) for old, new in pairs
                    ),
                ),
                "type": "warning",
                "sticky": True,
                "next": form,
            },
        }
