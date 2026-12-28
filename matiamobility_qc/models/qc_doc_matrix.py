# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Document & QC readiness matrix on product.template and product.document."""

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import product_pdf as pdf_helper

KIT_BOM_PRODUCT_NAMES = (
    "TekRMD Common Parts v2",
    "TekRMD Outdoor Parts",
    "TekRMD Seat Parts",
    "TekRMD Common Screws",
)
ROOT_BOM_CODE = "TEKRMD02"


class ProductDocument(models.Model):
    """Extend product.document with QMS document type and revision."""

    _inherit = "product.document"

    qc_doc_type = fields.Selection(
        string="QMS Document Type",
        selection=[
            ("gkk", "Incoming QC Form"),
            ("instruction", "Production Instruction"),
            ("drawing", "Technical Drawing"),
            ("final", "Final QC Form"),
            ("tracking", "Production Tracking Form"),
            ("other", "Other"),
        ],
        default="other",
        help="Classification of this document for QC readiness tracking.",
    )
    qc_revision = fields.Char(
        string="Revision",
        help="Document revision number (e.g. 00, 01, 02).",
    )


class ProductTemplate(models.Model):
    """Dynamic QC & document readiness fields for the Document Tracking matrix."""

    _inherit = "product.template"

    qc_doc_group = fields.Selection(
        string="QC Product Group",
        selection=[
            ("manufactured", "Manufactured"),
            ("purchased", "Purchased"),
            ("subcontract", "Subcontracted"),
            ("subcontract_manufactured", "Subcontract & Manufactured"),
            ("other", "Other"),
        ],
        compute="_compute_qc_doc_group",
        store=True,
        help="Automatically derived from TEKRMD02 tree, BoM types, and purchaseability.",
    )
    qc_is_kit_component = fields.Boolean(
        string="Main Kit",
        compute="_compute_qc_doc_group",
        store=True,
        help="True when this product is used in TekRMD kit or Common Screws BoMs.",
    )
    qc_workcenter_id = fields.Many2one(
        string="Work Center",
        comodel_name="mrp.workcenter",
        compute="_compute_qc_doc_group",
        store=True,
        help="Primary work center from the product's active manufacturing BoM.",
    )
    qc_has_plan = fields.Boolean(
        string="Has QC Plan",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_plan",
        help="True when an active QC inspection plan exists.",
    )
    qc_plan_version = fields.Integer(
        string="Plan Rev",
        compute="_compute_qc_doc_status",
        help="Active QC plan revision number.",
    )
    qc_active_plan_id = fields.Many2one(
        string="QC Plan",
        comodel_name="matiamobility.qc.plan",
        compute="_compute_qc_doc_status",
        help="Active plan linked from the tracking matrix: the incoming "
        "plan when both types exist, otherwise the tracking plan. "
        "Clicking the link opens the plan form.",
    )
    qc_has_incoming_plan = fields.Boolean(
        string="Incoming Control",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_incoming_plan",
        help="True when an active incoming-type control plan exists.",
    )
    qc_has_tracking_plan = fields.Boolean(
        string="Production Tracking",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_tracking_plan",
        help="True when an active production tracking plan exists.",
    )
    qc_has_production_plan = fields.Boolean(
        string="Production Control",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_production_plan",
        help="True when an active production control plan exists.",
    )
    qc_has_instruction = fields.Boolean(
        string="Has Instruction",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_instruction",
        help="True when a Production Instruction document is attached.",
    )
    qc_instruction_rev = fields.Char(
        string="Instruction Rev",
        compute="_compute_qc_doc_status",
        help="Latest Production Instruction revision.",
    )
    qc_has_drawing = fields.Boolean(
        string="Has Drawing (PDF)",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_drawing",
        help="True when a Technical Drawing PDF is attached.",
    )
    qc_has_image = fields.Boolean(
        string="Has Photo",
        compute="_compute_qc_doc_status",
        search="_search_qc_has_image",
        help="True when a product photo is uploaded.",
    )

    @api.depends(
        "bom_ids",
        "bom_ids.type",
        "bom_ids.active",
        "bom_ids.operation_ids.workcenter_id",
        "purchase_ok",
    )
    def _compute_qc_doc_group(self):
        """Compute product group, kit flag, and primary work center."""
        tree_tmpl_ids = self._get_tekrmd02_tree_template_ids()
        kit_tmpl_ids = self._get_kit_component_template_ids()
        for tmpl in self:
            tmpl.qc_is_kit_component = tmpl.id in kit_tmpl_ids
            if tree_tmpl_ids and tmpl.id not in tree_tmpl_ids:
                tmpl.qc_doc_group = "other"
                tmpl.qc_workcenter_id = False
                continue
            active_boms = tmpl.bom_ids.filtered(lambda b: b.active)
            bom_types = set(active_boms.mapped("type"))
            has_sub = "subcontract" in bom_types
            has_mfg = "normal" in bom_types
            if has_sub and has_mfg:
                tmpl.qc_doc_group = "subcontract_manufactured"
            elif has_sub:
                tmpl.qc_doc_group = "subcontract"
            elif has_mfg:
                tmpl.qc_doc_group = "manufactured"
            elif tmpl.purchase_ok:
                tmpl.qc_doc_group = "purchased"
            else:
                tmpl.qc_doc_group = "other"

            mfg_boms = active_boms.filtered(lambda b: b.type == "normal")
            workcenters = mfg_boms.mapped("operation_ids.workcenter_id")
            tmpl.qc_workcenter_id = workcenters[:1].id if workcenters else False

    @api.model
    def _get_tekrmd02_tree_template_ids(self):
        """Return all product.template IDs in the TEKRMD02 BoM hierarchy."""
        root_tmpls = self.env["product.template"].search(
            [("default_code", "=", ROOT_BOM_CODE)]
        )
        if not root_tmpls:
            return set()
        visited = set(root_tmpls.ids)
        queue = list(root_tmpls.ids)
        while queue:
            boms = self.env["mrp.bom"].search(
                [("active", "=", True), ("product_tmpl_id", "in", queue)]
            )
            next_ids = set(
                boms.mapped("bom_line_ids.product_id.product_tmpl_id").ids
            ) - visited
            visited |= next_ids
            queue = list(next_ids)
        return visited

    @api.model
    def _get_kit_component_template_ids(self):
        """Return set of product.template IDs used in TekRMD kit BoMs."""
        kit_boms = self.env["mrp.bom"].search(
            [
                ("active", "=", True),
                ("product_tmpl_id.name", "in", KIT_BOM_PRODUCT_NAMES),
            ]
        )
        return set(kit_boms.mapped("bom_line_ids.product_id.product_tmpl_id").ids)

    def _compute_qc_doc_status(self):
        """Batch-compute plan, instruction, drawing, and photo status."""
        if not self:
            return
        plans = self.env["matiamobility.qc.plan"].search(
            [("product_tmpl_id", "in", self.ids), ("active", "=", True)]
        )
        # Per-type plan presence for the matrix columns: the approved
        # revision wins, otherwise the newest active one. The generic
        # linked plan (qc_active_plan_id) prefers incoming, then
        # production control, then tracking.
        def _pick(tmpl_id, plan_type):
            cand = plans.filtered(
                lambda pl: pl.product_tmpl_id.id == tmpl_id
                and pl.plan_type == plan_type
            )
            return (cand.filtered("reviewed_by")[:1] or cand[:1])

        plan_map = {}
        for tmpl in self:
            for ptype in (
                "incoming",
                "production_control",
                "production_tracking",
            ):
                picked = _pick(tmpl.id, ptype)
                if picked:
                    plan_map.setdefault(tmpl.id, picked)
                    break
        # Instruction plans also count as "instruction available".
        instr_plan_ver = {
            p.product_tmpl_id.id: p.version
            for p in plans.filtered(lambda p: p.plan_type == "instruction")
        }

        docs = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "in", self.ids),
                ("active", "=", True),
            ]
        )
        instr_map = {}
        drawing_set = set()
        for doc in docs:
            if doc.qc_doc_type == "instruction":
                instr_map[doc.res_id] = doc.qc_revision or "00"
            elif doc.qc_doc_type == "drawing" or (
                doc.mimetype == "application/pdf"
                and doc.qc_doc_type == "other"
            ):
                drawing_set.add(doc.res_id)

        for tmpl in self:
            linked_plan = plan_map.get(tmpl.id)
            tmpl.qc_has_incoming_plan = bool(_pick(tmpl.id, "incoming"))
            tmpl.qc_has_tracking_plan = bool(
                _pick(tmpl.id, "production_tracking")
            )
            tmpl.qc_has_production_plan = bool(
                _pick(tmpl.id, "production_control")
            )
            tmpl.qc_has_plan = bool(linked_plan)
            tmpl.qc_plan_version = linked_plan.version if linked_plan else 0
            tmpl.qc_active_plan_id = linked_plan.id if linked_plan else False
            instr_rev = instr_map.get(tmpl.id, "")
            if not instr_rev and tmpl.id in instr_plan_ver:
                instr_rev = str(instr_plan_ver[tmpl.id])
            tmpl.qc_has_instruction = bool(instr_rev)
            tmpl.qc_instruction_rev = instr_rev
            tmpl.qc_has_drawing = tmpl.id in drawing_set
            tmpl.qc_has_image = bool(tmpl.image_128)

    def _plan_form_action(self, plan):
        """Build the form-opening action for one plan revision.

        :param plan: single ``matiamobility.qc.plan`` record.
        :return: ``ir.actions.act_window`` dict (form, current target).
        """
        views = [[False, "form"]]
        if plan.plan_type == "instruction":
            # Instruction plans have their own form (steps, no criteria).
            views = [
                [
                    self.env.ref("matiamobility_qc.view_qc_plan_list").id,
                    "list",
                ],
                [
                    self.env.ref(
                        "matiamobility_qc.view_qc_plan_form_instruction"
                    ).id,
                    "form",
                ],
            ]
        elif plan.plan_type in ("incoming", "production_control"):
            # Control-pair plans have their own simplified form.
            views = [
                [
                    self.env.ref("matiamobility_qc.view_qc_plan_list").id,
                    "list",
                ],
                [
                    self.env.ref(
                        "matiamobility_qc.view_qc_plan_form_incoming"
                    ).id,
                    "form",
                ],
            ]
        return {
            "type": "ir.actions.act_window",
            "name": plan.display_name,
            "res_model": "matiamobility.qc.plan",
            "res_id": plan.id,
            "view_mode": "form",
            "views": views,
        }

    def _open_typed_plan(self, plan_type):
        """Open this product's active plan of one type (approved first).

        :param plan_type: ``matiamobility.qc.plan`` type key.
        :return: ``ir.actions.act_window`` dict for the plan form.
        :raises UserError: when no active plan of the type exists.
        """
        self.ensure_one()
        plans = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "=", self.id),
                ("active", "=", True),
                ("plan_type", "=", plan_type),
            ]
        )
        plan = plans.filtered("reviewed_by")[:1] or plans[:1]
        if not plan:
            type_labels = {
                "incoming": self.env._("Incoming Control"),
                "production_tracking": self.env._("Production Tracking"),
                "production_control": self.env._("Production Control"),
                "instruction": self.env._("Production Instruction"),
            }
            raise UserError(
                self.env._(
                    "No active %(type)s plan is attached to %(product)s."
                )
                % {
                    "type": type_labels.get(plan_type, plan_type),
                    "product": self.display_name,
                }
            )
        return self._plan_form_action(plan)

    def action_open_incoming_plan(self):
        """Open the active incoming-type control plan form.

        :return: ``ir.actions.act_window`` dict.
        """
        return self._open_typed_plan("incoming")

    def action_open_tracking_plan(self):
        """Open the active production tracking plan form.

        :return: ``ir.actions.act_window`` dict.
        """
        return self._open_typed_plan("production_tracking")

    def action_open_production_plan(self):
        """Open the active production control plan form.

        :return: ``ir.actions.act_window`` dict.
        """
        return self._open_typed_plan("production_control")

    def action_open_instruction(self):
        """Open instruction steps when planned, else the instruction PDF.

        :return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        plans = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "=", self.id),
                ("active", "=", True),
                ("plan_type", "=", "instruction"),
            ]
        )
        plan = plans.filtered("reviewed_by")[:1] or plans[:1]
        if plan:
            return self._plan_form_action(plan)
        return self.action_open_instruction_pdf()

    def action_open_active_qc_plan(self):
        """Open the active plan form (incoming preferred, else tracking).

        Same selection rule as the matrix link column. The button is
        visible only when an active plan exists; the error below
        serves direct RPC callers.

        :return: ``ir.actions.act_window`` dict (form, current target).
        """
        self.ensure_one()
        plans = self.env["matiamobility.qc.plan"].search(
            [("product_tmpl_id", "=", self.id), ("active", "=", True)]
        )
        approved = plans.filtered("reviewed_by")
        plan = (
            approved.filtered(
                lambda p: p.plan_type in ("incoming", "production_control")
            )[:1]
            or approved[:1]
            or plans.filtered(
                lambda p: p.plan_type in ("incoming", "production_control")
            )[:1]
            or plans[:1]
        )
        if not plan:
            raise UserError(
                self.env._("No active QC plan is attached to %(product)s.")
                % {"product": self.display_name}
            )
        return self._plan_form_action(plan)

    def action_open_qc_plans(self):
        """Open QC inspection plans for this product template."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Plans"),
            "res_model": "matiamobility.qc.plan",
            "view_mode": "list,form",
            "domain": [("product_tmpl_id", "=", self.id)],
            "context": {"default_product_tmpl_id": self.id},
        }

    @staticmethod
    def _status_domain(template_ids, operator, value):
        """Build the domain matching templates with/without a doc status.

        :param template_ids: ids of templates having the status.
        :param operator: search operator (``=``/``!=`` expected).
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        want = bool(value)
        if operator in ("!=", "<>"):
            want = not want
        return [("id", "in" if want else "not in", sorted(template_ids))]

    def _search_qc_has_plan(self, operator, value):
        """Search templates by active QC plan presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        plans = self.env["matiamobility.qc.plan"].search(
            [("active", "=", True), ("plan_type", "!=", "instruction")]
        )
        return self._status_domain(
            set(plans.mapped("product_tmpl_id").ids), operator, value
        )

    def _search_by_plan_types(self, plan_types, operator, value):
        """Search templates by active plan presence for given types.

        :param plan_types: plan type keys to match.
        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        plans = self.env["matiamobility.qc.plan"].search(
            [("active", "=", True), ("plan_type", "in", list(plan_types))]
        )
        return self._status_domain(
            set(plans.mapped("product_tmpl_id").ids), operator, value
        )

    def _search_qc_has_incoming_plan(self, operator, value):
        """Search templates by active incoming-type plan presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        return self._search_by_plan_types(("incoming",), operator, value)

    def _search_qc_has_tracking_plan(self, operator, value):
        """Search templates by active tracking plan presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        return self._search_by_plan_types(
            ("production_tracking",), operator, value
        )

    def _search_qc_has_production_plan(self, operator, value):
        """Search templates by active production control plan presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        return self._search_by_plan_types(
            ("production_control",), operator, value
        )

    def _search_qc_has_instruction(self, operator, value):
        """Search templates by Production Instruction document presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        docs = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("active", "=", True),
                ("qc_doc_type", "=", "instruction"),
            ]
        )
        tmpl_ids = set(docs.mapped("res_id"))
        # Step-by-step instruction plans count as available too.
        instr_plans = self.env["matiamobility.qc.plan"].search(
            [("plan_type", "=", "instruction"), ("active", "=", True)]
        )
        tmpl_ids |= set(instr_plans.mapped("product_tmpl_id").ids)
        return self._status_domain(tmpl_ids, operator, value)

    def _search_qc_has_drawing(self, operator, value):
        """Search templates by technical drawing presence (compute rule).

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        docs = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("active", "=", True),
                "|",
                ("qc_doc_type", "=", "drawing"),
                "&",
                ("mimetype", "=", "application/pdf"),
                ("qc_doc_type", "=", "other"),
            ]
        )
        return self._status_domain(set(docs.mapped("res_id")), operator, value)

    def _search_qc_has_image(self, operator, value):
        """Search templates by product photo presence.

        :param operator: search operator.
        :param value: searched boolean value.
        :return: domain list on ``id``.
        """
        tmpls = self.env["product.template"].search(
            [("image_128", "!=", False)]
        )
        return self._status_domain(set(tmpls.ids), operator, value)

    def action_open_drawing_pdf(self):
        """Open this template's technical drawing PDF in a large popup.

        Same convention and popup as the plan/NCR drawing buttons. The
        button is visible only when such a PDF exists; the error below
        serves direct RPC callers.

        :return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        return pdf_helper.open_product_pdf_action(
            self.env, self, self.display_name
        )

    def action_open_instruction_pdf(self):
        """Open the latest Production Instruction PDF in a large popup.

        Picks the active instruction document with the highest revision
        (then newest record). The button is visible only when one
        exists; the error below serves direct RPC callers.

        :return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        docs = self.env["product.document"].search(
            [
                ("res_model", "=", "product.template"),
                ("res_id", "=", self.id),
                ("active", "=", True),
                ("qc_doc_type", "=", "instruction"),
            ],
            order="qc_revision desc, id desc",
        )
        if not docs:
            raise UserError(
                self.env._(
                    "No production instruction is attached to %(product)s."
                )
                % {"product": self.display_name}
            )
        picked = docs[0]
        preview = self.env["matiamobility.ncr.pdf.preview"].create(
            {
                "name": picked.name,
                "attachment_id": picked.ir_attachment_id.id,
            }
        )
        return {
            "type": "ir.actions.act_window",
            "name": picked.name,
            "res_model": "matiamobility.ncr.pdf.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref("matiamobility_qc.view_ncr_pdf_preview_form").id,
                    "form",
                )
            ],
            "target": "new",
        }

    def action_open_product_image(self):
        """Open the product photo in a large popup.

        :return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": "product.template",
            "res_id": self.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref("matiamobility_qc.view_qc_product_image_popup").id,
                    "form",
                )
            ],
            "target": "new",
        }

    def action_open_product_documents(self):
        """Open attached documents for this product template."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Documents"),
            "res_model": "product.document",
            "view_mode": "kanban,list,form",
            "domain": [
                ("res_model", "=", "product.template"),
                ("res_id", "=", self.id),
            ],
            "context": {
                "default_res_model": "product.template",
                "default_res_id": self.id,
            },
        }


class MrpBom(models.Model):
    """Recompute qc_doc_group on kit components when TekRMD kit BoMs change."""

    _inherit = "mrp.bom"

    def write(self, vals):
        """Trigger qc_doc_group recompute when kit BoM lines change."""
        affected_tmpls = self.mapped("bom_line_ids.product_id.product_tmpl_id")
        res = super().write(vals)
        if "bom_line_ids" in vals or "active" in vals:
            new_tmpls = self.mapped("bom_line_ids.product_id.product_tmpl_id")
            (affected_tmpls | new_tmpls)._compute_qc_doc_group()
        return res
