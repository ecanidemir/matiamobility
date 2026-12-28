# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inspection plans per product template (revisioned)."""

from xml.sax.saxutils import escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import product_pdf as pdf_helper


class QcPlan(models.Model):
    """Revisioned inspection plan: HTML instruction + PDF drawings + criteria."""

    _name = "matiamobility.qc.plan"
    _description = "QC Inspection Plan"
    _inherit = ["mail.thread"]
    _order = "product_tmpl_id, version desc"

    name = fields.Char(
        string="Plan Name",
        required=True,
        help="Auto-generated label (<TEMPLATE CODE> Rev <N>); the real "
        "identity is the product template, plan type and revision. "
        "Not shown on the forms.",
    )
    product_tmpl_id = fields.Many2one(
        string="Product Template",
        comodel_name="product.template",
        required=True,
        ondelete="cascade",
        help="Product template this plan inspects.",
    )
    product_image_1920 = fields.Binary(
        string="Product Image",
        related="product_tmpl_id.image_1920",
        readonly=True,
        help="Product photo from the template, shown for recognition.",
    )
    bom_html = fields.Html(
        string="BoM List",
        compute="_compute_bom_html",
        help="Read-only component list of the product's active BoMs, "
        "shown above the plan tabs.",
    )
    bom_fingerprint = fields.Char(
        string="BoM Fingerprint",
        copy=False,
        help="Snapshot of the product BoMs (components and quantities) "
        "taken when this revision was created, approved or bumped.",
    )
    bom_changed = fields.Boolean(
        string="BoM Changed",
        compute="_compute_bom_changed",
        help="True when the product's active BoMs differ from the "
        "snapshot taken for this revision.",
    )
    has_active_bom = fields.Boolean(
        string="Has Active BoM",
        compute="_compute_has_active_bom",
        store=True,
        help="True when the product template has an active bill of "
        "materials.",
    )

    @api.depends(
        "product_tmpl_id.bom_ids",
        "product_tmpl_id.bom_ids.active",
    )
    def _compute_has_active_bom(self):
        """Mirror whether the product template has an active BoM.

        Stored so the Plans menus can filter the incoming and
        production control listings by it.

        :return: None (writes computed field).
        """
        for plan in self:
            plan.has_active_bom = bool(
                plan.product_tmpl_id.bom_ids.filtered("active")
            )
    qc_product_main_kit = fields.Boolean(
        string="Main Kit",
        related="product_tmpl_id.qc_is_kit_component",
        store=True,
        readonly=True,
        help="True when the plan's product is a TekRMD main-kit component; "
        "drives the Main Kit filter/grouping in plan lists.",
    )
    is_approved = fields.Boolean(
        string="Approved",
        compute="_compute_is_approved",
        help="True when a quality manager approved this revision.",
    )
    inplace_edit = fields.Boolean(
        string="In-Place Correction",
        default=False,
        copy=False,
        help="While on, managers may fix this approved revision "
        "without a revision increase; every change is logged in "
        "the chatter with old/new values.",
    )
    plan_image_ids = fields.One2many(
        string="Main Images",
        comodel_name="matiamobility.qc.plan.image",
        inverse_name="plan_id",
        copy=False,
        help="Plan-level main photos, shown above the tabs.",
    )
    plan_images_html = fields.Html(
        string="Main Images",
        compute="_compute_plan_images_html",
        help="Main photos of this plan, shown above the tabs.",
    )

    @api.depends(
        "plan_image_ids.image",
        "plan_image_ids.sequence",
        "plan_image_ids.plan_id",
        "plan_type",
    )
    def _compute_plan_images_html(self):
        """Render main photos as clickable thumbnails (incoming/production control pair).

        :return: None (writes computed field).
        """
        for plan in self:
            if plan.plan_type not in ("incoming", "production_control") or not plan.plan_image_ids:
                plan.plan_images_html = False
                continue
            thumbs = "".join(
                f'<a href="/web/image/matiamobility.qc.plan.image/{photo.id}/image" target="_blank">'
                f'<img src="/web/image/matiamobility.qc.plan.image/{photo.id}/image" '
                'style="height:240px;width:240px;max-width:none;'
                'object-fit:cover;border-radius:4px;"/></a>'
                for photo in plan.plan_image_ids.filtered("image")
            )
            plan.plan_images_html = (
                f'<div style="display:flex;flex-wrap:wrap;gap:8px;">{thumbs}</div>'
                if thumbs
                else False
            )

    edit_blocked_by_draft = fields.Boolean(
        string="Newer Draft Exists",
        compute="_compute_edit_blocked_by_draft",
        help="True while a newer unapproved draft revision exists; "
        "starting another Edit is blocked until it is approved or "
        "deactivated.",
    )

    @api.depends(
        "product_tmpl_id", "plan_type", "reviewed_by", "active", "version"
    )
    def _compute_edit_blocked_by_draft(self):
        """Flag approved plans superseded by an open draft copy.

        :return: None (writes computed field).
        """
        for plan in self:
            plan.edit_blocked_by_draft = bool(
                plan.reviewed_by
                and self.search_count(
                    [
                        ("product_tmpl_id", "=", plan.product_tmpl_id.id),
                        ("plan_type", "=", plan.plan_type),
                        ("active", "=", True),
                        ("reviewed_by", "=", False),
                        ("version", ">", plan.version),
                    ]
                )
            )

    is_superseded_approved = fields.Boolean(
        string="Superseded Approved Revision",
        compute="_compute_is_superseded_approved",
        help="True while a newer approved revision exists for the same "
        "product and type; this revision is only an archive.",
    )

    @api.depends(
        "product_tmpl_id", "plan_type", "reviewed_by", "version"
    )
    def _compute_is_superseded_approved(self):
        """Flag approved revisions replaced by a newer approved one.

        :return: None (writes computed field).
        """
        for plan in self:
            plan.is_superseded_approved = bool(
                plan.reviewed_by
                and self.with_context(active_test=False).search_count(
                    [
                        ("product_tmpl_id", "=", plan.product_tmpl_id.id),
                        ("plan_type", "=", plan.plan_type),
                        ("reviewed_by", "!=", False),
                        ("version", ">", plan.version),
                    ]
                )
            )

    @api.depends("reviewed_by")
    def _compute_is_approved(self):
        """Mirror the approval stamp as a list-friendly flag.

        :return: None (writes computed field).
        """
        for plan in self:
            plan.is_approved = bool(plan.reviewed_by)

    @api.model
    def _bom_fingerprint(self, product_tmpl):
        """Fingerprint the product's active BoMs (components + quantities).

        :param product_tmpl: product.template record.
        :return: stable string, empty when the product has no active BoM.
        """
        parts = []
        for bom in product_tmpl.bom_ids.filtered("active").sorted("id"):
            lines = []
            for line in bom.bom_line_ids:
                lines.append(
                    (
                        line.product_id.id,
                        line.product_uom_id.id,
                        "%.6f" % (line.product_qty or 0.0),
                    )
                )
            lines.sort()
            body = ";".join(
                f"{pid}:{qty}@{uom_id}" for pid, uom_id, qty in lines
            )
            parts.append(f"{bom.id}|{body}")
        return "|".join(parts)

    @api.depends(
        "bom_fingerprint",
        "product_tmpl_id",
        "product_tmpl_id.bom_ids",
        "product_tmpl_id.bom_ids.active",
        "product_tmpl_id.bom_ids.bom_line_ids",
        "product_tmpl_id.bom_ids.bom_line_ids.product_id",
        "product_tmpl_id.bom_ids.bom_line_ids.product_uom_id",
        "product_tmpl_id.bom_ids.bom_line_ids.product_qty",
    )
    def _compute_bom_changed(self):
        """Flag revisions whose BoM snapshot no longer matches reality.

        :return: None (writes computed field).
        """
        for plan in self:
            plan.bom_changed = bool(plan.bom_fingerprint) and (
                plan.bom_fingerprint
                != self._bom_fingerprint(plan.product_tmpl_id)
            )

    def _seed_main_image_from_template(self, force=False):
        """Copy the template photo as this plan's first main image.

        Incoming plans only, and only while the plan has no main
        images yet. The copy is a snapshot: later template photo
        changes do not propagate (like criterion defaults).

        :param force: seed approved revisions too (migration only).
        :return: None (creates image records).
        """
        image_model = self.env["matiamobility.qc.plan.image"]
        for plan in self:
            if plan.plan_type != "incoming" or plan.plan_image_ids:
                continue
            if plan.reviewed_by and not force:
                continue
            if not plan.active and not force:
                continue
            photo = plan.product_tmpl_id.image_1920
            if not photo:
                continue
            image_model.with_context(
                qc_skip_rev_log=True, qc_allow_frozen_lines=True
            ).create(
                {"plan_id": plan.id, "sequence": 10, "image": photo}
            )

    def _sync_bom_fingerprint(self):
        """Refresh instruction plans' BoM snapshot (create/approve/bump).

        :return: None.
        """
        for plan in self.filtered(lambda p: p.plan_type == "instruction"):
            fingerprint = self._bom_fingerprint(plan.product_tmpl_id)
            if fingerprint != plan.bom_fingerprint:
                plan.with_context(qc_skip_rev_log=True).write(
                    {"bom_fingerprint": fingerprint}
                )

    @api.depends("product_tmpl_id")
    def _compute_bom_html(self):
        """Render the product's active BoMs as read-only HTML lists.

        :return: None (writes computed field).
        """
        for plan in self:
            boms = plan.product_tmpl_id.bom_ids.filtered("active")
            if not boms:
                plan.bom_html = False
                continue
            blocks = []
            for bom in boms:
                title = bom.code or bom.display_name
                items = "".join(
                    "<li>%s &times; %s %s</li>"
                    % (
                        escape(line.product_id.display_name),
                        line.product_qty,
                        escape(line.product_uom_id.name or ""),
                    )
                    for line in bom.bom_line_ids
                )
                blocks.append(
                    f"<p><strong>{escape(title)}</strong></p><ul>{items}</ul>"
                )
            plan.bom_html = "".join(blocks)
    # Selection mirrors product.template.qc_doc_group (qc_doc_matrix);
    # keep the two lists in sync. Only used to show/hide the Purchase tab.
    qc_group = fields.Selection(
        string="QC Product Group",
        selection=[
            ("manufactured", "Manufactured"),
            ("purchased", "Purchased"),
            ("subcontract", "Subcontracted"),
            ("subcontract_manufactured", "Subcontract & Manufactured"),
            ("other", "Other"),
        ],
        related="product_tmpl_id.qc_doc_group",
        readonly=True,
    )
    purchase_description = fields.Text(
        string="Purchase Description",
        related="product_tmpl_id.description_purchase",
        readonly=False,
        help="Purchase description of the template; editable here and "
        "kept in sync with the product.",
    )
    product_seller_ids = fields.One2many(
        string="Suppliers",
        comodel_name="product.supplierinfo",
        compute="_compute_product_seller_ids",
        help="Registered suppliers of the template for the allowed "
        "companies (read-only here; maintain them on the product).",
    )

    @api.depends(
        "product_tmpl_id",
        "product_tmpl_id.seller_ids",
        "product_tmpl_id.seller_ids.company_id",
    )
    def _compute_product_seller_ids(self):
        """Suppliers of the template scoped to the allowed companies.

        A plain related One2many returns the ids of ALL supplierinfo
        records of the template; the web client then reads them by id
        and a record owned by another company raises AccessError under
        the company record rule (the browser env only carries the
        current company). Searching with the company scope instead
        keeps foreign-company rows out of the result entirely.
        """
        for plan in self:
            if not plan.product_tmpl_id:
                plan.product_seller_ids = self.env["product.supplierinfo"]
            else:
                plan.product_seller_ids = self.env["product.supplierinfo"].search(
                    [
                        ("product_tmpl_id", "=", plan.product_tmpl_id.id),
                        ("company_id", "in", self.env.companies.ids),
                    ]
                )

    plan_type = fields.Selection(
        string="Plan Type",
        selection=[
            ("incoming", "Incoming Control"),
            ("production_tracking", "Production Tracking"),
            ("production_control", "Production Control"),
            ("instruction", "Production Instruction"),
        ],
        required=True,
        default="incoming",
        help="Incoming Control plans run at warehouse receipt. Production "
        "control plans run as the final quality check after a "
        "manufacturing order. Incoming control and production control form a "
        "pair: a product normally has one control plan, and each flow "
        "resolves to the other type when its own type has no plan. "
        "Production tracking plans hold the producer's own assembly "
        "tests, run during the manufacturing order (electronics work "
        "center). One approved active plan per type and template; "
        "drafts may coexist.",
    )
    version = fields.Integer(
        string="Revision",
        required=True,
        default=0,
        readonly=True,
        copy=False,
        help="Revision number, assigned automatically: 0 for the first "
        "revision. Quality managers start the next draft with the "
        "Edit button (this revision stays approved until the draft "
        "is approved). Cannot be entered manually.",
    )
    active = fields.Boolean(
        string="Active",
        default=True,
        help="Only one approved active plan per template and type; "
        "checks use the approved one when present.",
    )
    html_instruction = fields.Html(
        string="Instruction",
        sanitize=True,
        help="Work instruction shown to the inspector during the check.",
    )
    source_ref = fields.Char(
        string="Source",
        help="Source document reference (e.g. MTRWI1402 Rev:02). "
        "Editable by the quality manager; changes are logged in "
        "the chatter like any other content change.",
    )
    rev_change_pending = fields.Boolean(
        string="Revision Change Pending",
        default=False,
        help="True while a content change on this draft revision "
        "awaits the manager decision (increase revision or keep).",
    )
    rev_log_armed = fields.Boolean(
        string="Revision Log Armed",
        default=True,
        copy=False,
        help="While off, content changes are not flagged or logged "
        "in the chatter (initial import). Copying a revision and "
        "approving re-arm it.",
    )
    prepared_by = fields.Many2one(
        string="Prepared By",
        comodel_name="res.users",
        default=lambda self: self.env.user,
        readonly=True,
        help="User who prepared this revision. Set automatically.",
    )
    prepare_date = fields.Date(
        string="Preparation Date",
        default=fields.Date.context_today,
        readonly=True,
        help="Date the revision was prepared. Set automatically.",
    )
    reviewed_by = fields.Many2one(
        string="Reviewed By",
        comodel_name="res.users",
        readonly=True,
        help="Reviewer who approved this revision. "
        "Must differ from the preparer. Set automatically.",
    )
    review_date = fields.Date(
        string="Review Date",
        readonly=True,
        help="Date the revision was approved. Set automatically.",
    )
    line_ids = fields.One2many(
        string="Criteria",
        comodel_name="matiamobility.qc.plan.line",
        inverse_name="plan_id",
        help="Inspection criteria of this revision.",
    )
    has_drawing_pdf = fields.Boolean(
        string="Has Technical Drawing",
        compute="_compute_has_drawing_pdf",
        help="True when a <Internal Reference>.pdf drawing is attached "
        "to the product template.",
    )

    _name_version_unique = models.Constraint(
        "UNIQUE(product_tmpl_id, plan_type, version)",
        # pylint: disable-next=prefer-env-translation
        _("Plan revision must be unique per product template."),
    )

    @api.ondelete(at_uninstall=False)
    def _unlink_if_active(self):
        """Block deletion of the active plan; deactivate instead.

        Past checks keep their snapshot, but deleting the active plan
        would break the next check with a confusing error.

        :raises UserError: when an active plan is deleted.
        """
        if any(plan.active for plan in self):
            raise UserError(
                self.env._("Deactivate the plan instead of deleting it.")
            )

    @api.constrains("product_tmpl_id", "active", "reviewed_by")
    def _check_single_active(self):
        """Enforce one approved active plan per template and type.

        Draft revisions may coexist with the approved operative one
        (the Edit flow starts a draft copy while the approved
        revision stays active); only the approved slot is unique.

        :raises ValidationError: when a second approved active plan exists.
        """
        for plan in self:
            if (
                plan.active
                and plan.reviewed_by
                and self.search_count(
                    [
                        ("product_tmpl_id", "=", plan.product_tmpl_id.id),
                        ("plan_type", "=", plan.plan_type),
                        ("active", "=", True),
                        ("reviewed_by", "!=", False),
                        ("id", "!=", plan.id),
                    ]
                )
            ):
                raise ValidationError(
                    self.env._(
                        "Only one approved active %(plan_type)s plan "
                        "is allowed for %(tmpl)s.",
                        plan_type=plan.plan_type,
                        tmpl=plan.product_tmpl_id.display_name,
                    )
                )

    @api.depends("product_tmpl_id")
    def _compute_has_drawing_pdf(self):
        """Pick the template's convention-named drawing PDF, if any.

        :return: None (writes computed field).
        """
        pdf_map = pdf_helper.compute_pdf_map(self.env, self.product_tmpl_id)
        for plan in self:
            plan.has_drawing_pdf = bool(
                plan.product_tmpl_id
            ) and pdf_map.get(plan.product_tmpl_id.id) is not None

    def copy(self, default=None):
        """Duplicate a revision as a fresh unapproved draft.

        Approval stamps never carry over: the copy starts prepared
        by the copier, today, unreviewed.

        :param default: extra defaults.
        :return: the new record.
        """
        default = dict(default or {})
        existing = self.env["matiamobility.qc.plan"].with_context(
            active_test=False
        ).search(
            [("product_tmpl_id", "=", self.product_tmpl_id.id)],
            order="version desc",
            limit=1,
        )
        new_version = (existing.version or 0) + 1
        default.update(
            {
                "name": self._auto_plan_name(
                    self.product_tmpl_id.id, new_version
                ),
                "reviewed_by": False,
                "review_date": False,
                "prepared_by": self.env.user.id,
                "prepare_date": fields.Date.context_today(self),
                "active": False,
                "version": new_version,
            }
        )
        # Copied criteria land under the new inactive parent in the
        # same create; the frozen-lines bypass (manager-gated, same
        # pattern as edit-revision archiving) lets them through.
        copied = super(
            QcPlan, self.with_context(qc_allow_frozen_lines=True)
        ).copy(default)
        if self.line_ids and not copied.line_ids:
            copied.with_context(qc_allow_frozen_lines=True).write(
                {
                    "line_ids": [
                        (
                            0,
                            0,
                            {
                                "sequence": line.sequence,
                                "name": line.name,
                                "target_value": line.target_value,
                                "criterion_id": line.criterion_id.id
                                or False,
                            },
                        )
                        for line in self.line_ids
                    ]
                }
            )
        return copied

    @api.model
    def _auto_plan_name(self, product_tmpl_id, version):
        """Build the automatic plan label from template and revision.

        :param product_tmpl_id: template id (or False).
        :param version: revision number.
        :return: ``<CODE> Rev <N>`` label, or False without a template.
        """
        if isinstance(product_tmpl_id, (list, tuple)):
            product_tmpl_id = product_tmpl_id[0] if product_tmpl_id else False
        if not product_tmpl_id:
            return False
        tmpl = self.env["product.template"].browse(product_tmpl_id)
        label = tmpl.default_code or tmpl.name
        if not label:
            return False
        return f"{label} Rev {version or 0}"

    @api.depends(
        "product_tmpl_id.display_name",
        "product_tmpl_id.default_code",
        "product_tmpl_id.name",
        "plan_type",
        "version",
        "name",
    )
    @api.depends_context("lang")
    def _compute_display_name(self):
        """Show product, plan type and revision instead of the label.

        The form title bar and every plan selection render this
        computed name, so the legacy free-text ``name`` (imported
        labels like ``<CODE> - Incoming QC Plan``) never reaches the
        user. The type words are translated for the current language.

        :return: None (writes computed field).
        """
        type_labels = {
            "incoming": self.env._("Incoming Control"),
            "production_tracking": self.env._("Production Tracking"),
            "production_control": self.env._("Production Control"),
            "instruction": self.env._("Production Instruction"),
        }
        for plan in self:
            tmpl = plan.product_tmpl_id
            type_label = type_labels.get(plan.plan_type)
            if tmpl and type_label:
                plan.display_name = (
                    f"{tmpl.display_name} — {type_label} "
                    f"Rev {plan.version or 0}"
                )
            elif tmpl:
                plan.display_name = tmpl.display_name
            else:
                plan.display_name = plan.name or (
                    f"matiamobility.qc.plan,{plan.id}"
                )

    def _pair_blocker(self, plan_type, tmpl_id, exclude_id=False):
        """Find an active plan of the other control-pair type.

        Incoming quality and production control form a pair: a
        product normally has one control plan serving both flows, so
        a second active plan of the other type would drift apart.

        :param plan_type: candidate plan type.
        :param tmpl_id: product template id.
        :param exclude_id: record to skip, or False.
        :return: blocking plan recordset (empty when none).
        """
        pair = ("incoming", "production_control")
        if plan_type not in pair or not tmpl_id:
            return self.browse()
        other_type = pair[0] if plan_type == pair[1] else pair[1]
        domain = [
            ("product_tmpl_id", "=", tmpl_id),
            ("plan_type", "=", other_type),
            ("active", "=", True),
        ]
        if exclude_id:
            domain.append(("id", "!=", exclude_id))
        return self.with_context(active_test=False).search(domain, limit=1)

    @api.model_create_multi
    def create(self, vals_list):
        """Reject preseeded approval stamps at creation.

        :param vals_list: list of value dicts.
        :raises UserError: when stamps are preseeded by hand.
        :return: created recordset.
        """
        # The plan name is an automatic label, never typed by hand:
        # plans created from the forms arrive without one.
        for vals in vals_list:
            if not vals.get("name") and vals.get("product_tmpl_id"):
                vals["name"] = self._auto_plan_name(
                    vals.get("product_tmpl_id"), vals.get("version") or 0
                )
        # Archived copies (edit-revision) carry their stamps under
        # BOTH contexts from a manager; a bare stamp context from a
        # preparer-manager must not mint an approved plan.
        archive_ok = (
            self.env.context.get("qc_plan_stamp")
            and self.env.context.get("qc_allow_frozen_lines")
            and self.env.user._is_ncr_manager_or_admin()
        )
        if archive_ok:
            # Source-match: the only legitimate archive is the one
            # action_edit_revision just bumped (same template at
            # version+1, freshly unreviewed, prepared by the caller
            # today). Anything else is a minted approval.
            today = fields.Date.context_today(self)
            for vals in vals_list:
                if not (vals.get("reviewed_by") or vals.get("review_date")):
                    continue
                if vals.get("prepared_by") == vals.get("reviewed_by"):
                    raise UserError(
                        self.env._(
                            "Archived revisions can only be created by "
                            "reopening an approved revision."
                        )
                    )
                source = self.env["matiamobility.qc.plan"].with_context(
                    active_test=False
                ).search(
                    [
                        (
                            "product_tmpl_id",
                            "=",
                            vals.get("product_tmpl_id"),
                        ),
                        ("version", "=", (vals.get("version") or 0) + 1),
                        ("reviewed_by", "=", False),
                        ("prepared_by", "=", self.env.user.id),
                        ("prepare_date", "=", fields.Date.to_string(today)),
                    ],
                    limit=1,
                )
                if not source:
                    raise UserError(
                        self.env._(
                            "Archived revisions can only be created by "
                            "reopening an approved revision."
                        )
                    )
        if not archive_ok and not self.env.context.get("qc_skip_rev_log"):
            for vals in vals_list:
                if vals.get("active", True):
                    blocker = self._pair_blocker(
                        vals.get("plan_type", "incoming"),
                        vals.get("product_tmpl_id"),
                    )
                    if blocker:
                        raise UserError(
                            self.env._(
                                "An active control plan already exists "
                                "for this product (%(plan)s). One control "
                                "plan serves both incoming control and "
                                "production control; use the existing plan.",
                                plan=blocker.display_name,
                            )
                        )
        if not archive_ok:
            today = fields.Date.context_today(self)
            for vals in vals_list:
                if vals.get("reviewed_by") or vals.get("review_date"):
                    raise UserError(
                        self.env._(
                            "A new revision cannot start approved."
                        )
                    )
                if (vals.get("prepared_by") or False) not in (
                    False,
                    self.env.user.id,
                ) or str(vals.get("prepare_date") or "") not in (
                    "",
                    str(today),
                ):
                    raise UserError(
                        self.env._(
                            "Preparation stamps are set automatically."
                        )
                    )
        records = super().create(vals_list)
        if self.env.context.get("qc_skip_rev_log"):
            # Imported/copied silently: stay disarmed until the
            # copy flow or an approval arms the revision.
            records.write({"rev_log_armed": False})
        records._seed_main_image_from_template()
        records._sync_bom_fingerprint()
        return records

    def write(self, vals):
        """Lock approved revisions and freeze inactive ones.

        Content (instruction, criteria, product template) of an approved
        revision cannot change; quality managers reopen it through
        :meth:`action_edit_revision`, which archives the approved state
        and starts the next revision. Inactive revisions are frozen:
        only (de)activation itself may touch them, never content.

        :param vals: values to write.
        :return: True.
        :raises UserError: on content changes to approved/inactive plans.
        """
        stamp_fields = {
            "prepared_by",
            "prepare_date",
            "reviewed_by",
            "review_date",
        }
        if (set(vals) & stamp_fields) or "version" in vals:
            # Approval stamps are set only by approve/edit-revision,
            # and only in their exact shapes (actor + today +
            # preparer/reviewer separation re-verified here, not
            # trusted from the context alone).
            today = fields.Date.context_today(self)
            approve_shape = (
                set(vals) == {"reviewed_by", "review_date"}
                and vals.get("reviewed_by") == self.env.user.id
                and str(vals.get("review_date") or "") == str(today)
                and all(
                    rec.prepared_by != self.env.user for rec in self
                )
            )
            bump_shape = (
                set(vals)
                == {
                    "version",
                    "reviewed_by",
                    "review_date",
                    "prepared_by",
                    "prepare_date",
                }
                and not vals.get("reviewed_by")
                and not vals.get("review_date")
                and vals.get("prepared_by") == self.env.user.id
                and str(vals.get("prepare_date") or "") == str(today)
                and all(rec.reviewed_by for rec in self)
            )
            # Draft bump (action_bump_revision): same stamp shape but
            # the record was unapproved and only moves one version up.
            draft_bump_shape = (
                set(vals)
                == {
                    "version",
                    "reviewed_by",
                    "review_date",
                    "prepared_by",
                    "prepare_date",
                }
                and not vals.get("reviewed_by")
                and not vals.get("review_date")
                and vals.get("prepared_by") == self.env.user.id
                and str(vals.get("prepare_date") or "") == str(today)
                and all(
                    not rec.reviewed_by
                    and vals["version"] == (rec.version or 0) + 1
                    for rec in self
                )
            )
            if not (
                self.env.context.get("qc_plan_stamp")
                and (approve_shape or bump_shape or draft_bump_shape)
            ):
                raise UserError(
                    self.env._(
                        "Preparation and review stamps are set "
                        "automatically and cannot be changed by hand."
                    )
                )
        if set(vals) & {
            "html_instruction",
            "line_ids",
            "product_tmpl_id",
            "name",
            "source_ref",
        } and not (
            self.env.context.get("qc_allow_frozen_lines")
            and self.env.user._is_ncr_manager_or_admin()
        ):
            if self.filtered("is_superseded_approved"):
                raise UserError(
                    self.env._(
                        "This revision was superseded by a newer approved "
                        "revision; open that revision to make changes."
                    )
                )
            if self.filtered(
                lambda plan: plan.reviewed_by and not plan.inplace_edit
            ):
                raise UserError(
                    self.env._(
                        "This revision is approved and locked. A quality "
                        "manager can reopen it with the Edit button, which "
                        "archives this revision and starts the next one."
                    )
                )
            if self.filtered(
                lambda plan: not plan.active and not plan.inplace_edit
            ):
                raise UserError(
                    self.env._(
                        "Inactive plan revisions are frozen; open a new "
                        "revision to change the inspection."
                    )
                )
        tracked = {
            "name",
            "source_ref",
            "product_tmpl_id",
            "html_instruction",
            "plan_type",
        }
        changed_tracked = set(vals) & tracked
        old_vals = {}
        if changed_tracked:
            for plan in self:
                old_vals[plan.id] = {
                    fname: plan[fname] for fname in changed_tracked
                }
        if vals.get("active") or vals.get("plan_type"):
            pair = ("incoming", "production_control")
            for plan in self.filtered("reviewed_by"):
                effective_type = vals.get("plan_type") or plan.plan_type
                if effective_type not in pair:
                    continue
                blocker = self._pair_blocker(
                    effective_type,
                    (vals.get("product_tmpl_id") or plan.product_tmpl_id.id),
                    exclude_id=plan.id,
                ).filtered("reviewed_by")
                if blocker:
                    raise UserError(
                        self.env._(
                            "Another control plan (%(plan)s) is already "
                            "approved and active for this product; "
                            "deactivate it before reactivating this one.",
                            plan=blocker.display_name,
                        )
                    )
        result = super().write(vals)
        # Keep the automatic label in sync when identity fields move
        # (revision bump, template change); an explicitly written name
        # (imports/scripts) is respected. Bypass via super() so the
        # frozen-revision guard does not block label maintenance.
        if (
            set(vals) & {"version", "product_tmpl_id", "plan_type"}
            and "name" not in vals
        ):
            for plan in self:
                expected = self._auto_plan_name(
                    plan.product_tmpl_id.id, plan.version
                )
                if expected and plan.name != expected:
                    super(QcPlan, plan).write({"name": expected})
        # Line/photo changes log themselves with their own detail;
        # here only the plan's own fields are noted, with old/new diff.
        if (
            changed_tracked
            and "version" not in vals
            and not self.env.context.get("qc_skip_rev_log")
        ):
            labels = {
                "name": self.env._("Plan name"),
                "source_ref": self.env._("Source"),
                "product_tmpl_id": self.env._("Product"),
                "plan_type": self.env._("Plan Type"),
            }
            type_labels = {
                "incoming": self.env._("Incoming Control"),
                "production_tracking": self.env._("Production Tracking"),
                "production_control": self.env._("Production Control"),
                "instruction": self.env._("Production Instruction"),
            }
            for plan in self:
                details = []
                for fname in sorted(changed_tracked):
                    old = old_vals[plan.id][fname]
                    new = plan[fname]
                    if fname == "html_instruction":
                        if old != new:
                            details.append(
                                self.env._("Instruction text changed")
                            )
                    elif fname == "product_tmpl_id":
                        if old != new:
                            details.append(
                                self.env._(
                                    "%(label)s: %(old)s -> %(new)s",
                                    label=labels[fname],
                                    old=old.display_name or "-",
                                    new=new.display_name or "-",
                                )
                            )
                    elif fname == "plan_type":
                        if old != new:
                            details.append(
                                self.env._(
                                    "%(label)s: %(old)s -> %(new)s",
                                    label=labels[fname],
                                    old=type_labels.get(old, old or "-"),
                                    new=type_labels.get(new, new or "-"),
                                )
                            )
                    elif old != new:
                        details.append(
                            self.env._(
                                "%(label)s: %(old)s -> %(new)s",
                                label=labels[fname],
                                old=old or "-",
                                new=new or "-",
                            )
                        )
                if details:
                    if plan.reviewed_by and not plan.inplace_edit:
                        # Approved revisions are skipped by
                        # _note_content_change; a type change (the
                        # usual reason to land here) must still leave
                        # an audit note in the chatter.
                        plan.message_post(
                            body=self.env._(
                                "Plan fields changed by %(user)s: "
                                "%(details)s",
                                user=self.env.user.display_name,
                                details="; ".join(details),
                            ),
                            subtype_xmlid="mail.mt_note",
                        )
                    else:
                        plan._note_content_change(
                            self.env._("Plan fields"), "\n".join(details)
                        )
        return result

    def _note_content_change(self, what, detail=""):
        """Flag a draft content change and log it in the chatter.

        Approved or inactive revisions never reach here (their
        content is locked/frozen upstream); disarmed revisions
        (initial import under the skip context) are skipped so the
        import does not raise decision banners.

        :param what: translated label of the changed content kind.
        :param detail: optional plain-text old/new diff lines; each
            line is escaped and rendered on its own line.
        :return: None.
        """
        if self.env.context.get("qc_skip_rev_log"):
            return
        for plan in self:
            if plan.reviewed_by and not plan.inplace_edit:
                continue
            if not plan.active:
                continue
            if not plan.rev_log_armed:
                continue
            if not plan.rev_change_pending and not plan.reviewed_by:
                plan.write({"rev_change_pending": True})
            if plan.inplace_edit:
                body = self.env._(
                    "In-place correction by %(user)s on Rev %(rev)d: "
                    "%(what)s changed.",
                    user=self.env.user.display_name,
                    rev=plan.version,
                    what=what,
                )
            else:
                body = self.env._(
                    "%(what)s changed by %(user)s on Rev %(rev)d. "
                    "Decide whether to increase the revision or keep it.",
                    what=what,
                    user=self.env.user.display_name,
                    rev=plan.version,
                )
            if detail:
                # message_post escapes HTML into a single paragraph,
                # so detailed notes are written as mail.message
                # records directly (internal note subtype).
                detail_html = "<br/>".join(
                    escape(part) for part in detail.split("\n") if part
                )
                html_body = f"<p>{escape(body)}</p><p>{detail_html}</p>"
                note = self.env.ref("mail.mt_note", raise_if_not_found=False)
                vals = {
                    "model": "matiamobility.qc.plan",
                    "res_id": plan.id,
                    "body": html_body,
                    "message_type": "comment",
                    "author_id": self.env.user.partner_id.id,
                }
                if note:
                    vals["subtype_id"] = note.id
                self.env["mail.message"].create(vals)
            else:
                plan.message_post(body=body, subtype_xmlid="mail.mt_note")

    def action_bump_revision(self):
        """Increase the revision number after a content change.

        Manager decision counterpart of the pending banner: the
        change stays, the revision number moves up, and the decision
        is logged in the chatter.

        :return: True.
        :raises UserError: on approved (locked) revisions.
        """
        self.ensure_one()
        if self.reviewed_by:
            raise UserError(
                self.env._(
                    "This revision is approved and locked; use Edit "
                    "to start the next revision instead."
                )
            )
        new_version = (self.version or 0) + 1
        today = fields.Date.context_today(self)
        self.with_context(qc_plan_stamp=True).write(
            {
                "version": new_version,
                "reviewed_by": False,
                "review_date": False,
                "prepared_by": self.env.user.id,
                "prepare_date": today,
            }
        )
        self.write({"rev_change_pending": False})
        self._sync_bom_fingerprint()
        self.message_post(
            body=self.env._(
                "Revision increased to %(rev)d after content change "
                "by %(user)s.",
                rev=new_version,
                user=self.env.user.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def action_keep_revision(self):
        """Keep the current revision number after a content change.

        The change stays on this revision; the decision is logged
        in the chatter.

        :return: True.
        """
        self.ensure_one()
        self.write({"rev_change_pending": False})
        self.message_post(
            body=self.env._(
                "Content change kept on Rev %(rev)d (no revision "
                "increase) by %(user)s.",
                rev=self.version,
                user=self.env.user.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def action_convert_to_production_control(self):
        """Move selected incoming plans to the production control type.

        Listing follows the plan type, so active incoming plans can be
        reclassified in bulk from the list action menu. Inactive
        revisions move too; non-incoming records and plans rejected
        by the pair blocker are skipped and reported; every moved
        plan keeps its revision and the type change is logged in its
        chatter (see write()).

        :return: notification dict with moved/skipped counts.
        """
        moved = 0
        skipped = []
        for plan in self:
            if plan.plan_type != "incoming":
                skipped.append(plan.display_name)
                continue
            try:
                plan.write({"plan_type": "production_control"})
                moved += 1
            except (UserError, ValidationError) as exc:
                skipped.append(f"{plan.display_name}: {exc}")
        message = self.env._(
            "%(moved)d plan(s) moved to Production Control.",
            moved=moved,
        )
        if skipped:
            message += " " + self.env._(
                "%(skipped)d skipped: %(details)s",
                skipped=len(skipped),
                details="; ".join(skipped),
            )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Move to Production Control"),
                "message": message,
                "type": "success" if moved else "warning",
                "sticky": True,
                # Reload the current list so moved plans disappear
                # from the incoming listing right away (core client
                # action chaining via params.next).
                "next": {
                    "type": "ir.actions.client",
                    "tag": "reload",
                    "params": {},
                },
            },
        }

    def action_approve(self):
        """Approve this revision (reviewer must differ from the preparer).

        :return: True.
        :raises UserError: when already approved or reviewer is the preparer.
        """
        self.ensure_one()
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only quality managers can approve a revision."
                )
            )
        if self.reviewed_by:
            raise UserError(self.env._("This revision is already approved."))
        if self.prepared_by == self.env.user:
            raise UserError(
                self.env._("The reviewer must differ from the preparer.")
            )
        pair_blocker = self._pair_blocker(
            self.plan_type, self.product_tmpl_id.id, exclude_id=self.id
        ).filtered("reviewed_by")
        if pair_blocker:
            raise UserError(
                self.env._(
                    "The other control plan for this product is "
                    "already approved and active (%(plan)s). Deactivate "
                    "it first, or approve that plan instead.",
                    plan=pair_blocker.display_name,
                )
            )
        # Supersede first: the single-approved constraint must hold
        # at every write, so the previous operative revision is
        # deactivated before this one receives its stamp.
        others = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "=", self.product_tmpl_id.id),
                ("plan_type", "=", self.plan_type),
                ("active", "=", True),
                ("id", "!=", self.id),
            ]
        )
        if others:
            others.with_context(qc_skip_rev_log=True).write({"active": False})
            self.message_post(
                body=self.env._(
                    "Superseded revisions deactivated: %(revs)s.",
                    revs=", ".join(f"Rev {plan.version}" for plan in others),
                ),
                subtype_xmlid="mail.mt_note",
            )
        self.with_context(qc_plan_stamp=True).write(
            {
                "reviewed_by": self.env.user.id,
                "review_date": fields.Date.context_today(self),
            }
        )
        self.write({"rev_log_armed": True})
        if self.rev_change_pending:
            self.write({"rev_change_pending": False})
        self._sync_bom_fingerprint()
        return True

    def _check_inplace_manager(self):
        """Guard in-place corrections to quality managers.

        :raises UserError: when the caller is not a QC manager/admin.
        """
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only quality managers can correct an approved "
                    "revision in place."
                )
            )

    def action_inplace_edit_start(self):
        """Unlock minor fixes on this approved revision (no new revision).

        Every change made while unlocked is logged in the chatter
        with old/new values, exactly like draft edits.

        :return: True.
        :raises UserError: when not approved or not a quality manager.
        """
        self.ensure_one()
        self._check_inplace_manager()
        if not self.reviewed_by:
            raise UserError(
                self.env._(
                    "Only approved revisions can be corrected in place."
                )
            )
        if self.is_superseded_approved:
            raise UserError(
                self.env._(
                    "This revision was superseded by a newer approved "
                    "revision; open that revision to make changes."
                )
            )
        if not self.inplace_edit:
            self.write({"inplace_edit": True})
            self.message_post(
                body=self.env._(
                    "In-place correction started by %(user)s on "
                    "Rev %(rev)d (no revision increase).",
                    user=self.env.user.display_name,
                    rev=self.version,
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_inplace_edit_finish(self):
        """Relock this revision after in-place corrections.

        :return: True.
        :raises UserError: when not a quality manager.
        """
        self.ensure_one()
        self._check_inplace_manager()
        if self.inplace_edit:
            self.write({"inplace_edit": False})
            self.message_post(
                body=self.env._(
                    "In-place correction finished by %(user)s on "
                    "Rev %(rev)d.",
                    user=self.env.user.display_name,
                    rev=self.version,
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    def action_edit_revision(self):
        """Start the next draft revision as a copy (managers only).

        This approved revision stays approved and active (it remains
        the operative one, e.g. on the operator page) until the new
        draft is approved; approving the draft deactivates every
        other revision of the same product and type. The editor is
        redirected straight to the new draft form.

        :return: ``ir.actions.act_window`` dict for the new draft.
        :raises UserError: when not approved or not a quality manager.
        """
        self.ensure_one()
        if not self.reviewed_by:
            raise UserError(
                self.env._("Only an approved revision can be reopened for editing.")
            )
        if not (
            self.env.user.has_group("matiamobility_qc.group_ncr_manager")
            or self.env.user.has_group("base.group_system")
        ):
            raise UserError(
                self.env._(
                    "Only quality managers can reopen an approved revision."
                )
            )
        open_draft = self.env["matiamobility.qc.plan"].search(
            [
                ("product_tmpl_id", "=", self.product_tmpl_id.id),
                ("plan_type", "=", self.plan_type),
                ("active", "=", True),
                ("reviewed_by", "=", False),
                ("version", ">", self.version),
            ],
            order="version desc",
            limit=1,
        )
        if open_draft:
            raise UserError(
                self.env._(
                    "Rev %(draft)d draft already exists for this "
                    "product; approve it (or deactivate and delete "
                    "it) before starting another revision.",
                    draft=open_draft.version,
                )
            )
        if self.is_superseded_approved:
            raise UserError(
                self.env._(
                    "This revision was superseded by a newer approved "
                    "revision; open that revision to make changes."
                )
            )
        latest = self.env["matiamobility.qc.plan"].with_context(
            active_test=False
        ).search(
            [
                ("product_tmpl_id", "=", self.product_tmpl_id.id),
                ("plan_type", "=", self.plan_type),
            ],
            order="version desc",
            limit=1,
        )
        new_version = (latest.version if latest else self.version or 0) + 1
        skip = {"qc_skip_rev_log": True}
        new_plan = self.env["matiamobility.qc.plan"].with_context(**skip).create(
            {
                "product_tmpl_id": self.product_tmpl_id.id,
                "plan_type": self.plan_type,
                "version": new_version,
                "html_instruction": self.html_instruction,
                "source_ref": self.source_ref,
            }
        )
        line_model = self.env["matiamobility.qc.plan.line"]
        image_model = self.env["matiamobility.qc.plan.line.image"]
        for line in self.line_ids.sorted("sequence"):
            new_line = line_model.with_context(**skip).create(
                {
                    "plan_id": new_plan.id,
                    "sequence": line.sequence,
                    "criterion_id": line.criterion_id.id or False,
                    "name": line.name,
                    "target_value": line.target_value,
                }
            )
            photos = line.step_photo_ids
            if photos:
                for photo in photos:
                    image_model.with_context(**skip).create(
                        {
                            "line_id": new_line.id,
                            "sequence": photo.sequence,
                            "image": photo.image,
                        }
                    )
            elif line.step_image:
                image_model.with_context(**skip).create(
                    {
                        "line_id": new_line.id,
                        "sequence": 10,
                        "image": line.step_image,
                    }
                )
        for photo in self.plan_image_ids:
            self.env["matiamobility.qc.plan.image"].with_context(**skip).create(
                {
                    "plan_id": new_plan.id,
                    "sequence": photo.sequence,
                    "image": photo.image,
                }
            )
        new_plan.write({"rev_log_armed": True})
        new_plan._sync_bom_fingerprint()
        self.message_post(
            body=self.env._(
                "Rev %(new)d draft created by %(user)s for editing; "
                "this Rev %(old)d stays approved and active.",
                new=new_version,
                user=self.env.user.display_name,
                old=self.version,
            ),
            subtype_xmlid="mail.mt_note",
        )
        new_plan.message_post(
            body=self.env._(
                "Draft copy of Rev %(old)d created by %(user)s.",
                old=self.version,
                user=self.env.user.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        views = [[False, "form"]]
        if self.plan_type == "instruction":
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
        elif self.plan_type in ("incoming", "production_control"):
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
            "name": new_plan.display_name,
            "res_model": "matiamobility.qc.plan",
            "res_id": new_plan.id,
            "view_mode": "form",
            "views": views,
        }

    def action_open_plan_images_editor(self):
        """Open the main-photos editor popup for this plan.

        :return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Main Images"),
            "res_model": "matiamobility.qc.plan",
            "res_id": self.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_qc.view_qc_plan_main_images_editor"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }

    def action_open_product_pdf(self):
        """Open the template's technical drawing PDF in a large popup.

        Same convention and popup as the NCR/product buttons: the
        ``<Internal Reference>.pdf`` document rendered inline. The
        button is visible only when such a PDF exists; the error below
        serves direct RPC callers.

        :return: ``ir.actions.act_window`` dict.
        """
        self.ensure_one()
        return pdf_helper.open_product_pdf_action(
            self.env,
            self.product_tmpl_id,
            self.product_tmpl_id.display_name,
        )


class QcPlanLine(models.Model):
    """One free-text inspection criterion of a plan."""

    _name = "matiamobility.qc.plan.line"
    _description = "QC Plan Criterion"
    _order = "sequence, id"

    plan_id = fields.Many2one(
        string="Plan",
        comodel_name="matiamobility.qc.plan",
        required=True,
        ondelete="cascade",
        help="Parent inspection plan.",
    )
    sequence = fields.Integer(
        string="Sequence",
        default=10,
        help="Line order in the plan.",
    )
    criterion_id = fields.Many2one(
        string="Criterion",
        comodel_name="matiamobility.qc.criterion",
        ondelete="set null",
        help="Pick a standard criterion; its name and default target are "
        "copied into this line and stay editable. A criterion used by "
        "plan lines cannot be deleted until its lines are transferred "
        "to another criterion.",
    )
    name = fields.Char(
        string="Criterion",
        required=True,
        help="E.g. burr check, label content, drawing dimension.",
    )
    target_value = fields.Char(
        string="Target Value",
        help="Nominal value for numeric criteria "
        "(e.g. 42.0 mm). Leave empty for attribute checks.",
    )
    step_image = fields.Image(
        string="Step Image",
        help="First step photo for instruction plans (shown to the "
        "operator alongside the step text).",
    )
    step_photo_ids = fields.One2many(
        string="Step Photos",
        comodel_name="matiamobility.qc.plan.line.image",
        inverse_name="line_id",
        help="Photos of this instruction step, ordered by their "
        "sequence number. The first one is mirrored into Step Image.",
    )
    step_label = fields.Integer(
        string="No.",
        compute="_compute_step_label",
        help="1-based position of this line within its plan.",
    )

    @api.depends("plan_id.line_ids.sequence", "sequence")
    def _compute_step_label(self):
        """Label the line by its 1-based position in the plan.

        :return: None (writes computed field).
        """
        for line in self:
            line_ids = line.plan_id.line_ids.ids if line.plan_id else []
            try:
                position = line_ids.index(line.id) + 1
            except ValueError:
                position = 0
            line.step_label = position

    def action_open_step_image(self):
        """Open this step's photo in a large popup.

        :return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Step Image"),
            "res_model": "matiamobility.qc.plan.line",
            "res_id": self.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_qc.view_qc_plan_line_image_popup"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }

    def action_open_step_editor(self):
        """Open this step's editor popup (text + all its photos).

        :return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.step_label or self.env._("Edit Step"),
            "res_model": "matiamobility.qc.plan.line",
            "res_id": self.id,
            "view_mode": "form",
            "views": [
                (
                    self.env.ref(
                        "matiamobility_qc.view_qc_plan_line_step_editor"
                    ).id,
                    "form",
                )
            ],
            "target": "new",
        }

    @api.onchange("criterion_id")
    def _onchange_criterion_id(self):
        """Copy the picked library entry's defaults into this line.

        :return: None. Values stay editable afterwards; later library
            edits do not propagate into existing plan lines.
        """
        if self.criterion_id:
            self.name = self.criterion_id.name
            self.target_value = self.criterion_id.target_value

    def _check_plan_editable(self, plans):
        """Raise when any given parent plan is locked or frozen.

        Approved revisions are locked (managers reopen them through the
        plan's Edit button); inactive revisions are frozen. The internal
        ``qc_allow_frozen_lines`` context, used only by the Edit action
        while archiving the approved copy, bypasses both guards.

        :param plans: parent plan recordset to check.
        :raises UserError: on the first locked/frozen plan found.
        """
        if self.env.context.get(
            "qc_allow_frozen_lines"
        ) and self.env.user._is_ncr_manager_or_admin():
            # The context is forgeable over RPC; only the manager-driven
            # archive flow (action_edit_revision) may unlock frozen lines.
            return
        if plans.filtered("is_superseded_approved"):
            raise UserError(
                self.env._(
                    "This revision was superseded by a newer approved "
                    "revision; open that revision to make changes."
                )
            )
        if plans.filtered(
            lambda plan: plan.reviewed_by and not plan.inplace_edit
        ):
            raise UserError(
                self.env._(
                    "This revision is approved and locked. A quality "
                    "manager can reopen it with the Edit button, which "
                    "archives this revision and starts the next one."
                )
            )
        if plans.filtered(lambda plan: not plan.active and not plan.inplace_edit):
            raise UserError(
                self.env._("Criteria of an inactive plan cannot change.")
            )

    @api.model_create_multi
    def create(self, vals_list):
        """Block criteria changes on locked or inactive plans.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent plan is approved or inactive.
        :return: created recordset.
        """
        plans = self.env["matiamobility.qc.plan"]
        for vals in vals_list:
            if vals.get("plan_id"):
                plans |= self.env["matiamobility.qc.plan"].browse(vals["plan_id"])
        self._check_plan_editable(plans.exists())
        records = super().create(vals_list)
        for plan in records.mapped("plan_id"):
            if plan.create_date and plan.create_date == plan.write_date:
                # Initial creation cascade (inline form save or an
                # import creating lines right after the plan).
                continue
            details = [
                self.env._(
                    "Step %(no)s added: %(text)s",
                    no=line.step_label,
                    text=self._excerpt(line.name),
                )
                for line in records.filtered(lambda l: l.plan_id == plan)
            ]
            if details:
                plan._note_content_change(
                    self.env._("Steps"), "\n".join(details)
                )
        return records

    def write(self, vals):
        """Block criteria changes on locked or inactive plans.

        :param vals: values to write.
        :raises UserError: when the parent plan is approved or inactive.
        :return: True.
        """
        self._check_plan_editable(self.mapped("plan_id"))
        watched = {"name", "sequence", "target_value", "criterion_id"}
        old_vals = {}
        if set(vals) & watched and set(vals) != {"step_image"}:
            for line in self:
                old_vals[line.id] = {
                    fname: line[fname] for fname in set(vals) & watched
                }
        result = super().write(vals)
        if old_vals:
            for plan in self.mapped("plan_id"):
                details = []
                for line in self.filtered(lambda l: l.plan_id == plan):
                    old = old_vals[line.id]
                    if "name" in old and old["name"] != line.name:
                        details.append(
                            self.env._(
                                "Step %(no)s text: %(old)s -> %(new)s",
                                no=line.step_label,
                                old=self._excerpt(old["name"]),
                                new=self._excerpt(line.name),
                            )
                        )
                    if "sequence" in old and old["sequence"] != line.sequence:
                        details.append(
                            self.env._(
                                "Step %(no)s moved: order %(old)d -> %(new)d",
                                no=line.step_label,
                                old=old["sequence"],
                                new=line.sequence,
                            )
                        )
                    if "target_value" in old and old["target_value"] != (
                        line.target_value
                    ):
                        details.append(
                            self.env._(
                                "Step %(no)s target: %(old)s -> %(new)s",
                                no=line.step_label,
                                old=old["target_value"] or "-",
                                new=line.target_value or "-",
                            )
                        )
                    if "criterion_id" in old and old["criterion_id"] != (
                        line.criterion_id
                    ):
                        details.append(
                            self.env._(
                                "Step %(no)s criterion: %(old)s -> %(new)s",
                                no=line.step_label,
                                old=old["criterion_id"].display_name or "-",
                                new=line.criterion_id.display_name or "-",
                            )
                        )
                if details:
                    plan._note_content_change(
                        self.env._("Steps"), "\n".join(details)
                    )
        return result

    def unlink(self):
        """Delete lines, then log the content change on the plan.

        :raises UserError: when the parent plan is approved or inactive.
        :return: True.
        """
        details_by_plan = {}
        for line in self:
            details_by_plan.setdefault(line.plan_id, []).append(
                self.env._(
                    "Step %(no)s removed: %(text)s",
                    no=line.step_label,
                    text=self._excerpt(line.name),
                )
            )
        plans = self.mapped("plan_id")
        result = super().unlink()
        for plan, details in details_by_plan.items():
            plan._note_content_change(
                self.env._("Steps"), "\n".join(details)
            )
        return result

    @staticmethod
    def _excerpt(text, limit=80):
        """One-line excerpt of a step text for chatter diff notes.

        :param text: raw step text.
        :param limit: max characters kept.
        :return: collapsed single-line excerpt.
        """
        collapsed = " ".join((text or "").split())
        if len(collapsed) > limit:
            return collapsed[:limit] + "..."
        return collapsed

    @api.ondelete(at_uninstall=False)
    def _unlink_if_plan_inactive(self):
        """Block deletion from locked or inactive plans.

        :raises UserError: when the parent plan is approved or inactive.
        """
        self._check_plan_editable(self.mapped("plan_id"))

    def _sync_step_image(self):
        """Mirror the first photo (by sequence) into Step Image.

        :return: None.
        """
        for line in self:
            first = line.step_photo_ids[:1]
            line.write({"step_image": first.image if first else False})


class QcPlanLineImage(models.Model):
    """One photo of an instruction step, ordered by sequence number."""

    _name = "matiamobility.qc.plan.line.image"
    _description = "QC Plan Line Image"
    _order = "sequence, id"

    line_id = fields.Many2one(
        string="Step",
        comodel_name="matiamobility.qc.plan.line",
        required=True,
        ondelete="cascade",
        help="Parent instruction step.",
    )
    sequence = fields.Integer(
        string="Seq",
        default=10,
        help="Display order within the step (left to right).",
    )
    image = fields.Binary(
        string="Image",
        attachment=True,
        help="Step photo.",
    )

    def _check_lines_editable(self, lines):
        """Reuse the parent line's locked/frozen plan guard.

        :param lines: plan line recordset of the parents.
        :raises UserError: when a parent plan is locked or inactive.
        """
        if lines:
            lines._check_plan_editable(lines.mapped("plan_id"))

    @api.model_create_multi
    def create(self, vals_list):
        """Guard creates with the parent plan's editability.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent plan is locked or inactive.
        :return: created recordset.
        """
        lines = self.env["matiamobility.qc.plan.line"]
        for vals in vals_list:
            if vals.get("line_id"):
                lines |= self.env["matiamobility.qc.plan.line"].browse(
                    vals["line_id"]
                )
        self._check_lines_editable(lines.exists())
        records = super().create(vals_list)
        records.mapped("line_id")._sync_step_image()
        for plan in records.mapped("line_id").mapped("plan_id"):
            details = [
                self.env._(
                    "Step %(no)s photo added (seq %(seq)d)",
                    no=photo.line_id.step_label,
                    seq=photo.sequence,
                )
                for photo in records
                if photo.line_id.plan_id == plan
            ]
            if details:
                plan._note_content_change(
                    self.env._("Step photos"), "\n".join(details)
                )
        return records

    def write(self, vals):
        """Guard writes with the parent plan's editability.

        :param vals: values to write.
        :raises UserError: when the parent plan is locked or inactive.
        :return: True.
        """
        self._check_lines_editable(self.mapped("line_id"))
        old_vals = {
            photo.id: (photo.sequence, bool(photo.image)) for photo in self
        }
        result = super().write(vals)
        self.mapped("line_id")._sync_step_image()
        for plan in self.mapped("line_id").mapped("plan_id"):
            details = []
            for photo in self.filtered(
                lambda p: p.line_id.plan_id == plan
            ):
                old_seq, old_has_image = old_vals[photo.id]
                if photo.sequence != old_seq:
                    details.append(
                        self.env._(
                            "Step %(no)s photo order: %(old)d -> %(new)d",
                            no=photo.line_id.step_label,
                            old=old_seq,
                            new=photo.sequence,
                        )
                    )
                if photo.image and not old_has_image:
                    details.append(
                        self.env._(
                            "Step %(no)s photo set (seq %(seq)d)",
                            no=photo.line_id.step_label,
                            seq=photo.sequence,
                        )
                    )
                elif "image" in vals:
                    details.append(
                        self.env._(
                            "Step %(no)s photo replaced (seq %(seq)d)",
                            no=photo.line_id.step_label,
                            seq=photo.sequence,
                        )
                    )
            if details:
                plan._note_content_change(
                    self.env._("Step photos"), "\n".join(details)
                )
        return result

    def unlink(self):
        """Guard deletes, then re-sync the mirrored first photo.

        :raises UserError: when the parent plan is locked or inactive.
        :return: True.
        """
        self._check_lines_editable(self.mapped("line_id"))
        details_by_plan = {}
        for photo in self:
            details_by_plan.setdefault(photo.line_id.plan_id, []).append(
                self.env._(
                    "Step %(no)s photo removed (seq %(seq)d)",
                    no=photo.line_id.step_label,
                    seq=photo.sequence,
                )
            )
        lines = self.mapped("line_id")
        result = super().unlink()
        lines._sync_step_image()
        for plan, details in details_by_plan.items():
            plan._note_content_change(
                self.env._("Step photos"), "\n".join(details)
            )
        return result


class QcPlanImage(models.Model):
    """One main photo of a plan, ordered by sequence number."""

    _name = "matiamobility.qc.plan.image"
    _description = "QC Plan Main Image"
    _order = "sequence, id"

    plan_id = fields.Many2one(
        string="Plan",
        comodel_name="matiamobility.qc.plan",
        required=True,
        ondelete="cascade",
        help="Parent plan.",
    )
    sequence = fields.Integer(
        string="Seq",
        default=10,
        help="Display order (left to right).",
    )
    image = fields.Binary(
        string="Image",
        attachment=True,
        help="Main photo.",
    )

    def _check_plans_editable(self, plans):
        """Reuse the plan-line locked/frozen guard for parent plans.

        :param plans: parent plan recordset.
        :raises UserError: when a parent plan is locked or inactive.
        """
        if plans:
            self.env["matiamobility.qc.plan.line"]._check_plan_editable(plans)

    def _note_photo_changes(self, plans, details_by_plan):
        """Post one detailed chatter note per plan (unless skipped).

        :param plans: plan recordset.
        :param details_by_plan: mapping plan -> detail lines.
        :return: None.
        """
        if self.env.context.get("qc_skip_rev_log") or self.env.context.get(
            "qc_in_plan_write"
        ):
            return
        for plan, details in details_by_plan.items():
            if details:
                plan._note_content_change(
                    self.env._("Plan photos"), "\n".join(details)
                )

    @api.model_create_multi
    def create(self, vals_list):
        """Guard creates with the parent plan's editability.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent plan is locked or inactive.
        :return: created recordset.
        """
        plans = self.env["matiamobility.qc.plan"]
        for vals in vals_list:
            if vals.get("plan_id"):
                plans |= self.env["matiamobility.qc.plan"].browse(vals["plan_id"])
        self._check_plans_editable(plans.exists())
        records = super().create(vals_list)
        details_by_plan = {}
        for photo in records:
            details_by_plan.setdefault(photo.plan_id, []).append(
                self.env._(
                    "Main photo added (seq %(seq)d)", seq=photo.sequence
                )
            )
        self._note_photo_changes(records.mapped("plan_id"), details_by_plan)
        return records

    def write(self, vals):
        """Guard writes with the parent plan's editability.

        :param vals: values to write.
        :raises UserError: when the parent plan is locked or inactive.
        :return: True.
        """
        self._check_plans_editable(self.mapped("plan_id"))
        old_vals = {photo.id: photo.sequence for photo in self}
        result = super().write(vals)
        details_by_plan = {}
        for photo in self:
            if "sequence" in vals and photo.sequence != old_vals[photo.id]:
                details_by_plan.setdefault(photo.plan_id, []).append(
                    self.env._(
                        "Main photo order: %(old)d -> %(new)d",
                        old=old_vals[photo.id],
                        new=photo.sequence,
                    )
                )
            elif "image" in vals:
                details_by_plan.setdefault(photo.plan_id, []).append(
                    self.env._(
                        "Main photo replaced (seq %(seq)d)",
                        seq=photo.sequence,
                    )
                )
        self._note_photo_changes(self.mapped("plan_id"), details_by_plan)
        return result

    def unlink(self):
        """Guard deletes, then log the removal on the parent plan.

        :raises UserError: when the parent plan is locked or inactive.
        :return: True.
        """
        self._check_plans_editable(self.mapped("plan_id"))
        details_by_plan = {}
        for photo in self:
            details_by_plan.setdefault(photo.plan_id, []).append(
                self.env._(
                    "Main photo removed (seq %(seq)d)", seq=photo.sequence
                )
            )
        result = super().unlink()
        self._note_photo_changes(
            self.env["matiamobility.qc.plan"].browse(details_by_plan.keys()),
            details_by_plan,
        )
        return result
