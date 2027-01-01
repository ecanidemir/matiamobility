# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Decision mini-form for the initial and every new decision.

The header Record Decision button opens this wizard on a submitted NCR
(mode ``decide``); Record New Decision opens the same wizard in mode
``redecide`` on a decided repair NCR. ``default_get`` loads the NCR's
current values, so reopening resumes where the manager left off.

Decide mode has two exits, no parallel logic:

* Save writes the wizard inputs to the NCR with a plain write (no state
  change, no transition gates — the same writes inline editing would do;
  phase locks and manager rights are still enforced by ``write()``),
  then closes.
* Submit validates completeness with the SAME messages as the decide
  gate (it calls ``_check_state_requirements`` for ``decided`` before
  writing anything, so a blocked Submit persists nothing) and, when
  complete, performs the decided transition through the existing path
  (``action_decide`` mechanics: state/decider/date plus
  ``_prepare_decision_moves``). A Split pick is decided the same way;
  the split itself then waits for the header "Split by Decision"
  button instead of popping the split wizard open.

Covers all five decision types with conditional inputs: Accept Under
Concession (the decision rationale is the concession record), Scrap,
Vendor Return (return type plus vendor), Repair (instructions plus
adverse effect), Split (redirect). Repair hides the rationale input:
the adverse effect is mandatory and is copied onto the NCR's decision
note, so it is typed once. Risk is not asked here (the NCR keeps the
field; the Impact tab owns it).

History (past repair rounds' jobs plus the verification verdict) is
shown READONLY; the initial decision usually has none, so an empty
state renders gracefully.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.ncr_scrap_salvage import available_salvage_products
from ..ncr_stock import stock_spare_location_ids


class NcrDecideSalvageWizardLine(models.TransientModel):
    """One recovered part collected by the decision wizard."""

    _name = "matiamobility.ncr.decide.wizard.salvage.line"
    _description = "NCR Decide Recovered Part"
    _order = "id"

    wizard_id = fields.Many2one(
        string="Decision Wizard",
        comodel_name="matiamobility.ncr.decide.wizard",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        string="Recovered Product",
        comodel_name="product.product",
        required=True,
        check_company=True,
        domain="[('id', 'in', available_product_ids)]",
        help="BOM component recovered from the scrapped units.",
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
        check_company=True,
        help="Lot or serial of the recovered part; required for "
        "tracked products.",
    )
    tracking = fields.Selection(
        related="product_id.tracking",
        readonly=True,
    )
    available_product_ids = fields.Many2many(
        string="Available Recovered Products",
        comodel_name="product.product",
        compute="_compute_available_products",
        compute_sudo=True,
        store=False,
        help="BOM components of the NCR batch products that can be "
        "recovered; the recovered product can only be picked here.",
    )
    product_uom_qty = fields.Float(
        string="Recovered Quantity",
        required=True,
        digits="Product Unit",
        help="Quantity recovered into stock in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        help="Unit of the recovered quantity.",
    )
    dest_location_id = fields.Many2one(
        string="Destination Location",
        comodel_name="stock.location",
        required=True,
        domain="[('id', 'in', available_dest_location_ids)]",
        help="Stock or Spare shelf the recovered part returns to.",
    )
    available_dest_location_ids = fields.Many2many(
        string="Available Destination Locations",
        comodel_name="stock.location",
        compute="_compute_available_dest_locations",
        store=False,
        help="Stock and Spare locations of the NCR warehouse; the "
        "recovered part can only return to one of them.",
    )

    @api.depends(
        "wizard_id.ncr_id.line_ids.product_id", "wizard_id.ncr_id.company_id"
    )
    def _compute_available_products(self):
        """List the BOM components recoverable from this NCR.

        :return: None (writes computed fields).
        """
        for line in self:
            line.available_product_ids = available_salvage_products(
                self.env, line.wizard_id.ncr_id
            )

    @api.depends("wizard_id.ncr_id.warehouse_id")
    def _compute_available_dest_locations(self):
        """List the Stock/Spare shelves recovery may return to.

        :return: None (writes computed fields).
        """
        cache = {}
        for line in self:
            scope_ids = stock_spare_location_ids(
                self.env,
                line.wizard_id.ncr_id.warehouse_id,
                _scope_cache=cache,
            )
            own = line.dest_location_id.id or False
            ids = set(scope_ids)
            if own:
                ids.add(own)
            line.available_dest_location_ids = (
                self.env["stock.location"].browse(sorted(ids))
            )

    @api.onchange("product_id")
    def _onchange_product_id(self):
        """Follow the product's unit and suggest its removed lot.

        :return: None.
        """
        if self.product_id:
            self.uom_id = self.product_id.uom_id
            suggestion = self.wizard_id.ncr_id._salvage_lot_suggestion(
                self.product_id
            )
            self.lot_id = suggestion or False


class NcrDecideWizard(models.TransientModel):
    """Collect the initial decision on a submitted NCR.

    :param ncr_id: submitted NCR receiving its initial decision.
    """

    _name = "matiamobility.ncr.decide.wizard"
    _description = "NCR Record Decision"

    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        help="Submitted NCR receiving its initial decision.",
    )
    mode = fields.Selection(
        string="Mode",
        selection=[
            ("decide", "Initial decision"),
            ("redecide", "New decision"),
        ],
        required=True,
        readonly=True,
        default="decide",
        help="Decide: first decision on a submitted NCR. "
        "New decision: replacement decision on a decided repair NCR.",
    )
    decision = fields.Selection(
        string="Decision Result",
        selection=[
            ("return_stock", "Conditional Acceptance"),
            ("scrap", "Scrap"),
            ("vendor_return", "Return to Vendor"),
            ("rework", "Repair"),
            ("split", "Split into Child NCRs"),
        ],
        help="Manager's decision. Set during evaluation.",
    )
    decision_note = fields.Text(
        string="Decision Justification",
        help="Justification of the decision (mandatory, except Repair: "
        "hidden there, the adverse effect below is copied instead). "
        "Guide: Facts / Options considered / Why this decision: ... "
        "Fill in the template or delete it.",
    )
    supplier_related = fields.Selection(
        string="Supplier Related",
        selection=[("yes", "Yes"), ("no", "No")],
        help="Choose Yes when the fault comes from a supplier; the vendor "
        "below becomes mandatory and the NCR counts toward the vendor "
        "scorecard. Choose No for internal, warehouse, or unknown causes; "
        "the vendor must stay empty. An explicit answer is required before "
        "submitting.",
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
    return_type = fields.Selection(
        string="Return Type",
        selection=[
            ("return", "Return"),
            ("exchange", "Return for Exchange"),
        ],
        help="Vendor return mode: a plain return, or a return whose "
        "replacement is expected separately.",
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
    salvage_line_ids = fields.One2many(
        string="Recovered Parts",
        comodel_name="matiamobility.ncr.decide.wizard.salvage.line",
        inverse_name="wizard_id",
        help="Usable BOM components recovered from the scrapped "
        "units (scrap decisions only). They return to stock when "
        "the scrap order validates.",
    )
    rework_verdict = fields.Selection(
        string="Re-Verification Verdict",
        related="ncr_id.rework_verdict",
        readonly=True,
    )
    rework_job_ids = fields.Many2many(
        string="Repair Jobs",
        comodel_name="matiamobility.ncr.rework",
        compute="_compute_rework_job_ids",
        store=False,
        readonly=True,
        help="Repair jobs of this NCR, one per batch and round.",
    )

    @api.depends("ncr_id")
    def _compute_rework_job_ids(self):
        """Mirror the NCR's repair jobs for the readonly history.

        :return: None (writes computed fields).
        """
        for rec in self:
            rec.rework_job_ids = rec.ncr_id.rework_job_ids

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        """Hide vendor return for finished, outgoing, or field NCRs.

        Selection fields cannot vary per record in the view, so the
        ``vendor_return`` option is filtered here when the target NCR
        must not offer it (same rule as ``_hide_vendor_return_option``).
        The NCR is read from the ``default_ncr_id`` context (same source
        ``default_get`` uses); when it cannot be resolved all five
        options are shown (never block). Supplier answers stay visible:
        a non-Yes answer is blocked at Submit instead.

        :param allfields: field names to describe (None for all).
        :param attributes: attributes to include per field.
        :return: field descriptions, with ``vendor_return`` removed for
            finished, outgoing, or field NCRs.
        """
        res = super().fields_get(allfields=allfields, attributes=attributes)
        if "decision" not in res:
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
            selection = res["decision"].get("selection") or []
            res["decision"]["selection"] = [
                opt for opt in selection if opt[0] != "vendor_return"
            ]
        except Exception:
            return res
        return res

    @api.model
    def default_get(self, fields_list):
        """Prefill the wizard from the NCR's current decision inputs.

        Reopening resumes where the manager left off: every editable
        input carries over, including a previously saved (but not yet
        submitted) decision. The receipt defaults to the effective
        return receipt, so a done incoming source transfer already
        shows as the receipt instead of asking again.

        :param fields_list: fields to compute defaults for.
        :return: defaults dict.
        """
        defaults = super().default_get(fields_list)
        parent = self.env["matiamobility.ncr"].browse(
            defaults.get("ncr_id") or self.env.context.get("default_ncr_id")
        )
        if parent.exists():
            defaults["ncr_id"] = parent.id
            # A new decision always starts blank: only the contextual
            # answers carry over, the rationale is written fresh.
            if defaults.get("mode") != "redecide":
                defaults["decision"] = parent.decision or False
                defaults["decision_note"] = parent.decision_note or False
            defaults["supplier_related"] = parent.supplier_related or False
            defaults["vendor_id"] = parent.vendor_id.id or False
            defaults["receipt_picking_id"] = (
                parent._effective_return_receipt().id or False
            )
            defaults["return_type"] = parent.return_type or False
            defaults["rework_instructions"] = (
                parent.rework_instructions or False
            )
            defaults["rework_adverse_effect"] = (
                parent.rework_adverse_effect or False
            )
            if parent.decision == "scrap" and parent.salvage_line_ids:
                # Resume salvaged recovered parts saved on the NCR
                # by an earlier Save (or entered on its form).
                defaults["salvage_line_ids"] = [
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "lot_id": line.lot_id.id or False,
                            "product_uom_qty": line.product_uom_qty,
                            "uom_id": line.uom_id.id,
                            "dest_location_id": (
                                line.dest_location_id.id or False
                            ),
                        },
                    )
                    for line in parent.salvage_line_ids
                ]
        return defaults

    def _salvage_vals(self):
        """Map the wizard recovered-parts rows to NCR line values.

        Blank rows (no product picked yet) are skipped; a picked
        product always carries its quantity, unit, and destination
        into the server-side salvage validation at sync time.

        :return: list of ``matiamobility.ncr.salvage.line`` dicts.
        """
        self.ensure_one()
        return [
            {
                "product_id": line.product_id.id,
                "lot_id": line.lot_id.id or False,
                "product_uom_qty": line.product_uom_qty,
                "uom_id": line.uom_id.id or False,
                "dest_location_id": (
                    line.dest_location_id.id or False
                ),
            }
            for line in self.salvage_line_ids.filtered("product_id")
        ]

    def _decide_vals(self):
        """Map wizard inputs to NCR values (plain-write compatible).

        A receipt equal to the source transfer is stored as
        empty: the source already counts as the receipt, so no duplicate
        link is kept. Repair hides the rationale input, so the adverse
        effect is copied onto the decision note here (typed once).

        :return: values for a plain NCR write.
        """
        self.ensure_one()
        receipt_id = self.receipt_picking_id.id or False
        source_id = self.ncr_id.picking_id.id or False
        if receipt_id and source_id and receipt_id == source_id:
            receipt_id = False
        decision_note = self.decision_note or False
        if self.decision == "rework":
            decision_note = self.rework_adverse_effect or False
        return {
            "decision": self.decision or False,
            "decision_note": decision_note,
            "supplier_related": self.supplier_related or False,
            "vendor_id": self.vendor_id.id or False,
            "receipt_picking_id": receipt_id,
            "return_type": self.return_type or False,
            "rework_instructions": self.rework_instructions or False,
            "rework_adverse_effect": self.rework_adverse_effect or False,
        }

    def action_save_decision(self):
        """Save the wizard inputs on the NCR without deciding.

        A plain write: no state change, no transition gates — the same
        writes inline editing would do. Phase locks and manager rights
        are still enforced by the NCR ``write()``. A ``split`` pick is
        never persisted: Save is a draft, only Submit records a decision.
        Recovered parts ride along: on a scrap pick they are synced
        onto the NCR (server-validated) so reopening resumes them;
        on any other pick saved salvage lines are cleared.

        :return: window-close action.
        """
        self.ensure_one()
        self.ncr_id._lock_for_button()
        vals = self._decide_vals()
        if vals.get("decision") == "split":
            vals["decision"] = False
        self.ncr_id.write(vals)
        if vals.get("decision") == "scrap":
            self.ncr_id._sync_salvage_lines(self._salvage_vals())
        else:
            self.ncr_id._clear_salvage_lines()
        return {"type": "ir.actions.act_window_close"}

    def action_submit_decision(self):
        """Validate and record the decision through the existing path.

        Completeness is validated with the SAME messages as the decide
        gate (``_check_state_requirements`` for ``decided`` runs before
        anything is written, so a blocked Submit persists nothing).
        When complete, the decided transition runs through
        ``action_decide`` (state/decider/date plus decision documents),
        never a parallel implementation. A Split pick is decided the
        same way; the split itself then waits for the header "Split by
        Decision" button, and the split wizard validates everything at
        confirm time.

        :return: action opening the decided NCR, or a relabel warning
            opening it next when the return carries repaired lots.
        """
        self.ensure_one()
        ncr = self.ncr_id
        ncr._lock_for_button()
        vals = self._decide_vals()
        ncr._check_state_requirements("decided", vals)
        ncr.write(vals)
        options = {}
        if vals.get("decision") == "scrap":
            options["salvage_line_ids"] = self._salvage_vals()
        ncr.action_decide(options=options)
        return self._relabel_action(ncr)

    def _relabel_action(self, ncr):
        """Open the NCR, warning first when repaired lots need relabeling.

        :param ncr: the decided NCR record.
        :return: form action, or a sticky warning carrying it as next.
        """
        form = {
            "type": "ir.actions.act_window",
            "name": ncr.name,
            "res_model": "matiamobility.ncr",
            "res_id": ncr.id,
            "views": [[False, "form"]],
            "view_mode": "form",
        }
        pairs = ncr._relabel_pairs()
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

    def action_confirm_decision(self):
        """Confirm dispatch by mode (Submit for decide, Confirm for new).

        :return: mode-specific confirm result.
        """
        self.ensure_one()
        if self.mode == "redecide":
            return self._confirm_redecide()
        return self.action_submit_decision()

    def _confirm_redecide(self):
        """Record the new decision through the NCR's re-decision.

        :return: split wizard action for Split, else the relabel-aware
            form action.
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
        if self.decision == "vendor_return":
            options["return_type"] = self.return_type or False
            options["supplier_related"] = self.supplier_related or False
            options["vendor_id"] = self.vendor_id.id or False
            receipt_id = self.receipt_picking_id.id or False
            source_id = self.ncr_id.picking_id.id or False
            if receipt_id and source_id and receipt_id == source_id:
                receipt_id = False
            options["receipt_picking_id"] = receipt_id
        if self.decision == "rework":
            # Repair hides the rationale input: the adverse effect is the
            # rationale (the server repeats this copy for direct API
            # callers, so the wizard and the API agree).
            options["decision_note"] = self.rework_adverse_effect
            options["rework_instructions"] = self.rework_instructions
            options["rework_adverse_effect"] = self.rework_adverse_effect
        if self.decision == "scrap":
            options["salvage_line_ids"] = self._salvage_vals()
        self.ncr_id.action_redecide(self.decision, options)
        if self.decision == "split":
            return self.ncr_id.action_open_split()
        return self._relabel_action(self.ncr_id)
