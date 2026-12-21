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
from odoo.exceptions import AccessError, UserError, ValidationError

from . import product_pdf as pdf_helper
from ..ncr_stock import (
    available_qty_at,
    is_trusted_migration,
    stock_spare_location_ids,
    stocked_location_ids,
    stocked_lot_ids,
    user_visible_lot_ids,
)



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
            env._(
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
            env._(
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
            env._(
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
            env._(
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
            env._(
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
        help="Technician doing the repair. Defaults to who starts the job. "
        "Must hold NCR Reporter rights (the job form is not openable "
        "without them).",
    )
    x_assigned_other = fields.Boolean(
        string="Assigned to Another Technician",
        compute="_compute_x_assigned_other",
        store=False,
        help="Whether another technician owns this job; execution "
        "buttons hide for anyone else.",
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
        help="Bill of materials of the repaired product as plain text. "
        "The BOM is only a structure list; stock always leaves the "
        "job company.",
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
        help="New lot opened for the repaired quantity at return "
        "(lot-tracked finished products only).",
    )
    lot_move_id = fields.Many2one(
        string="Lot Rotation Move",
        comodel_name="stock.move",
        readonly=True,
        help="Internal move documenting the old-to-new lot rotation "
        "in the NCR location at return.",
    )

    _name_unique = models.Constraint(
        "UNIQUE(name)",
        # pylint: disable-next=prefer-env-translation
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

    @api.depends("operator_id")
    def _compute_x_assigned_other(self):
        """Flag jobs owned by another technician for this user.

        :return: None (writes computed fields).
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for job in self:
            job.x_assigned_other = bool(
                job.operator_id
                and job.operator_id.id != self.env.user.id
                and not manager_or_admin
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
            job.bom_name = bom.display_name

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

    @api.ondelete(at_uninstall=False)
    def _unlink_guard(self):
        """Block deleting repair jobs (except cancelled cleanup).

        Deleting an open/done job strands the parent NCR (banner
        waits for jobs that no longer exist, verification cannot be
        recorded) and cascade-deletes the execution history.

        :raises UserError: when a non-cancelled job is deleted.
        """
        if is_trusted_migration(self.env):
            return
        if any(job.state != "cancelled" for job in self):
            raise UserError(
                self.env._(
                    "Repair jobs cannot be deleted; cancel the job "
                    "instead."
                )
            )

    def _check_operator_rights(self, operator_id):
        """Require the technician to hold NCR Reporter rights.

        The job form needs Reporter ACL to open at all, so assigning a
        user without the group would strand the job (buttons visible,
        every action an AccessError). Reject the assignment instead
        with a plain message.

        :param operator_id: candidate technician user id.
        :raises UserError: when the user lacks NCR Reporter rights.
        """
        operator = self.env["res.users"].browse(operator_id)
        if not operator.exists() or operator.id == 1:
            return
        if not (
            operator.has_group("matiamobility_qc.group_ncr_user")
            or operator.has_group("matiamobility_qc.group_ncr_manager")
            or operator.has_group("base.group_system")
        ) or not (
            operator.has_group("stock.group_stock_user")
            or operator.has_group("stock.group_stock_manager")
            or operator.has_group("base.group_system")
        ):
            raise UserError(
                self.env._(
                    "Technician %(user)s needs NCR Reporter rights "
                    "and Inventory user rights to work on repair jobs.",
                    user=operator.display_name,
                )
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
                self.env._(
                    "Repair jobs are created automatically by the repair "
                    "decision; they cannot be created by hand."
                )
            )
        if not self.env.user._is_ncr_manager_or_admin():
            raise UserError(
                self.env._(
                    "Only the NCR Manager group can create repair jobs "
                    "(they are created by the decision)."
                )
            )
        for vals in vals_list:
            if vals.get("operator_id"):
                self._check_operator_rights(vals["operator_id"])
            parent = self.env["matiamobility.ncr"].browse(
                vals.get("ncr_id")
            )
            if (
                not parent.exists()
                or parent.state != "decided"
                or parent.decision != "rework"
            ):
                raise UserError(
                    self.env._(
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
        if vals.get("operator_id"):
            self._check_operator_rights(vals["operator_id"])
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        target = vals.get("state")
        for job in self:
            # An open job with no technician may be claimed by its starter:
            # action_start writes the caller as operator (Technician field
            # defaults to who starts the job). A job already assigned to
            # someone else stays theirs and managers'; nobody can take it
            # over.
            self_claim = (
                job.state == "open"
                and not job.operator_id
                and vals.get("operator_id") == self.env.user.id
            )
            if job.state in ("done", "cancelled"):
                if set(vals) == {"active"} and manager_or_admin:
                    continue
                if (
                    job.state == "done"
                    and self.env.context.get("ncr_return_rotation")
                    and manager_or_admin
                    and set(vals) <= {"repaired_lot_id", "lot_move_id"}
                    and not job.repaired_lot_id
                    and not job.lot_move_id
                ):
                    # The return rotation stamps the repaired lot (and its
                    # documenting move) on finished jobs: filling empty
                    # fields only, never changing a stamp. Content is
                    # re-verified: the lot must be this job product's lot
                    # in this company, the move this NCR's own internal
                    # rename move. Forged rewrites stay rejected.
                    lot = self.env["stock.lot"].browse(
                        vals.get("repaired_lot_id")
                    )
                    move = self.env["stock.move"].browse(
                        vals.get("lot_move_id")
                    )
                    ncr = job.ncr_id
                    content_ok = (
                        not lot
                        or (
                            lot.product_id.id == job.product_id.id
                            and lot.company_id.id in (False, ncr.company_id.id)
                        )
                    ) and (
                        not move
                        or (
                            move.product_id.id == job.product_id.id
                            and move.location_id.id
                            == ncr.ncr_location_id.id
                            and move.location_dest_id.id
                            == ncr.ncr_location_id.id
                            and move.origin == ncr.name
                        )
                    )
                    if content_ok:
                        continue
                raise UserError(
                    self.env._(
                        "Finished %(job)s cannot change.",
                        job=job.name,
                    )
                )
            if (
                not manager_or_admin
                and job.operator_id != self.env.user
                and not self_claim
            ):
                raise UserError(
                    self.env._(
                        "Only the technician or a manager can change %(job)s.",
                        job=job.name,
                    )
                )
            if set(vals) & self._LOCKED_AFTER_START:
                raise UserError(
                    self.env._(
                        "Scope of %(job)s is locked after creation; only "
                        "execution details can change.",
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
                        self.env._(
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
                        self.env._(
                            "Status of %(job)s can only be set by its button.",
                            job=job.name,
                        )
                    )
                if target == "done":
                    job._check_finish_ready(vals)
            elif set(vals) & self._LOCKED_AFTER_START:
                raise UserError(
                    self.env._(
                        "Scope of %(job)s is locked after creation; only "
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
        if self.lot_id and self.lot_id.product_id != self.product_id:
            raise UserError(
                self.env._(
                    "The lot of %(job)s does not belong to its product.",
                    job=self.name,
                )
            )
        if (
            self.ncr_line_id
            and self.ncr_line_id.product_id != self.product_id
        ):
            raise UserError(
                self.env._(
                    "The batch line of %(job)s does not match its product.",
                    job=self.name,
                )
            )
        operator = vals.get("operator_id", self.operator_id.id or False)
        if not operator:
            raise UserError(
                self.env._("Set the technician of %s first.", self.name)
            )
        labor = (
            vals["labor_hours"]
            if "labor_hours" in vals
            else self.labor_hours
        )
        if labor is None or labor < 0:
            raise UserError(
                self.env._("Enter the labor duration (minutes) of %s first.", self.name)
            )
        note = vals.get("work_note", self.work_note or False)
        if not (note or "").strip():
            raise UserError(
                self.env._("Describe the work result of %s first.", self.name)
            )
        verify_note = vals.get("verify_note", self.verify_note or False)
        if not (verify_note or "").strip():
            raise UserError(
                self.env._(
                    "Before finishing, fill in: %(label)s.",
                    label=self.env._("Verification Findings"),
                )
            )
        verify_verdict = vals.get(
            "verify_verdict", self.verify_verdict or False
        )
        if not verify_verdict:
            raise UserError(
                self.env._(
                    "Before finishing, fill in: %(label)s.",
                    label=self.env._("Verification Verdict"),
                )
            )
        if self.product_id.tracking == "lot":
            if not self.lot_id.exists():
                raise UserError(
                    self.env._(
                        "Lot-tracked %(product)s needs its repaired lot to "
                        "finish %(job)s; record the source lot on the job "
                        "first.",
                        product=self.product_id.display_name,
                        job=self.name,
                    )
                )
        if not self.consumption_ids:
            return
        for line in self.consumption_ids:
            line._check_complete()
        # Lines already executed by the finish button have consumed
        # their stock; re-checking availability after the move would
        # demand twice the free stock and roll the finish back.
        self._check_consumption_stock(skip_done_moves=True)
        for line in self.consumption_ids:
            if not line.product_uom_qty:
                continue
            if not line.move_id.exists() or line.move_id.state != "done":
                raise UserError(
                    self.env._(
                        "Consumption of %(product)s is not executed yet; "
                        "finish through the button of %(job)s.",
                        product=line.product_id.display_name,
                        job=self.name,
                    )
                )
            # The done move must be THIS line's own execution: same
            # product, exact quantity, production destination, lot
            # coherence, and not claimed by another line. A hand-stamped
            # foreign move must not satisfy the finish gate.
            move = line.move_id
            claimed_elsewhere = self.env[
                "matiamobility.ncr.rework.line"
            ].search(
                [("move_id", "=", move.id), ("id", "!=", line.id)], limit=1
            )
            move_qty = move.product_uom._compute_quantity(
                move.quantity, line.uom_id
            )
            if (
                claimed_elsewhere
                or move.product_id.id != line.product_id.id
                or move.location_dest_id.id != self._production_location().id
                or line.uom_id.compare(move_qty, line.product_uom_qty) != 0
                or (
                    line.lot_id
                    and line.lot_id.id
                    not in move.move_line_ids.mapped("lot_id").ids
                )
            ):
                raise UserError(
                    self.env._(
                        "Consumption of %(product)s is not executed yet; "
                        "finish through the button of %(job)s.",
                        product=line.product_id.display_name,
                        job=self.name,
                    )
                )
            if line.removed_mode == "ncr" and not line.child_ncr_id:
                raise UserError(
                    self.env._(
                        "The follow-up NCR for %(product)s is missing; "
                        "finish through the button of %(job)s.",
                        product=(line.removed_product_id.display_name
                                 or line.product_id.display_name),
                        job=self.name,
                    )
                )
            child_claimed_elsewhere = (
                self.env["matiamobility.ncr.rework.line"].search(
                    [
                        ("child_ncr_id", "=", line.child_ncr_id.id),
                        ("id", "!=", line.id),
                    ],
                    limit=1,
                )
                if line.child_ncr_id
                else False
            )
            if line.removed_mode == "ncr" and (
                child_claimed_elsewhere
                or line.child_ncr_id.parent_id != self.ncr_id
                or line.child_ncr_id.track_stock
            ):
                raise UserError(
                    self.env._(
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
                self.env._("Set the technician of %s first.", self.name)
            )
        if self.labor_hours < 0:
            raise UserError(
                self.env._("Enter the labor duration (minutes) of %s first.", self.name)
            )
        if not (self.work_note or "").strip():
            raise UserError(
                self.env._("Describe the work result of %s first.", self.name)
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
                self.env._(
                    "Before finishing, fill in: %(label)s.",
                    label=self.env._("Verification Findings"),
                )
            )
        if not self.verify_verdict:
            raise UserError(
                self.env._(
                    "Before finishing, fill in: %(label)s.",
                    label=self.env._("Verification Verdict"),
                )
            )

    def action_start(self):
        """Start the job (technician defaults to the starter).

        :return: True.
        """
        self.ensure_one()
        self.env.cr.execute(
            "SELECT state FROM matiamobility_ncr_rework "
            "WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(["state"])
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

    def _confirmation_wizard_ok(self, kind):
        """Whether a finish confirmation came from its wizard record.

        :param kind: ``"overuse"`` or ``"nomaterial"``.
        :return: True only for an existing wizard of this kind whose
            job is this record and whose creator is the caller.
        """
        self.ensure_one()
        wizard_id = self.env.context.get(f"ncr_{kind}_wizard_id")
        if not wizard_id:
            return False
        wizard = self.env[
            f"matiamobility.ncr.rework.{kind}.wizard"
        ].browse(wizard_id)
        return bool(
            wizard.exists()
            and wizard.job_id == self
            and wizard.create_uid == self.env.user
        )

    def action_finish(self):
        """Validate, execute consumption, and finish.

        The lot stays untouched at finish: a finished repair round does
        not rename anything. The single repaired lot per NCR is opened
        later, once, when the stock returns (Record New Decision with a
        return to stock); serials keep theirs and only collect the NCR
        note. The re-examination lives on the job form itself; when
        the job carries a verdict, the NCR mirror updates in the
        same transaction. Everything runs in one transaction, so a
        failure rolls back consumption and closing together.

        :return: True, or a confirmation wizard action when consumption
            exceeds the BOM quantity, or when every changed quantity
            is zero, and the finish was not already confirmed.
        :raises UserError: on missing data or insufficient stock.
        """
        self.ensure_one()
        # Lock order NCR -> job (same as re-decide): the mirror write
        # at finish end takes the NCR row second, so taking it first
        # here keeps one global order and avoids deadlock aborts.
        self.env.cr.execute(
            "SELECT id FROM matiamobility_ncr WHERE id = %s FOR UPDATE",
            (self.ncr_id.id,),
        )
        # Serialize concurrent finishes on this job row; re-read the
        # state under the lock so a second finish cannot execute the
        # same consumption twice.
        self.env.cr.execute(
            "SELECT state FROM matiamobility_ncr_rework "
            "WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(
            [
                "state",
                "operator_id",
                "labor_hours",
                "work_note",
                "verify_note",
                "verify_verdict",
            ]
        )
        # Consumption fields are part of the finish proof: drop any
        # cached copy so a concurrent line edit committed during the
        # lock wait is re-read before execution compares quantities.
        self.consumption_ids.invalidate_recordset(
            [
                "product_uom_qty",
                "source_location_id",
                "lot_id",
                "removed_mode",
                "product_id",
                "uom_id",
                "move_id",
                "child_ncr_id",
            ]
        )
        if self.state != "in_progress":
            raise UserError(
                self.env._("Start %s before finishing it.", self.name)
            )
        if not self.env.user._is_ncr_manager_or_admin():
            if self.operator_id != self.env.user:
                raise UserError(
                    self.env._(
                        "Only the technician or a manager can finish %(job)s.",
                        job=self.name,
                    )
                )
        self._check_manpower()
        self._check_verification()
        for line in self.consumption_ids:
            line._check_complete()
        try:
            self._check_consumption_stock()
        except AccessError:
            raise UserError(
                self.env._(
                    "Inventory access is required to finish %(job)s.",
                    job=self.name,
                )
            )
        overuse = self._overuse_lines()
        if overuse and not self._confirmation_wizard_ok("overuse"):
            return self._overuse_wizard_action(overuse)
        if (
            not self._confirmation_wizard_ok("nomaterial")
            and self.consumption_ids
            and not any(self.consumption_ids.mapped("product_uom_qty"))
        ):
            return self._nomaterial_wizard_action()
        try:
            for line in self.consumption_ids:
                line._execute()
        except AccessError:
            raise UserError(
                self.env._(
                    "Inventory access is required to finish %(job)s.",
                    job=self.name,
                )
            )
        self.with_context(ncr_job_button="finish").write({"state": "done"})
        if self.verify_verdict:
            self.ncr_id.with_context(ncr_finish=True)._mirror_rework_verification(
                self
            )
        return True


    def action_cancel(self):
        """Cancel an unfinished job (no stock moves exist yet).

        :return: True.
        """
        self.ensure_one()
        self.env.cr.execute(
            "SELECT state FROM matiamobility_ncr_rework "
            "WHERE id = %s FOR UPDATE",
            (self.id,),
        )
        self.invalidate_recordset(["state"])
        self.with_context(ncr_job_button="cancel").write(
            {"state": "cancelled"}
        )
        return True

    def _overuse_lines(self):
        """List consumption above the BOM quantity for the repaired amount.

        The BOM quantity of a row counts per BOM unit, so the expected
        changed quantity scales with the repaired quantity of the job
        and converts from the BOM line unit into the line unit. Rows
        without a BOM line (or jobs without a usable BOM) never count
        as overuse; the completeness check owns those gaps.

        :return: list of ``(line, expected_qty)`` tuples with
            ``expected_qty`` in the line unit.
        """
        self.ensure_one()
        bom = resolve_job_bom(self.env, self.product_id, self.company_id)
        if not bom or not bom.product_qty:
            return []
        job_qty_bom_uom = self.uom_id._compute_quantity(
            self.product_uom_qty, bom.product_uom_id
        )
        ratio = job_qty_bom_uom / bom.product_qty
        # Aggregate per BOM row: several lines may draw on one BOM
        # row (picked + auto), and only their total can exceed it.
        grouped = {}
        for line in self.consumption_ids:
            if not line.product_uom_qty or not line.bom_line_id:
                continue
            bom_line = line.bom_line_id.sudo()
            if not bom_line.exists():
                continue
            entered_bom_uom = line.uom_id._compute_quantity(
                line.product_uom_qty, bom_line.product_uom_id
            )
            entry = grouped.setdefault(
                bom_line.id,
                {"bom_line": bom_line, "entered": 0.0, "lines": []},
            )
            entry["entered"] += entered_bom_uom
            entry["lines"].append(line)
        overuse = []
        for entry in grouped.values():
            bom_line = entry["bom_line"]
            expected_bom_uom = bom_line.product_qty * ratio
            tolerance = max(
                1e-6,
                abs(expected_bom_uom) * 1e-9,
                bom_line.product_uom_id.rounding * 0.5,
            )
            if entry["entered"] - expected_bom_uom > tolerance:
                for line in entry["lines"]:
                    expected = bom_line.product_uom_id._compute_quantity(
                        expected_bom_uom, line.uom_id
                    )
                    overuse.append((line, expected))
        return overuse

    def _consumption_signature(self):
        """Snapshot of consumed quantities for confirmation wizards.

        :return: ``line_id:qty`` pairs joined by commas.
        """
        self.ensure_one()
        return ",".join(
            "%s:%s" % (line.id, line.product_uom_qty)
            for line in self.consumption_ids.sorted("id")
        )

    def _overuse_wizard_action(self, overuse):
        """Open the BOM overuse confirmation wizard for this job.

        :param overuse: ``(line, expected_qty)`` tuples from
            :meth:`_overuse_lines`.
        :return: ``act_window`` dict opening the wizard in a modal.
        """
        self.ensure_one()

        def _fmt_qty(value):
            return ("%f" % value).rstrip("0").rstrip(".") or "0"

        # Aggregate per BOM row in the BOM line unit: sibling lines
        # draw on one BOM row, so the entered total is what exceeds
        # it (per-unit expected values would otherwise repeat).
        totals = {}
        for line, expected in overuse:
            bom_line = line.bom_line_id.sudo()
            bom_uom = bom_line.product_uom_id or line.uom_id
            entered_bom = line.uom_id._compute_quantity(
                line.product_uom_qty, bom_uom
            )
            entry = totals.setdefault(
                bom_line.id,
                {
                    "product": line.product_id,
                    "uom": bom_uom,
                    "entered": 0.0,
                    "expected": line.uom_id._compute_quantity(
                        expected, bom_uom
                    ),
                },
            )
            entry["entered"] += entered_bom
        lines_text = "\n".join(
            self.env._(
                "%(product)s: entered %(entered)s %(uom)s, "
                "BOM quantity for the repaired amount: %(expected)s %(uom)s.",
                product=entry["product"].display_name,
                entered=_fmt_qty(entry["entered"]),
                expected=_fmt_qty(entry["expected"]),
                uom=entry["uom"].name,
            )
            for entry in totals.values()
        )
        message = self.env._(
            "Changed quantity exceeds the BOM quantity for the repaired "
            "amount. Did extra scrap or a follow-up NCR situation occur "
            "during the repair? Choose Finish Anyway only if the extra "
            "consumption really happened; otherwise cancel and correct "
            "the quantities.\n\n%(lines)s",
            lines=lines_text,
        )
        wizard = self.env["matiamobility.ncr.rework.overuse.wizard"].create(
            {
                "job_id": self.id,
                "message": message,
                "snapshot": self._consumption_signature(),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.ncr.rework.overuse.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

    def _nomaterial_wizard_action(self):
        """Open the no-material confirmation wizard for this job.

        :return: ``act_window`` dict opening the wizard in a modal.
        """
        self.ensure_one()
        message = self.env._(
            "No part was changed: every changed quantity is 0. Did you "
            "forget to enter the consumed parts? Choose Finish Anyway "
            "only if the repair really used no material; otherwise "
            "cancel and enter the quantities."
        )
        wizard = self.env[
            "matiamobility.ncr.rework.nomaterial.wizard"
        ].create(
            {
                "job_id": self.id,
                "message": message,
                "snapshot": self._consumption_signature(),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.ncr.rework.nomaterial.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

    def _check_consumption_stock(self, skip_done_moves=False):
        """Verify every consumed part is available in its source.

        Zero-quantity rows need no stock and are skipped. A picked
        source is checked at that shelf; without one, the NCR
        warehouse stock (and its child locations) must cover the
        quantity in total.

        :param skip_done_moves: inside the done-write gate, lines
            whose move already executed consumed their stock in this
            same transaction; re-checking them would double-count.
        :raises UserError: listing the first short part.
        """
        quant_model = self.env["stock.quant"]
        # Auto (source-less) siblings for one product draw on the
        # whole warehouse scope pool: aggregate before comparing.
        auto_needed = {}
        for line in self.consumption_ids:
            if not line.product_uom_qty or line.source_location_id:
                continue
            if skip_done_moves and line.move_id.state == "done":
                continue
            auto_needed[line.product_id.id] = auto_needed.get(
                line.product_id.id, 0.0
            ) + line.uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id
            )
        auto_available = {}
        # Picked siblings for one shelf/lot draw on one pool:
        # aggregate their need (product unit) before comparing.
        picked_needed = {}
        for line in self.consumption_ids:
            if not line.product_uom_qty or not line.source_location_id:
                continue
            if skip_done_moves and line.move_id.state == "done":
                continue
            key = (
                line.product_id.id,
                line.source_location_id.id,
                line.lot_id.id or False,
            )
            picked_needed[key] = picked_needed.get(key, 0.0) + (
                line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                )
            )
        for line in self.consumption_ids:
            if not line.product_uom_qty:
                continue
            if skip_done_moves and line.move_id.state == "done":
                continue
            if not line.source_location_id:
                pid = line.product_id.id
                if pid not in auto_available:
                    scope_ids = stock_spare_location_ids(
                        self.env, self.ncr_id.warehouse_id
                    )
                    auto_available[pid] = sum(
                        quant.quantity - quant.reserved_quantity
                        for quant in quant_model.sudo().search(
                            [
                                ("product_id", "=", pid),
                                ("location_id", "child_of", scope_ids),
                                ("quantity", ">", 0),
                            ]
                        )
                    )
                if auto_needed.get(pid, 0.0) > auto_available[pid]:
                    raise UserError(
                        self.env._(
                            "Only %(avail)s available for %(product)s in "
                            "%(loc)s; %(needed)s requested across %(job)s rows.",
                            avail=auto_available[pid],
                            product=line.product_id.display_name,
                            loc=self.ncr_id.warehouse_id.lot_stock_id.display_name,
                            needed=auto_needed[pid],
                            job=self.name,
                        )
                    )
                plan_auto_consumption(self.env, line.job_id, line)
                continue
            if line.source_location_id.id not in stock_spare_location_ids(
                self.env, self.ncr_id.warehouse_id
            ):
                # A hand-written source outside the NCR warehouse
                # scope (other warehouse/customer/subcontract shelf)
                # never stood behind the pick wizard's promise.
                raise UserError(
                    self.env._(
                        "Source of %(product)s must be inside "
                        "warehouse %(wh)s; pick the stock again for "
                        "%(job)s.",
                        product=line.product_id.display_name,
                        wh=self.ncr_id.warehouse_id.display_name,
                        job=self.name,
                    )
                )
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
            needed = picked_needed.get(
                (
                    line.product_id.id,
                    line.source_location_id.id,
                    line.lot_id.id or False,
                ),
                line.uom_id._compute_quantity(
                    line.product_uom_qty, line.product_id.uom_id
                ),
            )
            if available < needed:
                raise UserError(
                    self.env._(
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
                self.env._(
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
                "defect_description": self.env._(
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
        help="Expected quantity of the component for this repair job "
        "(BOM row scaled by the repaired amount).",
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
    job_is_open = fields.Boolean(
        string="Job Is Open",
        compute="_compute_job_is_open",
        store=False,
        help="Whether the parent repair job is still open; the stock "
        "picker button hides on finished jobs.",
    )
    x_other_operator = fields.Boolean(
        string="Assigned to Another Operator",
        compute="_compute_x_other_operator",
        store=False,
        help="Whether the job is assigned to another technician; "
        "execution controls hide for anyone else.",
    )
    selected_source = fields.Char(
        string="Selected Source",
        compute="_compute_selected_source",
        store=False,
        help="Picked source location, with the lot or serial appended "
        "after a dash when one is picked.",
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
        # pylint: disable-next=prefer-env-translation
        _("Line quantity cannot be negative."),
    )
    _removed_qty_positive = models.Constraint(
        "CHECK(removed_product_id IS NULL "
        "OR COALESCE(removed_product_uom_qty, 0) > 0)",
        # pylint: disable-next=prefer-env-translation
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

    def action_open_stock_picker(self):
        """Open the free-stock picker for this consumed part.

        The wizard lists the component's free stock rows (source
        location, lot, free quantity) in the NCR warehouse scope;
        picking one writes source and lot back to this line.

        :return: ``act_window`` dict opening the picker in a modal.
        """
        self.ensure_one()
        self._check_job_open()
        wizard = self.env["matiamobility.ncr.rework.pick.wizard"].create(
            {"line_id": self.id}
        )
        if not wizard.line_ids:
            raise UserError(
                self.env._(
                    "No free stock is available for %(product)s in "
                    "%(wh)s; order stock or finish without this part.",
                    product=self.product_id.display_name,
                    wh=self.job_id.ncr_id.warehouse_id.display_name,
                )
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "matiamobility.ncr.rework.pick.wizard",
            "view_mode": "form",
            "res_id": wizard.id,
            "target": "new",
        }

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

    @api.depends("source_location_id", "lot_id", "product_uom_qty")
    def _compute_selected_source(self):
        """Render the picked source with its lot in one display value.

        :return: None (writes computed fields).
        """
        for line in self:
            location_name = (
                line.source_location_id.complete_name
                if line.source_location_id
                else ""
            )
            lot_name = line.lot_id.name if line.lot_id else ""
            if location_name and lot_name:
                line.selected_source = "%s - %s" % (location_name, lot_name)
            elif location_name or lot_name:
                line.selected_source = location_name or lot_name
            elif line.product_uom_qty:
                # Nothing picked: finish consumes automatically from
                # the warehouse scope - say so instead of showing blank.
                line.selected_source = self.env._("Auto — warehouse")
            else:
                line.selected_source = False

    @api.depends("job_id.state")
    def _compute_job_is_open(self):
        """Flag lines whose parent job can still be edited.

        :return: None (writes computed fields).
        """
        for line in self:
            line.job_is_open = line.job_id.state in ("open", "in_progress")

    @api.depends("job_id.operator_id", "job_id.state")
    def _compute_x_other_operator(self):
        """Flag lines whose job belongs to another technician.

        :return: None (writes computed fields).
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for line in self:
            operator = line.job_id.operator_id
            line.x_other_operator = bool(
                operator
                and operator.id != self.env.user.id
                and not manager_or_admin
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

    @api.depends(
        "bom_line_id",
        "bom_line_id.product_qty",
        "bom_line_id.product_uom_id",
        "bom_line_id.bom_id.product_qty",
        "bom_line_id.bom_id.product_uom_id",
        "job_id.product_uom_qty",
        "job_id.uom_id",
        "uom_id",
    )
    def _compute_bom_qty(self):
        """Show the expected quantity for this repair job.

        The BOM row quantity scaled by the repaired amount (the same
        expectation the overuse confirmation judges against), in the
        line unit. ``bom_line_id`` may point at another company's row
        (TR BOM used from a US job); a plain related field would read
        it as the user and hit the global multi-company rule. Sudo
        keeps it structure metadata.

        :return: None (writes computed fields).
        """
        for line in self:
            sudo_line = (
                line.bom_line_id.sudo() if line.bom_line_id else False
            )
            if not sudo_line:
                line.bom_qty = 0.0
                continue
            job = line.job_id
            bom = sudo_line.bom_id.sudo()
            if not job or not bom or not bom.product_qty:
                fallback = sudo_line.product_qty
                if sudo_line.product_uom_id != line.uom_id:
                    fallback = (
                        sudo_line.product_uom_id._compute_quantity(
                            fallback, line.uom_id
                        )
                    )
                line.bom_qty = fallback
                continue
            job_qty_bom_uom = job.uom_id._compute_quantity(
                job.product_uom_qty, bom.product_uom_id
            )
            expected = sudo_line.product_qty * (
                job_qty_bom_uom / bom.product_qty
            )
            if sudo_line.product_uom_id != line.uom_id:
                expected = sudo_line.product_uom_id._compute_quantity(
                    expected, line.uom_id
                )
            line.bom_qty = expected

    def _check_job_open(self):
        """Ensure the parent job is still editable by this user.

        :raises UserError: when the job is finished or foreign.
        """
        manager_or_admin = self.env.user._is_ncr_manager_or_admin()
        for line in self:
            if line.job_id.state not in ("open", "in_progress"):
                raise UserError(
                    self.env._(
                        "Lines of finished %s cannot change.",
                        line.job_id.name,
                    )
                )
            if (
                not manager_or_admin
                and line.job_id.operator_id != self.env.user
                and not (
                    line.job_id.state == "open"
                    and not line.job_id.operator_id
                )
            ):
                # Unassigned open job: editing its lines is the
                # self-claim the job write already allows (Start
                # assigns the starter as technician).
                raise UserError(
                    self.env._(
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

    @staticmethod
    def _clear_zero_qty_data(vals):
        """Drop source, lot and removed-part data when quantity is zero.

        A zero changed quantity consumes nothing, so a picked source,
        a consumed lot and the removed-part decision must not linger:
        they would only fail the finish completeness check (or worse,
        silently imply a consumption that never happens).

        :param vals: values being written/created (mutated in place).
        :return: the same dict, cleared when quantity is explicitly 0.
        """
        if "product_uom_qty" in vals and not vals.get("product_uom_qty"):
            vals.update(
                {
                    "source_location_id": False,
                    "lot_id": False,
                    "removed_mode": False,
                    "removed_product_id": False,
                    "removed_product_uom_qty": 0.0,
                    "removed_uom_id": False,
                    "removed_lot_id": False,
                }
            )
        return vals

    @api.onchange("product_uom_qty")
    def _onchange_product_uom_qty(self):
        """Clear source, lot and decision the moment quantity hits zero.

        :return: None (updates the client record via onchange).
        """
        if not self.product_uom_qty:
            self.source_location_id = False
            self.lot_id = False
            self.removed_mode = False
            self.removed_product_id = False
            self.removed_product_uom_qty = 0.0
            self.removed_uom_id = False
            self.removed_lot_id = False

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
        # Serialize against finish/start/cancel (same lock as write).
        job_ids = sorted(
            {vals["job_id"] for vals in vals_list if vals.get("job_id")}
        )
        if job_ids:
            placeholders = ", ".join(["%s"] * len(job_ids))
            self.env.cr.execute(
                "SELECT id FROM matiamobility_ncr_rework "
                "WHERE id IN (%s) ORDER BY id FOR UPDATE" % placeholders,
                job_ids,
            )
            self.env["matiamobility.ncr.rework"].browse(
                job_ids
            ).invalidate_recordset(["state"])
        if any(
            vals.get("move_id") or vals.get("child_ncr_id")
            for vals in vals_list
        ):
            # Mirror of the write guard: execution stamps are only
            # ever set by the finish execution itself.
            raise UserError(
                self.env._(
                    "Execution stamps are set automatically when the "
                    "job finishes; they cannot be set by hand."
                )
            )
        for vals in vals_list:
            self._clear_zero_qty_data(vals)
            job = self.env["matiamobility.ncr.rework"].browse(
                vals.get("job_id")
            )
            if not job.exists() or job.state not in ("open", "in_progress"):
                raise UserError(
                    self.env._(
                        "Repair lines can only be added to an open job."
                    )
                )
            if (
                job.operator_id
                and job.operator_id != self.env.user
                and not self.env.user._is_ncr_manager_or_admin()
            ):
                raise UserError(
                    self.env._(
                        "Only the technician or a manager can change lines "
                        "of %s.",
                        job.name,
                    )
                )
            if not vals.get("bom_line_id"):
                if not vals.get("product_id"):
                    raise UserError(
                        self.env._(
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
                        self.env._(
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
        # Serialize against finish/start/cancel: lock the job row(s)
        # first, then _check_job_open re-reads fresh state.
        job_ids = sorted(set(self.mapped("job_id").ids))
        if job_ids:
            placeholders = ", ".join(["%s"] * len(job_ids))
            self.env.cr.execute(
                "SELECT id FROM matiamobility_ncr_rework "
                "WHERE id IN (%s) ORDER BY id FOR UPDATE" % placeholders,
                job_ids,
            )
            self.mapped("job_id").invalidate_recordset(["state"])
        if set(vals) & {"move_id", "child_ncr_id"} and not self.env.context.get(
            "ncr_rework_execute"
        ):
            # Execution stamps are system-written during finish only;
            # hand-stamping a foreign done move or any NCR would fake
            # consumption / follow-up existence at the finish gate.
            raise UserError(
                self.env._(
                    "Execution stamps are set automatically when the "
                    "job finishes; they cannot be set by hand."
                )
            )
        self._check_job_open()
        vals = self._clear_zero_qty_data(dict(vals))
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
                self.env._(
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
                self.env._("Lines of a finished job cannot be deleted.")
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
                    self.env._(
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
            if (
                tracking in ("lot", "serial")
                and not line.lot_id
                and line.source_location_id
            ):
                raise ValidationError(
                    self.env._(
                        "Lot/serial is required for tracked product %(product)s.",
                        product=line.product_id.display_name,
                    )
                )
            if tracking == "serial" and line.product_uom_qty != 1:
                raise ValidationError(
                    self.env._(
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
                self.env._(
                    "BOM line is required for every consumed part of "
                    "%(job)s: pick the BOM row being consumed.",
                    job=self.job_id.name,
                )
            )
        if not self.product_id:
            raise UserError(
                self.env._(
                    "Product is required for every consumed part of %(job)s: "
                    "pick the consumed component.",
                    job=self.job_id.name,
                )
            )
        if not self.uom_id:
            raise UserError(
                self.env._(
                    "Unit is required for every consumed part of %(job)s: "
                    "it follows the product automatically.",
                    job=self.job_id.name,
                )
            )
        assert_job_bom_line(self.env, self.job_id, self.bom_line_id)
        assert_job_bom_product(self.env, self.job_id, self.product_id)
        if self.product_uom_qty < 0:
            raise UserError(
                self.env._(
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
                    self.env._(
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
                self.env._(
                    "Set how the removed part of %s is handled (scrap "
                    "or follow-up NCR).",
                    self.job_id.name,
                )
            )
        if self.removed_product_id:
            if not self.removed_mode:
                raise UserError(
                    self.env._(
                        "Set how the removed part of %s is handled (scrap "
                        "or follow-up NCR).",
                        self.job_id.name,
                    )
                )
            if not self.removed_uom_id or not (
                self.removed_product_uom_qty > 0
            ):
                raise UserError(
                    self.env._(
                        "Removed quantity and unit are required for the "
                        "removed part of %(job)s: enter how much was taken out.",
                        job=self.job_id.name,
                    )
                )
        # The removed part itself is derived at finish from the
        # consumed row and the repaired unit (same product, quantity,
        # and unit; the repaired lot), so no removed-part entry is
        # needed here.

    def _derive_removed_part(self, lot_id=None):
        """Fill the removed part from the consumed row and the job.

        The swap is 1:1 by definition: the removed part is the
        consumed component in the consumed quantity and unit; its
        lot is the lot it was consumed from (picked lot, or the
        single auto allocation lot passed by the executor), never
        the repaired product's lot. Runs at finish, so the follow-up
        NCR and the history carry the right values without typing.

        :param lot_id: consumed component lot id when known.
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
                "removed_lot_id": lot_id
                if lot_id is not None
                else (self.lot_id.id or False),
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
        # Internal execution stamps (move_id, child_ncr_id) are written
        # under this context; user writes of those fields are rejected
        # by the line write guard.
        self = self.with_context(ncr_rework_execute=True)
        if not self.product_uom_qty:
            return False
        if self.move_id.exists() and self.move_id.state == "done":
            return self.move_id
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
        allocation_lots = {lot_id for _loc, lot_id, _qty in allocations}
        self._derive_removed_part(
            allocation_lots.pop()
            if len(allocation_lots) == 1
            else (self.lot_id.id or False)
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
