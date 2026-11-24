# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Rework jobs: the work record of a rework decision (ISO 13485 §8.3.4).

One job per reworked batch (and per round). The job type is derived
from the consumed parts (material when parts are consumed, otherwise
without material). Consumed parts execute at job finish (stock to
production); removed defective parts are recorded per consumption
line — scrapped (documentary) or followed up with a stock-free child
NCR. The Quality Rework list shows every job; the NCR closes only
after its current-round jobs are done and the re-verification passes.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import product_pdf as pdf_helper
from ..ncr_stock import (
    available_qty_at,
    is_trusted_migration,
    stock_spare_location_ids,
    stocked_location_ids,
    stocked_lot_ids,
    user_visible_lot_ids,
)


def round_suffix(round_no):
    """Return the round letter suffix for a repair round (pure).

    Round 1 takes ``A``, 2 takes ``B``, ..., 26 takes ``Z``, 27 takes
    ``AA`` and so on (bijective base-26), so ``251200`` becomes
    ``251200A`` on the first repair.

    :param round_no: repair round number (1-based).
    :return: letter suffix string.
    :raises ValueError: when the round number is below 1.
    """
    if round_no < 1:
        raise ValueError("Repair round must be 1 or higher.")
    letters = ""
    rest = round_no
    while rest > 0:
        rest, rem = divmod(rest - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def resolve_job_bom(env, product, company):
    """Return the active manufacturing BOM for a repair job (read-only).

    The job company's own BOM wins; when it has none, the first active
    BOM of another company is used instead (TR<->US share structures).
    Only the first level is ever read — no multi-level explosion. Reads
    run sudoed (structure metadata, never a write).

    :param env: Odoo environment.
    :param product: ``product.product`` being repaired (may be empty).
    :param company: ``res.company`` of the job (may be empty).
    :return: ``mrp.bom`` record (possibly empty).
    """
    Bom = env["mrp.bom"].sudo()
    if not product or not product.exists():
        return Bom.browse()
    own_id = company.id if company and company.exists() else False
    if own_id:
        found = Bom._bom_find(product, company_id=own_id)[product]
        if found:
            return found
        others = (
            env["res.company"]
            .sudo()
            .search([("id", "!=", own_id)], order="id")
        )
        for other in others:
            found = Bom._bom_find(product, company_id=other.id)[product]
            if found:
                return found
        return Bom.browse()
    return Bom._bom_find(product)[product]


def bom_allowed_products(bom):
    """Return products consumable from one BOM (first level only).

    Every BOM line carries its own variant (``product_id`` is required
    in Odoo 19), so the line products are the consumable set. The BOM
    itself is sudoed (cross-company structure metadata), so the lines
    are read sudoed to survive the global multi-company rule on
    ``mrp.bom.line`` (TR BOM read from a US job).

    :param bom: ``mrp.bom`` record (may be empty, expected sudoed).
    :return: ``product.product`` recordset (possibly empty).
    """
    if not bom:
        return bom.product_id.browse()
    return bom.bom_line_ids.sudo().product_id


def _bom_line_for_product(bom, product):
    """Return the first-level BOM line for a component (sudoed read).

    :param bom: ``mrp.bom`` record (may be empty, expected sudoed).
    :param product: ``product.product`` component.
    :return: ``mrp.bom.line`` record (possibly empty, sudoed).
    """
    if not bom or not product or not product.exists():
        return bom.bom_line_ids.sudo().browse()
    return (
        bom.bom_line_ids.sudo()
        .filtered(lambda line: line.product_id.id == product.id)[:1]
    )


def assert_job_bom_product(env, job, product):
    """Raise unless the product is a first-level BOM component of the job.

    :param env: Odoo environment.
    :param job: ``matiamobility.ncr.rework`` record.
    :param product: ``product.product`` to consume (may be empty — then
        only the no-BOM case raises and the required-field check owns
        the rest).
    :raises UserError: when the job product has no BOM at all, or the
        product is not in it.
    """
    bom = resolve_job_bom(env, job.product_id, job.company_id)
    if not bom:
        raise UserError(
            _(
                "Repair job %(job)s has no bill of materials for "
                "%(product)s, so material cannot be consumed (repairs "
                "without a BOM use no material).",
                job=job.name,
                product=job.product_id.display_name,
            )
        )
    if not product or not product.exists():
        return
    if product.id not in bom_allowed_products(bom).ids:
        raise UserError(
            _(
                "Product %(product)s is not in the bill of materials "
                "%(bom)s of repair job %(job)s; only BOM components can "
                "be consumed as material.",
                product=product.display_name,
                bom=bom.display_name,
                job=job.name,
            )
        )


def assert_job_bom_line(env, job, bom_line):
    """Raise unless the BOM line belongs to the job's own BOM.

    The candidate line is read sudoed: the global multi-company rule
    on ``mrp.bom.line`` would otherwise block a US job reading its
    TR-only BOM row. Structure metadata only, never a write.

    :param env: Odoo environment.
    :param job: ``matiamobility.ncr.rework`` record.
    :param bom_line: ``mrp.bom.line`` record (may be empty).
    :raises UserError: when the line is missing or from another BOM.
    """
    bom = resolve_job_bom(env, job.product_id, job.company_id)
    if not bom:
        raise UserError(
            _(
                "Repair job %(job)s has no bill of materials for "
                "%(product)s, so material cannot be consumed (repairs "
                "without a BOM use no material).",
                job=job.name,
                product=job.product_id.display_name,
            )
        )
    sudo_line = (
        bom_line.sudo() if bom_line else env["mrp.bom.line"].sudo().browse()
    )
    if (
        not sudo_line
        or not sudo_line.exists()
        or sudo_line.bom_id.id != bom.id
    ):
        raise UserError(
            _(
                "BOM line %(line)s is not in the bill of materials "
                "%(bom)s of repair job %(job)s; only BOM rows can be "
                "consumed as material.",
                line=sudo_line.display_name if sudo_line else False,
                bom=bom.display_name,
                job=job.name,
            )
        )


def plan_auto_consumption(env, job, line):
    """Split the line quantity across free stock in the Stock/Spare scope.

    Free means on-hand minus reserved, summed across quants of the
    warehouse Stock/Spare scope. When the line carries a lot, only
    that lot counts; otherwise every lot counts. The split is greedy
    and deterministic (location, then lot); quantities stay in the
    line unit, matching a manual consumption move.

    :param env: Odoo environment.
    :param job: ``matiamobility.ncr.rework`` record (single).
    :param line: ``matiamobility.ncr.rework.line`` record (single).
    :return: list of ``(location_id, lot_id-or-False, qty)`` tuples.
    :raises UserError: when the scope holds less than needed.
    """
    scope_ids = stock_spare_location_ids(env, job.ncr_id.warehouse_id)
    Quant = env["stock.quant"].sudo()
    domain = [
        ("product_id", "=", line.product_id.id),
        ("location_id", "child_of", scope_ids),
        ("quantity", ">", 0),
    ]
    if line.lot_id:
        domain.append(("lot_id", "=", line.lot_id.id))
    free_by_key = {}
    for quant in Quant.search(domain):
        key = (quant.location_id.id, quant.lot_id.id or False)
        free_by_key.setdefault(key, 0.0)
        free_by_key[key] += quant.quantity - quant.reserved_quantity
    need = line.product_uom_qty
    plan = []
    for key in sorted(free_by_key):
        if need <= 0:
            break
        avail = line.product_id.uom_id._compute_quantity(
            free_by_key[key], line.uom_id
        )
        if avail <= 0:
            continue
        take = min(avail, need)
        plan.append((key[0], key[1], take))
        need -= take
    if round(need, 6) > 0:
        taken = line.product_uom_qty - need
        raise UserError(
            _(
                "Only %(avail)s available for %(product)s in %(loc)s.",
                avail=taken,
                product=line.product_id.display_name,
                loc=job.ncr_id.warehouse_id.lot_stock_id.display_name,
            )
        )
    return plan


class NcrRework(models.Model):
    """One rework execution for a single batch (and round)."""

    _name = "matiamobility.ncr.rework"
    _description = "NCR Repair Job"
    _order = "id"

    name = fields.Char(
        string="Job Number",
        required=True,
        copy=False,
        readonly=True,
        help="Job number, derived from the NCR (NCR-R1, -R1-2, ...).",
    )
    ncr_id = fields.Many2one(
        string="NCR",
        comodel_name="matiamobility.ncr",
        required=True,
        readonly=True,
        ondelete="restrict",
        help="NCR this job repairs.",
    )
    ncr_line_id = fields.Many2one(
        string="Source NCR Batch",
        comodel_name="matiamobility.ncr.line",
        readonly=True,
        ondelete="restrict",
        help="Repaired batch.",
    )
    round = fields.Integer(
        string="Round",
        default=1,
        readonly=True,
        help="Repair round this job belongs to.",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="ncr_id.company_id",
        store=True,
        readonly=True,
    )
    rework_type = fields.Selection(
        string="Repair Type",
        selection=[
            ("no_material", "Without Material (No Stock Move)"),
            ("material", "With Material (Consumes Stock)"),
        ],
        compute="_compute_rework_type",
        store=True,
        readonly=True,
        help="Derived automatically from the consumed parts below: with "
        "material when at least one line carries a positive quantity, "
        "without material otherwise.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        readonly=True,
        help="Repaired product (or removed part).",
    )
    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this job's product. The drawing icon opens that file.",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        readonly=True,
        digits="Product Unit",
        help="Quantity being repaired.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        readonly=True,
        domain="[('product_id', '=', product_id)]",
        help="Lot or serial being repaired, if tracked.",
    )
    operator_id = fields.Many2one(
        string="Technician",
        comodel_name="res.users",
        help="Technician doing the repair. Defaults to who starts the job.",
    )
    labor_hours = fields.Float(
        string="Labor Duration (min)",
        digits="Product Unit",
        help="Hands-on repair time, in minutes.",
    )
    state = fields.Selection(
        string="Status",
        selection=[
            ("open", "Open"),
            ("in_progress", "In Progress"),
            ("done", "Done"),
            ("cancelled", "Cancelled"),
        ],
        default="open",
        required=True,
    )
    work_note = fields.Text(
        string="Work Performed & Result",
        help="What was done, and the outcome (mandatory when finishing). "
        "Guide: What was done / Result: ... "
        "Fill in the template or delete it.",
    )
    verify_note = fields.Text(
        string="Verification Findings",
        help="Re-examination after repair: acceptance criteria, measured "
        "values, and result (mandatory when finishing). "
        "Guide: Criterion / Measured / Result: ... "
        "Fill in the template or delete it.",
    )
    verify_verdict = fields.Selection(
        string="Verification Verdict",
        selection=[
            ("pass", "Pass"),
            ("fail", "Fail"),
        ],
        help="Outcome of the re-examination: pass and fail both send "
        "the NCR back for a new decision; the verdict is only the "
        "round's note.",
    )
    rework_instructions = fields.Text(
        related="ncr_id.rework_instructions",
        readonly=True,
    )
    consumption_ids = fields.One2many(
        string="Consumed Parts",
        comodel_name="matiamobility.ncr.rework.line",
        inverse_name="job_id",
        help="New components taken from stock (material repair).",
    )
    bom_name = fields.Char(
        string="Manufacturing BOM",
        compute="_compute_rework_bom",
        compute_sudo=True,
        store=False,
        readonly=True,
        help="Bill of materials of the repaired product as plain text "
        "(name and owning company). The BOM is only a structure list; "
        "stock always leaves the job company.",
    )
    bom_product_ids = fields.Many2many(
        string="BOM Products",
        comodel_name="product.product",
        compute="_compute_rework_bom",
        compute_sudo=True,
        store=False,
        help="Products allowed as consumed parts: the first-level "
        "components of the bill of materials above.",
    )
    bom_line_ids = fields.Many2many(
        string="BOM Lines",
        comodel_name="mrp.bom.line",
        compute="_compute_rework_bom",
        compute_sudo=True,
        store=False,
        help="First-level BOM rows of the bill of materials above; "
        "consumption rows are picked from these rows only.",
    )
    repaired_lot_id = fields.Many2one(
        string="Repaired Lot",
        comodel_name="stock.lot",
        readonly=True,
        help="New lot opened for the repaired quantity at finish "
        "(lot-tracked finished products only).",
    )
    lot_move_id = fields.Many2one(
        string="Lot Rotation Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move documenting the old-to-new lot rotation "
        "in the NCR location at finish.",
    )

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        _("Job number must be unique."),
    )

    _LOCKED_AFTER_START = frozenset(
        {
            "product_id",
            "product_uom_qty",
            "uom_id",
            "lot_id",
            "ncr_line_id",
            "round",
        }
    )

    @api.depends("product_id", "company_id")
    def _compute_rework_bom(self):
        """Resolve the repaired product's active manufacturing BOM.

        The job company's own BOM wins; without one, the first active
        BOM of another company is used (shared structures). The BOM is
        sudoed structure metadata, so a US job can consume from its
        TR-only BOM despite the global multi-company rule on
        ``mrp.bom(.line)``. Only plain values reach the view (name
        text); the product set stays a real recordset (``product.product``
        carries no record rule). Consumption rows are prefilled from
        these BOM rows at job creation; later BOM edits do not touch
        existing rows (snapshot).

        :return: None (writes computed fields).
        """
        for job in self:
            bom = resolve_job_bom(self.env, job.product_id, job.company_id)
            job.bom_product_ids = bom_allowed_products(bom)
            job.bom_line_ids = bom.bom_line_ids.sudo() if bom else False
            if not bom:
                job.bom_name = False
                continue
            company = bom.company_id
            job.bom_name = (
                "%s (%s)" % (bom.display_name, company.display_name)
                if company
                else bom.display_name
            )

    @api.depends("consumption_ids.product_uom_qty")
    def _compute_rework_type(self):
        """Derive the type from the consumed parts (no manual selection).

        A job is material rework as soon as at least one consumed part
        carries a positive quantity; zero-quantity prefill rows count
        as without material.

        :return: None (writes computed field).
        """
        for job in self:
            job.rework_type = (
                "material"
                if any(
                    line.product_uom_qty > 0
                    for line in job.consumption_ids
                )
                else "no_material"
            )

    @api.depends("product_id")
    def _compute_has_product_pdf(self):
        """Flag jobs whose product holds the convention-named PDF.

        Shared QC helper (see ``product_pdf``); batched, non-stored.

        :return: None (writes computed fields).
        """
        templates = self.mapped("product_id.product_tmpl_id")
        pdf_map = pdf_helper.compute_pdf_map(self.env, templates)
        for job in self:
            template = job.product_id.product_tmpl_id
            job.has_product_pdf = (
                bool(template) and pdf_map.get(template.id) is not None
            )

    def action_open_product_pdf(self):
        """Open this job's product PDF directly in a popup.

        The popup renders the PDF itself inline (readonly preview),
        not the ``product.document`` edit form.

        @return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return pdf_helper.open_product_pdf_action(
            self.env,
            self.product_id.product_tmpl_id,
            self.product_id.display_name,
        )

    @api.model_create_multi
    def create(self, vals_list):
        """Create jobs only through the rework decision (no manual entry).

        Jobs are born from the decision or the round button, which pass
        the ``ncr_rework_auto`` context; the Rework Jobs list carries
        ``create="0"``. Both the view and this guard close the manual
        path, including RPC and duplicate (``copy()`` funnels through
        :meth:`create` without the flag).

        :param vals_list: list of value dicts.
        :raises UserError: when created outside the decision flow, when
            a non-manager creates a job, or when the parent NCR is not
            a decided rework.
        :return: created recordset.
        """
        if is_trusted_migration(self.env):
            return super().create(vals_list)
        if not self.env.context.get("ncr_rework_auto"):
            raise UserError(
                _(
                    "Repair jobs are created automatically by the repair "
                    "decision; they cannot be created by hand."
                )
            )
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                _(
                    "Only the NCR Manager group can create repair jobs "
                    "(they are created by the decision)."
                )
            )
        for vals in vals_list:
            parent = self.env["matiamobility.ncr"].browse(
                vals.get("ncr_id")
            )
            if (
                not parent.exists()
                or parent.state != "decided"
                or parent.decision != "rework"
            ):
                raise UserError(
                    _(
                        "Repair jobs can only be created for a decided "
                        "repair NCR."
                    )
                )
        return super().create(vals_list)

    def write(self, vals):
        """Enforce job rights, state machine, and start-locks.

        Only the trusted migration token (superuser or system admin
        plus the ``ncr_migration`` flag) skips these guards; a bare
        context flag grants nothing. Every button writes its own
        exact flag (start/finish/cancel), and finishing re-verifies
        manpower, consumption, stock, and follow-ups in :meth:`write`,
        so a forged context cannot finish a half-ready job.

        :param vals: values to write.
        :raises UserError: on illegal transition, locked edit, or
            insufficient rights.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        target = vals.get("state")
        for job in self:
            if job.state in ("done", "cancelled"):
                if set(vals) == {"active"} and manager_or_admin:
                    continue
                raise UserError(
                    _(
                        "Finished %(job)s cannot change.",
                        job=job.name,
                    )
                )
            if not manager_or_admin and job.operator_id != self.env.user:
                raise UserError(
                    _(
                        "Only the technician or a manager can change %(job)s.",
                        job=job.name,
                    )
                )
            if target:
                allowed = {
                    "open": ("in_progress", "cancelled"),
                    "in_progress": ("done", "cancelled"),
                    "done": (),
                    "cancelled": (),
                }.get(job.state, ())
                if target not in allowed:
                    raise UserError(
                        _(
                            "Illegal transition %(src)s → %(dst)s on %(job)s.",
                            src=job.state,
                            dst=target,
                            job=job.name,
                        )
                    )
                expected_button = {
                    "in_progress": "start",
                    "done": "finish",
                    "cancelled": "cancel",
                }.get(target)
                if (
                    self.env.context.get("ncr_job_button")
                    != expected_button
                ):
                    raise UserError(
                        _(
                            "Status of %(job)s can only be set by its button.",
                            job=job.name,
                        )
                    )
                if target == "done":
                    job._check_finish_ready(vals)
            elif job.state != "open" and set(vals) & self._LOCKED_AFTER_START:
                raise UserError(
                    _(
                        "Scope of %(job)s is locked after starting; only "
                        "execution details can change.",
                        job=job.name,
                    )
                )
        return super().write(vals)

    def _check_finish_ready(self, vals):
        """Re-verify finish conditions inside the ``done`` write.

        The finish button checks manpower, verification, consumption,
        stock, and follow-ups before writing ``done``; this gate repeats
        the same checks on the stored record, so a forged ``finish``
        context over RPC cannot close a half-ready job. Execution itself
        stays in :meth:`action_finish` (moves are already done when
        this gate runs).

        :param vals: values being written.
        :raises UserError: on missing data, missing moves, or short stock.
        """
        self.ensure_one()
        operator = vals.get("operator_id", self.operator_id.id or False)
        if not operator:
            raise UserError(
                _("Set the technician of %s first.", self.name)
            )
        labor = vals.get("labor_hours", self.labor_hours or False)
        if not labor:
            raise UserError(
                _("Enter the labor duration (minutes) of %s first.", self.name)
            )
        note = vals.get("work_note", self.work_note or False)
        if not note:
            raise UserError(
                _("Describe the work result of %s first.", self.name)
            )
        verify_note = vals.get("verify_note", self.verify_note or False)
        if not (verify_note or "").strip():
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Findings"),
                )
            )
        verify_verdict = vals.get(
            "verify_verdict", self.verify_verdict or False
        )
        if not verify_verdict:
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Verdict"),
                )
            )
        if self.product_id.tracking == "lot":
            if not self.lot_id.exists():
                raise UserError(
                    _(
                        "Lot-tracked %(product)s needs its repaired lot to "
                        "finish %(job)s; record the source lot on the job "
                        "first.",
                        product=self.product_id.display_name,
                        job=self.name,
                    )
                )
            if (
                not self.repaired_lot_id.exists()
                or not self.lot_move_id.exists()
                or self.lot_move_id.state != "done"
            ):
                raise UserError(
                    _(
                        "The repaired lot of %(job)s is not rotated yet; "
                        "finish through the button of %(job)s.",
                        job=self.name,
                    )
                )
        if not self.consumption_ids:
            return
        for line in self.consumption_ids:
            line._check_complete()
        self._check_consumption_stock()
        for line in self.consumption_ids:
            if not line.product_uom_qty:
                continue
            if not line.move_id.exists() or line.move_id.state != "done":
                raise UserError(
                    _(
                        "Consumption of %(product)s is not executed yet; "
                        "finish through the button of %(job)s.",
                        product=line.product_id.display_name,
                        job=self.name,
                    )
                )
            if line.removed_mode == "ncr" and not line.child_ncr_id:
                raise UserError(
                    _(
                        "The follow-up NCR for %(product)s is missing; "
                        "finish through the button of %(job)s.",
                        product=(line.removed_product_id.display_name
                                 or line.product_id.display_name),
                        job=self.name,
                    )
                )

    def _check_manpower(self):
        """Ensure technician, labor, and work result are recorded.

        :raises UserError: when any of them is missing.
        """
        self.ensure_one()
        if not self.operator_id:
            raise UserError(
                _("Set the technician of %s first.", self.name)
            )
        if not self.labor_hours:
            raise UserError(
                _("Enter the labor duration (minutes) of %s first.", self.name)
            )
        if not self.work_note:
            raise UserError(
                _("Describe the work result of %s first.", self.name)
            )

    def _check_verification(self):
        """Ensure the form verification is recorded before finishing.

        The findings and the verdict live on the job form itself;
        finishing without them is blocked with the same message the
        finish popup used to show.

        :raises UserError: when findings or verdict are missing.
        """
        self.ensure_one()
        if not (self.verify_note or "").strip():
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Findings"),
                )
            )
        if not self.verify_verdict:
            raise UserError(
                _(
                    "Before finishing, fill in: %(label)s.",
                    label=_("Verification Verdict"),
                )
            )

    def action_start(self):
        """Start the job (technician defaults to the starter).

        :return: True.
        """
        self.ensure_one()
        if not self.operator_id:
            self.with_context(ncr_job_button="start").write(
                {
                    "state": "in_progress",
                    "operator_id": self.env.user.id,
                }
            )
        else:
            self.with_context(ncr_job_button="start").write(
                {"state": "in_progress"}
            )
        return True

    def action_finish(self):
        """Validate, execute consumption, rotate the lot, and finish.

        Lot-tracked finished products move to a new round-suffixed
        lot in the NCR location (serials keep theirs, untracked need
        none). The re-examination lives on the job form itself; when
        the job carries a verdict, the NCR mirror updates in the
        same transaction. Everything runs in one transaction, so a
        failure rolls back consumption, rotation, and closing together.

        :return: True.
        :raises UserError: on missing data or insufficient stock.
        """
        self.ensure_one()
        if self.state not in ("open", "in_progress"):
            raise UserError(
                _("Start %s before finishing it.", self.name)
            )
        if not self.env.user._is_ncr_manager_or_admin():
            if self.operator_id != self.env.user:
                raise UserError(
                    _(
                        "Only the technician or a manager can finish %(job)s.",
                        job=self.name,
                    )
                )
        self._check_manpower()
        self._check_verification()
        for line in self.consumption_ids:
            line._check_complete()
        self._check_consumption_stock()
        self._check_finished_lot_name()
        for line in self.consumption_ids:
            line._execute()
        self._rotate_finished_lot()
        self.with_context(ncr_job_button="finish").write({"state": "done"})
        if self.verify_verdict:
            self.ncr_id.with_context(ncr_finish=True)._mirror_rework_verification(
                self
            )
        return True

    def _check_finished_lot_name(self):
        """Pre-check the finished-lot rotation name (fail fast, no moves).

        Runs the rotation validations without touching stock: a missing
        source lot, an invalid round, and a colliding lot name raise
        here, so the finish flow can fail before consuming any stock.
        An already rotated job returns its own lot name (retry-safe);
        serial or untracked products return False.

        Uniqueness follows the core ``stock.lot`` rule
        (``_check_unique_lot`` constrains name + product + company,
        where a company-less lot also collides), so the search covers
        the job company and company-less lots.

        :return: new lot name, own lot name when already rotated, or
            False when no rotation applies.
        :raises UserError: on a missing source lot, an invalid round,
            or a colliding lot name.
        """
        self.ensure_one()
        if (
            self.repaired_lot_id.exists()
            and self.lot_move_id.exists()
            and self.lot_move_id.state == "done"
        ):
            return self.repaired_lot_id.name
        product = self.product_id
        if product.tracking != "lot":
            return False
        old_lot = self.lot_id
        if not old_lot.exists():
            raise UserError(
                _(
                    "Lot-tracked %(product)s needs its repaired lot to "
                    "finish %(job)s; record the source lot on the job "
                    "first.",
                    product=product.display_name,
                    job=self.name,
                )
            )
        if self.round < 1:
            raise UserError(
                _(
                    "Repair round of %(job)s is invalid; rounds start "
                    "at 1.",
                    job=self.name,
                )
            )
        new_name = "%s%s" % (old_lot.name, round_suffix(self.round))
        company_id = self.company_id.id or False
        if company_id:
            domain = [
                ("name", "=", new_name),
                ("product_id", "=", product.id),
                "|",
                ("company_id", "=", company_id),
                ("company_id", "=", False),
            ]
        else:
            domain = [
                ("name", "=", new_name),
                ("product_id", "=", product.id),
                ("company_id", "=", False),
            ]
        existing = self.env["stock.lot"].search(domain, limit=1)
        if existing:
            raise UserError(
                _(
                    "Lot %(lot)s already exists for %(product)s; refusing "
                    "to overwrite it. Resolve the existing lot first, "
                    "then finish %(job)s again.",
                    lot=new_name,
                    product=product.display_name,
                    job=self.name,
                )
            )
        return new_name

    def _rotate_finished_lot(self):
        """Rotate a lot-tracked product to its new round lot at finish.

        Serial-tracked products keep their serial and untracked
        products need no lot, so both return without touching stock.
        A lot-tracked product opens ``<old lot><round letter>`` (round
        1 takes ``A``), moves the repaired quantity from the old lot
        to the new lot inside the NCR location, and leaves a chatter
        trace (old to new). An existing lot name is never overwritten:
        it stops with a concrete message instead.

        A single internal move cannot change a lot (Odoo preserves the
        lot on both ends), so the rotation itself runs as a quant pair
        (old lot down, new lot up); a done NCR-location move under the
        old lot documents the rotation next to the job origin.

        :return: True when rotated (or already rotated), False when
            no lot applies.
        :raises UserError: on a missing source lot, an invalid round,
            a colliding lot name, or short stock in the NCR location.
        """
        self.ensure_one()
        if (
            self.repaired_lot_id.exists()
            and self.lot_move_id.exists()
            and self.lot_move_id.state == "done"
        ):
            return True
        product = self.product_id
        if product.tracking != "lot":
            return False
        new_name = self._check_finished_lot_name()
        old_lot = self.lot_id
        new_lot = self.env["stock.lot"].create(
            {
                "name": new_name,
                "product_id": product.id,
                "company_id": self.company_id.id,
            }
        )
        qty = self.uom_id._compute_quantity(
            self.product_uom_qty, product.uom_id
        )
        if qty <= 0:
            raise UserError(
                _(
                    "Quantity must be positive to rotate the lot of "
                    "%(job)s: enter the repaired amount.",
                    job=self.name,
                )
            )
        ncr_location = self.ncr_id.ncr_location_id
        available = available_qty_at(self.env, product, ncr_location, old_lot)
        if available < qty:
            raise UserError(
                _(
                    "Only %(avail)s available for %(product)s in "
                    "%(loc)s.",
                    avail=available,
                    product=product.display_name,
                    loc=ncr_location.display_name,
                )
            )
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom_qty": self.product_uom_qty,
                "quantity": self.product_uom_qty,
                "product_uom": self.uom_id.id,
                # Same guard as NCR segregation moves: never inherit a
                # default_picking_id from the caller context.
                "picking_id": False,
                "location_id": ncr_location.id,
                "location_dest_id": ncr_location.id,
                "company_id": self.company_id.id,
                "origin": self.name,
                "picked": True,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "product_uom_id": self.uom_id.id,
                            "quantity": self.product_uom_qty,
                            "location_id": ncr_location.id,
                            "location_dest_id": ncr_location.id,
                            "lot_id": old_lot.id,
                        },
                    )
                ],
            }
        )
        # Standalone move (no picking/scrap/inventory): core computes
        # ``reference`` only from those, so it stays False and
        # stock_account crashes on ``self.reference + ' - '`` at
        # valuation. A create value would be overwritten by the
        # compute, so pin it with a write (no dependency changes
        # afterwards, the value sticks).
        move.write({"reference": self.name})
        move._action_done()
        Quant = self.env["stock.quant"]
        Quant._update_available_quantity(
            product, ncr_location, -qty, lot_id=old_lot
        )
        Quant._update_available_quantity(
            product, ncr_location, qty, lot_id=new_lot
        )
        self.write(
            {
                "repaired_lot_id": new_lot.id,
                "lot_move_id": move.id,
            }
        )
        self.ncr_id.message_post(
            body=_(
                "Repair job %(job)s rotated %(qty)s %(unit)s from lot "
                "%(old)s to new lot %(new)s (round %(round)d) in "
                "%(loc)s.",
                job=self.name,
                qty=qty,
                unit=product.uom_id.display_name,
                old=old_lot.name,
                new=new_name,
                round=self.round,
                loc=ncr_location.display_name,
            ),
            subtype_xmlid="mail.mt_note",
        )
        return True

    def action_cancel(self):
        """Cancel an unfinished job (no stock moves exist yet).

        :return: True.
        """
        self.ensure_one()
        self.with_context(ncr_job_button="cancel").write(
            {"state": "cancelled"}
        )
        return True

    def _check_consumption_stock(self):
        """Verify every consumed part is available in its source.

        Zero-quantity rows need no stock and are skipped. A picked
        source is checked at that shelf; without one, the NCR
        warehouse stock (and its child locations) must cover the
        quantity in total.

        :raises UserError: listing the first short part.
        """
        quant_model = self.env["stock.quant"]
        for line in self.consumption_ids:
            if not line.product_uom_qty:
                continue
            if not line.source_location_id:
                plan_auto_consumption(self.env, line.job_id, line)
                continue
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "=", line.source_location_id.id),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            available = sum(
                quant.quantity - quant.reserved_quantity
                for quant in quant_model.search(domain)
            )
            needed = line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
            if available < needed:
                raise UserError(
                    _(
                        "Only %(avail)s available for %(product)s in "
                        "%(loc)s.",
                        avail=available,
                        product=line.product_id.display_name,
                        loc=line.source_location_id.display_name,
                    )
                )

    def _production_location(self):
        """Return the consumption destination (production location).

        :raises UserError: when none exists for the company.
        """
        self.ensure_one()
        location = self.env["stock.location"].search(
            [
                ("usage", "=", "production"),
                "|",
                ("company_id", "=", False),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not location:
            raise UserError(
                _(
                    "No production location found for %s.",
                    self.company_id.display_name,
                )
            )
        return location

    def _open_part_ncr(self, line):
        """Open a stock-free follow-up NCR for a removed part.

        The part has no separate stock (it lived inside the reworked
        unit), so the child tracks no stock: decision and closing skip
        stock moves. The chain stays visible through ``parent_id``.
        The lineage is bound via ``ncr_part_line_id`` context so a
        forged ``ncr_part`` create without the removed-mode line fails.

        :param line: the consumption line holding the removed part.
        :return: created ``matiamobility.ncr`` record.
        """
        self.ensure_one()
        parent = self.ncr_id
        return self.env["matiamobility.ncr"].with_context(
            ncr_part=True, ncr_part_line_id=line.id
        ).create(
            {
                "parent_id": parent.id,
                "company_id": parent.company_id.id,
                "warehouse_id": parent.warehouse_id.id,
                "ncr_location_id": parent.ncr_location_id.id,
                "source_location_id": parent.source_location_id.id,
                "source_type": "standalone",
                "reporter_id": self.env.user.id,
                "defect_description": _(
                    "Defective %(part)s removed during repair job %(job)s "
                    "of %(ncr)s (replaced with %(replacement)s).",
                    part=line.removed_product_id.display_name,
                    job=self.name,
                    ncr=parent.name,
                    replacement=line.product_id.display_name,
                ),
                "track_stock": False,
                "line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": line.removed_product_id.id,
                            "product_uom_qty": line.removed_product_uom_qty,
                            "uom_id": line.removed_uom_id.id,
                            "lot_id": line.removed_lot_id.id or False,
                            "origin_location_id": parent.source_location_id.id,
                        },
                    )
                ],
            }
        )


class NcrReworkLine(models.Model):
    """One component consumed from stock by a material rework."""

    _name = "matiamobility.ncr.rework.line"
    _description = "NCR Repair Consumed Part"
    _order = "id"

    job_id = fields.Many2one(
        string="Repair Job",
        comodel_name="matiamobility.ncr.rework",
        required=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="job_id.company_id",
        store=True,
        readonly=True,
    )
    bom_line_id = fields.Many2one(
        string="BOM Line",
        comodel_name="mrp.bom.line",
        help="BOM row this consumption comes from: the component and "
        "its variant are taken from this row, never typed by hand.",
    )
    bom_qty = fields.Float(
        string="BOM Quantity",
        compute="_compute_bom_qty",
        compute_sudo=True,
        store=False,
        readonly=True,
        digits="Product Unit",
        help="Quantity of the component on its BOM row (structure info).",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        readonly=True,
        check_company=True,
        help="New component taken from stock (from the BOM row above).",
    )
    has_product_pdf = fields.Boolean(
        string="Has Product PDF",
        compute="_compute_has_product_pdf",
        store=False,
        help="Whether the <Internal Reference>.pdf document is attached "
        "to this part's product. The drawing icon opens that file.",
    )
    product_uom_qty = fields.Float(
        string="Changed Quantity",
        required=True,
        digits="Product Unit",
        help="Consumed quantity in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Consumed Lot",
        comodel_name="stock.lot",
        domain="[('id', 'in', available_lot_ids)]",
        check_company=True,
        help="Required for lot/serial tracked components.",
    )
    available_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_available_lots",
        store=False,
        help="Lots of this product with free stock in the NCR "
        "warehouse Stock/Spare scope (or at the source location "
        "once picked); the current lot stays selectable.",
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=False,
        domain="[('id', 'in', available_source_location_ids)]",
        help="Shelf the stock is taken from; empty means automatic: "
        "at finish the quantity is taken from the NCR warehouse "
        "stock (and its spare locations).",
    )
    available_source_location_ids = fields.Many2many(
        string="Available Source Locations",
        comodel_name="stock.location",
        compute="_compute_available_source_locations",
        store=False,
        help="Stock and Spare locations of the NCR warehouse holding "
        "on-hand stock of this product; the source can only be "
        "picked from here. The current source stays selectable.",
    )
    available_qty = fields.Float(
        string="On Hand",
        compute="_compute_available_qty",
        store=False,
        digits="Product Unit",
        help="Free quantity of this product at the source location "
        "(lot-aware when a lot is set); without a source, the NCR "
        "warehouse stock (and its spare locations) in total. The "
        "consumed quantity cannot exceed it.",
    )
    move_id = fields.Many2one(
        string="Consumption Move",
        comodel_name="stock.move",
        readonly=True,
        help="Stock move executed when the job finished.",
    )
    removed_mode = fields.Selection(
        string="Removed Part Decision",
        selection=[
            ("scrap", "Scrap"),
            ("ncr", "Open Follow-up NCR"),
        ],
        help="What happens to the defective part this component replaces: "
        "scrap it (documentary, no stock move), or open a follow-up NCR "
        "for it (no separate stock; tracked inside the parent unit).",
    )
    removed_product_id = fields.Many2one(
        string="Removed Part",
        comodel_name="product.product",
        check_company=True,
        help="Defective part taken out of the repaired unit.",
    )
    removed_product_uom_qty = fields.Float(
        string="Removed Quantity",
        digits="Product Unit",
        help="Removed quantity in the removed unit.",
    )
    removed_uom_id = fields.Many2one(
        string="Removed Unit",
        comodel_name="uom.uom",
        help="Unit of the removed quantity.",
    )
    removed_lot_id = fields.Many2one(
        string="Removed Lot",
        comodel_name="stock.lot",
        domain="[('product_id', '=', removed_product_id)]",
        check_company=True,
        help="Lot or serial of the removed part, if known.",
    )
    child_ncr_id = fields.Many2one(
        string="Follow-up NCR",
        comodel_name="matiamobility.ncr",
        readonly=True,
        help="Follow-up NCR opened for the removed part at job finish.",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty >= 0)",
        _("Line quantity cannot be negative."),
    )
    _removed_qty_positive = models.Constraint(
        "CHECK(removed_product_id IS NULL "
        "OR COALESCE(removed_product_uom_qty, 0) > 0)",
        _("Removed quantity must be positive."),
    )

    def action_open_product_forecast(self):
        """Open the standard availability forecast of the component.

        Read-only drill-down: the forecast shows on-hand, reserved,
        incoming, and outgoing quantities, so a reservation blocking
        this consumption can be found and released on its own
        document. The context is pinned to the product: the stock
        (and mrp) forecast components read BOM fields off the
        calling model, which a repair line does not have.

        :return: ``stock_forecasted`` client action.
        """
        self.ensure_one()
        action = self.product_id.action_product_forecast_report()
        action["context"] = {
            "active_model": "product.product",
            "active_id": self.product_id.id,
        }
        return action

    @api.depends("product_id")
    def _compute_has_product_pdf(self):
        """Flag parts whose product holds the convention-named PDF.

        Shared QC helper; batched, non-stored.

        :return: None (writes computed fields).
        """
        templates = self.mapped("product_id.product_tmpl_id")
        pdf_map = pdf_helper.compute_pdf_map(self.env, templates)
        for line in self:
            template = line.product_id.product_tmpl_id
            line.has_product_pdf = (
                bool(template) and pdf_map.get(template.id) is not None
            )

    def action_open_product_pdf(self):
        """Open this part's product PDF directly in a popup.

        The popup renders the PDF itself inline (readonly preview),
        not the ``product.document`` edit form.

        @return: ``ir.actions.act_window`` dict (``target=new``).
        """
        self.ensure_one()
        return pdf_helper.open_product_pdf_action(
            self.env,
            self.product_id.product_tmpl_id,
            self.product_id.display_name,
        )

    @api.depends("bom_line_id")
    def _compute_bom_qty(self):
        """Show the BOM row quantity without cross-company read errors.

        ``bom_line_id`` may point at another company's row (TR BOM used
        from a US job); a plain related field would read it as the user
        and hit the global multi-company rule. Sudo keeps it structure
        metadata.

        :return: None (writes computed fields).
        """
        for line in self:
            sudo_line = (
                line.bom_line_id.sudo() if line.bom_line_id else False
            )
            line.bom_qty = sudo_line.product_qty if sudo_line else 0.0

    def _check_job_open(self):
        """Ensure the parent job is still editable by this user.

        :raises UserError: when the job is finished or foreign.
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for line in self:
            if line.job_id.state not in ("open", "in_progress"):
                raise UserError(
                    _(
                        "Lines of finished %s cannot change.",
                        line.job_id.name,
                    )
                )
            if (
                not manager_or_admin
                and line.job_id.operator_id != self.env.user
            ):
                raise UserError(
                    _(
                        "Only the technician or a manager can change lines "
                        "of %s.",
                        line.job_id.name,
                    )
                )

    @api.depends("product_id", "source_location_id", "lot_id")
    def _compute_available_lots(self):
        """List free-stock lots for the consumed component.

        Same rule as the NCR batch rows: the NCR warehouse
        Stock/Spare scope, narrowed to the picked source. The
        current lot is kept only when the user can still read it
        (cross-company lots drop out instead of crashing the form).
        The sudo-found ids are filtered through a user-scope search
        that never raises. The field must stay in the view arch
        (even invisible): the web client only computes fields
        present in the arch spec, otherwise the dropdown sees an
        empty list.

        :return: None (writes computed fields).
        """
        scope_cache = {}
        for line in self:
            sudo_ids = stocked_lot_ids(
                self.env,
                line.job_id.ncr_id.warehouse_id,
                line.product_id,
                line.source_location_id or False,
                _scope_cache=scope_cache,
            )
            visible_ids = user_visible_lot_ids(
                self.env, sudo_ids, line.lot_id
            )
            line.available_lot_ids = self.env["stock.lot"].browse(visible_ids)

    @api.depends("product_id", "source_location_id")
    def _compute_available_source_locations(self):
        """List locations selectable as the consumption source.

        Only Stock/Spare shelves of the NCR warehouse holding
        on-hand stock of this product — the same picker the NCR
        batch rows use. The current source stays selectable. The
        field must stay in the view arch (even invisible), same
        rule as the lot list.

        :return: None (writes computed fields).
        """
        scope_cache = {}
        for line in self:
            avail = stocked_location_ids(
                self.env,
                line.job_id.ncr_id.warehouse_id,
                line.product_id,
                _scope_cache=scope_cache,
            )
            own = (
                line.source_location_id.id
                if line.source_location_id
                else False
            )
            ids = set(avail)
            if own:
                ids.add(own)
            line.available_source_location_ids = self.env[
                "stock.location"
            ].browse(sorted(ids))

    @api.depends("product_id", "source_location_id", "lot_id")
    def _compute_available_qty(self):
        """Show the free quantity behind the finish guard (lot-aware).

        With a source picked, the free stock at that shelf; without
        one, the NCR warehouse Stock/Spare scope in total — the same
        number the finish check enforces. The field must be in the
        view arch to recompute on product/source/lot change.

        :return: None (writes computed fields).
        """
        scope_cache = {}
        for line in self:
            if line.source_location_id:
                line.available_qty = available_qty_at(
                    self.env,
                    line.product_id,
                    line.source_location_id,
                    line.lot_id,
                )
                continue
            scope_ids = stock_spare_location_ids(
                self.env,
                line.job_id.ncr_id.warehouse_id,
                _scope_cache=scope_cache,
            )
            domain = [
                ("product_id", "=", line.product_id.id),
                ("location_id", "child_of", scope_ids),
                ("quantity", ">", 0),
            ]
            if line.lot_id:
                domain.append(("lot_id", "=", line.lot_id.id))
            line.available_qty = sum(
                quant.quantity - quant.reserved_quantity
                for quant in self.env["stock.quant"]
                .sudo()
                .search(domain)
            )

    @staticmethod
    def _fill_from_bom_line(env, vals):
        """Derive the component and unit from the BOM row in values.

        The row is read sudoed: it may belong to another company
        (TR BOM used from a US job) and the global multi-company rule
        would otherwise block the repair decision.

        :param env: Odoo environment.
        :param vals: line values holding ``bom_line_id``.
        :return: ``product.product`` record (possibly empty).
        """
        bom_line = (
            env["mrp.bom.line"].sudo().browse(vals.get("bom_line_id"))
        )
        if bom_line.exists():
            vals["product_id"] = bom_line.product_id.id
            vals["uom_id"] = bom_line.product_id.uom_id.id
            return bom_line.product_id
        return env["product.product"].browse()

    @api.model_create_multi
    def create(self, vals_list):
        """Block lines on finished jobs, and off-BOM rows.

        Every consumption row comes from a BOM row of the job's own
        bill of materials; the component and unit follow that row, so
        free product entry (including over RPC) is rejected. BOM rows
        are read sudoed so a US job can consume from its TR-only BOM.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        if is_trusted_migration(self.env):
            return super().create(vals_list)
        for vals in vals_list:
            job = self.env["matiamobility.ncr.rework"].browse(
                vals.get("job_id")
            )
            if not job.exists() or job.state not in ("open", "in_progress"):
                raise UserError(
                    _(
                        "Repair lines can only be added to an open job."
                    )
                )
            if not vals.get("bom_line_id"):
                if not vals.get("product_id"):
                    raise UserError(
                        _(
                            "Select the product of %(job)s first: consumption "
                            "rows come from the bill of materials.",
                            job=job.name,
                        )
                    )
                bom = resolve_job_bom(self.env, job.product_id, job.company_id)
                product = self.env["product.product"].browse(
                    vals.get("product_id")
                )
                assert_job_bom_product(self.env, job, product)
                sudo_line = _bom_line_for_product(bom, product)
                if not sudo_line:
                    raise UserError(
                        _(
                            "Product %(product)s is not in the bill of "
                            "materials %(bom)s of repair job %(job)s; only "
                            "BOM components can be consumed as material.",
                            product=product.display_name,
                            bom=bom.display_name,
                            job=job.name,
                        )
                    )
                vals["bom_line_id"] = sudo_line.id
            bom_line = self.env["mrp.bom.line"].sudo().browse(
                vals["bom_line_id"]
            )
            assert_job_bom_line(self.env, job, bom_line)
            self._fill_from_bom_line(self.env, vals)
            product = self.env["product.product"].browse(
                vals.get("product_id")
            )
            assert_job_bom_product(self.env, job, product)
        records = super().create(vals_list)
        records._check_job_open()
        return records

    def write(self, vals):
        """Block edits on finished jobs, and off-BOM rows.

        The component and unit always follow the BOM row: changing the
        row re-derives them. A direct product pick is accepted as well
        (wizard path): its row is resolved sudoed per job, so a US job
        can use its TR-only BOM. A direct unit edit alone is rejected.
        BOM rows are read sudoed for cross-company structures.

        :param vals: values to write.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        self._check_job_open()
        if "product_id" in vals and "bom_line_id" not in vals:
            for line in self:
                job = (
                    self.env["matiamobility.ncr.rework"].browse(vals["job_id"])
                    if "job_id" in vals
                    else line.job_id
                )
                bom = resolve_job_bom(
                    self.env, job.product_id, job.company_id
                )
                product = self.env["product.product"].browse(
                    vals["product_id"]
                )
                sudo_line = _bom_line_for_product(bom, product)
                if not sudo_line:
                    assert_job_bom_line(
                        self.env, job, self.env["mrp.bom.line"].browse()
                    )
                per_vals = dict(vals)
                per_vals["bom_line_id"] = sudo_line.id
                super(NcrReworkLine, line).write(per_vals)
            return True
        if "bom_line_id" in vals or "job_id" in vals:
            Jobs = self.env["matiamobility.ncr.rework"]
            BomLines = self.env["mrp.bom.line"].sudo()
            for line in self:
                job = (
                    Jobs.browse(vals["job_id"])
                    if "job_id" in vals
                    else line.job_id
                )
                if "job_id" in vals and not job.exists():
                    continue
                bom_line = (
                    BomLines.browse(vals["bom_line_id"])
                    if "bom_line_id" in vals
                    else line.bom_line_id
                )
                assert_job_bom_line(self.env, job, bom_line)
        if "bom_line_id" in vals:
            fresh = dict(vals)
            self._fill_from_bom_line(self.env, fresh)
            vals = fresh
        elif "product_id" in vals or "uom_id" in vals:
            raise UserError(
                _(
                    "Product and unit of %(job)s follow its bill of "
                    "materials; pick the product instead.",
                    job=self[:1].job_id.name,
                )
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_job_live(self):
        """Block deletion from finished jobs.

        :raises UserError: when the parent job is not open.
        """
        if is_trusted_migration(self.env):
            return
        if any(line.job_id.state not in ("open", "in_progress") for line in self):
            raise UserError(
                _("Lines of a finished job cannot be deleted.")
            )

    @api.constrains("product_id", "uom_id")
    def _check_uom(self):
        """Reject units that cannot convert into the product unit.

        :raises ValidationError: when the unit cannot convert.
        """
        for line in self:
            if not line.product_id or not line.uom_id:
                continue
            product_uom = line.product_id.uom_id
            if not line.uom_id._has_common_reference(product_uom):
                raise ValidationError(
                    _(
                        "Unit %(uom)s is not compatible with product %(product)s.",
                        uom=line.uom_id.display_name,
                        product=line.product_id.display_name,
                    )
                )

    @api.constrains("product_id", "lot_id", "product_uom_qty")
    def _check_tracking(self):
        """Enforce lot/serial rules on consumed components.

        Zero-quantity prefill rows carry no stock and are exempt.

        :raises ValidationError: when a tracked component lacks a lot, or a
            serial quantity differs from one.
        """
        for line in self:
            if not line.product_uom_qty:
                continue
            tracking = line.product_id.tracking
            if tracking in ("lot", "serial") and not line.lot_id:
                raise ValidationError(
                    _(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise ValidationError(
                    _(
                        "Serial tracked product %(product)s must move one unit at a time.",
                        product=line.product_id.display_name,
                    )
                )

    def _check_complete(self):
        """Ensure the line is fully filled before finishing.

        Zero-quantity prefill rows count as without material: only the
        BOM row, the component, and the unit are required for them.
        Positive rows need the full consumption data.

        :raises UserError: on the first gap.
        """
        self.ensure_one()
        if not self.bom_line_id:
            raise UserError(
                _(
                    "BOM line is required for every consumed part of "
                    "%(job)s: pick the BOM row being consumed.",
                    job=self.job_id.name,
                )
            )
        if not self.product_id:
            raise UserError(
                _(
                    "Product is required for every consumed part of %(job)s: "
                    "pick the consumed component.",
                    job=self.job_id.name,
                )
            )
        if not self.uom_id:
            raise UserError(
                _(
                    "Unit is required for every consumed part of %(job)s: "
                    "it follows the product automatically.",
                    job=self.job_id.name,
                )
            )
        assert_job_bom_line(self.env, self.job_id, self.bom_line_id)
        assert_job_bom_product(self.env, self.job_id, self.product_id)
        if self.product_uom_qty < 0:
            raise UserError(
                _(
                    "Changed quantity must be positive for every consumed "
                    "part of %(job)s: enter the consumed amount.",
                    job=self.job_id.name,
                )
            )
        if not self.product_uom_qty:
            if (
                self.removed_mode
                or self.removed_product_id
                or self.removed_lot_id
                or self.removed_product_uom_qty
            ):
                raise UserError(
                    _(
                        "Zero-quantity row of %(job)s carries removed-part "
                        "data: enter a changed quantity or clear the "
                        "removed part.",
                        job=self.job_id.name,
                    )
                )
            return
        # No source means automatic: at finish the quantity is taken
        # from the NCR warehouse stock (and its spare locations).
        # A consumed quantity always replaces a removed part, so the
        # removed-part decision is mandatory with it.
        if not self.removed_mode:
            raise UserError(
                _(
                    "Set how the removed part of %s is handled (scrap "
                    "or follow-up NCR).",
                    self.job_id.name,
                )
            )
        if self.removed_product_id:
            if not self.removed_mode:
                raise UserError(
                    _(
                        "Set how the removed part of %s is handled (scrap "
                        "or follow-up NCR).",
                        self.job_id.name,
                    )
                )
            if not self.removed_uom_id or not (
                self.removed_product_uom_qty > 0
            ):
                raise UserError(
                    _(
                        "Removed quantity and unit are required for the "
                        "removed part of %(job)s: enter how much was taken out.",
                        job=self.job_id.name,
                    )
                )
        # The removed part itself is derived at finish from the
        # consumed row and the repaired unit (same product, quantity,
        # and unit; the repaired lot), so no removed-part entry is
        # needed here.

    def _derive_removed_part(self):
        """Fill the removed part from the consumed row and the job.

        The swap is 1:1 by definition: the removed part is the
        consumed component in the consumed quantity and unit, taken
        out of the repaired lot. Runs at finish, so the follow-up
        NCR and the history carry the right values without typing.

        :return: True when derived, False when already set or no
            decision.
        """
        self.ensure_one()
        if not self.removed_mode or self.removed_product_id:
            return False
        self.write(
            {
                "removed_product_id": self.product_id.id,
                "removed_product_uom_qty": self.product_uom_qty,
                "removed_uom_id": self.uom_id.id,
                "removed_lot_id": self.job_id.lot_id.id or False,
            }
        )
        return True

    def _execute(self):
        """Create and complete the consumption move (stock to production).

        Zero-quantity rows execute nothing and return False. A picked
        source moves from that shelf; without one, the quantity is
        split automatically across the NCR warehouse stock (and its
        child locations), one move line per location. If the line
        carries a removed part with a follow-up NCR decision, the
        child NCR is opened as well (stock-free, tracked inside the
        parent unit).

        :return: executed stock.move (the existing one when already
            done, False for zero-quantity rows).
        """
        self.ensure_one()
        if not self.product_uom_qty:
            return False
        if self.move_id.exists() and self.move_id.state == "done":
            return self.move_id
        self._derive_removed_part()
        dest = self.job_id._production_location()
        if self.source_location_id:
            allocations = [
                (
                    self.source_location_id.id,
                    self.lot_id.id or False,
                    self.product_uom_qty,
                )
            ]
        else:
            allocations = plan_auto_consumption(
                self.env, self.job_id, self
            )
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_id.id,
                "product_uom_qty": self.product_uom_qty,
                "quantity": self.product_uom_qty,
                "product_uom": self.uom_id.id,
                # Same guard as NCR segregation moves: never inherit a
                # default_picking_id from the caller context.
                "picking_id": False,
                "location_id": allocations[0][0],
                "location_dest_id": dest.id,
                "company_id": self.company_id.id,
                "origin": self.job_id.name,
                "picked": True,
                "move_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": self.product_id.id,
                            "product_uom_id": self.uom_id.id,
                            "quantity": qty,
                            "location_id": loc_id,
                            "location_dest_id": dest.id,
                            "lot_id": lot_id,
                        },
                    )
                    for loc_id, lot_id, qty in allocations
                ],
            }
        )
        # Standalone move (no picking/scrap/inventory): core computes
        # ``reference`` only from those, so it stays False and
        # stock_account crashes on ``self.reference + ' - '`` at
        # valuation. A create value would be overwritten by the
        # compute, so pin it with a write (no dependency changes
        # afterwards, the value sticks).
        move.write({"reference": self.job_id.name})
        move._action_done()
        self.move_id = move.id
        if self.removed_mode == "ncr" and not self.child_ncr_id:
            self.child_ncr_id = self.job_id._open_part_ncr(self).id
        return move
