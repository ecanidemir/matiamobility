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

import html

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..ncr_stock import is_trusted_migration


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
    in Odoo 19), so the line products are the consumable set.

    :param bom: ``mrp.bom`` record (may be empty).
    :return: ``product.product`` recordset (possibly empty).
    """
    return bom.bom_line_ids.product_id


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
        "material when at least one consumed part is recorded, without "
        "material otherwise.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        readonly=True,
        help="Repaired product (or removed part).",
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
    bom_lines_html = fields.Html(
        string="BOM Lines",
        compute="_compute_rework_bom",
        compute_sudo=True,
        store=False,
        readonly=True,
        help="First-level components of the bill of materials above "
        "(reference only; consumed quantities are entered by hand).",
    )
    bom_product_ids = fields.Many2many(
        string="BOM Products",
        comodel_name="product.product",
        compute="_compute_rework_bom",
        store=False,
        help="Products allowed as consumed parts: the first-level "
        "components of the bill of materials above.",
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
        BOM of another company is used (shared structures). Only plain
        values reach the view (name text + an escaped component table),
        so company-scoped record rules on ``mrp.bom``/``mrp.bom.line``
        cannot block the form; the product set stays a real recordset
        (``product.product`` carries no record rule). Quantities stay
        hand-entered and stock always leaves the job company.

        :return: None (writes computed fields).
        """
        for job in self:
            bom = resolve_job_bom(self.env, job.product_id, job.company_id)
            job.bom_product_ids = bom_allowed_products(bom)
            if not bom:
                job.bom_name = False
                job.bom_lines_html = False
                continue
            company = bom.company_id
            job.bom_name = (
                "%s (%s)" % (bom.display_name, company.display_name)
                if company
                else bom.display_name
            )
            job.bom_lines_html = self._render_bom_lines_html(bom)

    @staticmethod
    def _render_bom_lines_html(bom):
        """Render first-level BOM components as an escaped HTML table.

        Every user-controlled value (code, name, unit) is escaped up
        front; the table skeleton is static. ``Html`` fields sanitize
        on top, so a hostile product name cannot inject markup.

        :param bom: ``mrp.bom`` record.
        :return: HTML table string.
        """
        rows = []
        for line in bom.bom_line_ids:
            product = line.product_id
            rows.append(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (
                    html.escape(product.default_code or "", quote=False),
                    html.escape(product.display_name or "", quote=False),
                    "%g" % line.product_qty,
                    html.escape(
                        line.product_uom_id.display_name or "",
                        quote=False,
                    ),
                )
            )
        return (
            '<table class="table table-sm"><thead><tr>'
            "<th>%s</th><th>%s</th><th>%s</th><th>%s</th>"
            "</tr></thead><tbody>%s</tbody></table>"
            % (
                _("Code"),
                _("Component"),
                _("Quantity"),
                _("Unit"),
                "".join(rows),
            )
        )

    @api.depends("consumption_ids")
    def _compute_rework_type(self):
        """Derive the type from the consumed parts (no manual selection).

        A job is material rework as soon as at least one consumed part
        is recorded, without material otherwise.

        :return: None (writes computed field).
        """
        for job in self:
            job.rework_type = (
                "material" if job.consumption_ids else "no_material"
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
        if not self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
        ):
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
        manager = self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
        )
        target = vals.get("state")
        for job in self:
            if job.state in ("done", "cancelled"):
                if set(vals) == {"active"} and manager:
                    continue
                raise UserError(
                    _(
                        "Finished %(job)s cannot change.",
                        job=job.name,
                    )
                )
            if not manager and job.operator_id != self.env.user:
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

        The finish button checks manpower, consumption, stock, and
        follow-ups before writing ``done``; this gate repeats the same
        checks on the stored record, so a forged ``finish`` context
        over RPC cannot close a half-ready job. Execution itself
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
        if not self.consumption_ids:
            return
        for line in self.consumption_ids:
            line._check_complete()
        self._check_consumption_stock()
        for line in self.consumption_ids:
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
        """Validate, execute consumption, open follow-up NCRs, and finish.

        :return: True.
        :raises UserError: on missing data or insufficient stock.
        """
        self.ensure_one()
        if self.state == "open":
            raise UserError(
                _("Start %s before finishing it.", self.name)
            )
        self._check_manpower()
        for line in self.consumption_ids:
            line._check_complete()
        self._check_consumption_stock()
        for line in self.consumption_ids:
            line._execute()
        self.with_context(ncr_job_button="finish").write({"state": "done"})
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

    def action_open_consume(self):
        """Open the guided consumed-part entry wizard.

        Only open jobs accept new lines; only the technician or a
        manager may add them (same rule as the inline list).

        :return: wizard window action.
        :raises UserError: when the job is finished or the user may not
            add lines to it.
        """
        self.ensure_one()
        if self.state not in ("open", "in_progress"):
            raise UserError(
                _("Consumed parts can only be added to an open job.")
            )
        if not self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
        ) and self.operator_id != self.env.user:
            raise UserError(
                _(
                    "Only the technician or a manager can change lines "
                    "of %s.",
                    self.name,
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("Add Consumed Part"),
            "res_model": "matiamobility.ncr.rework.consume.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_job_id": self.id},
        }

    def _check_consumption_stock(self):
        """Verify every consumed part is available in its source.

        :raises UserError: listing the first short part.
        """
        quant_model = self.env["stock.quant"]
        for line in self.consumption_ids:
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

        :param line: the consumption line holding the removed part.
        :return: created ``matiamobility.ncr`` record.
        """
        self.ensure_one()
        parent = self.ncr_id
        return self.env["matiamobility.ncr"].with_context(ncr_part=True).create(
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
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        check_company=True,
        help="New component taken from stock.",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
        help="Consumed quantity in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        required=True,
    )
    lot_id = fields.Many2one(
        string="Lot/Serial",
        comodel_name="stock.lot",
        domain="[('product_id', '=', product_id)]",
        check_company=True,
        help="Required for lot/serial tracked components.",
    )
    source_location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        required=True,
        help="Stock is taken from here into production.",
    )
    move_id = fields.Many2one(
        string="Consumption Move",
        comodel_name="stock.move",
        readonly=True,
        help="Stock move executed when the job finished.",
    )
    removed_mode = fields.Selection(
        string="Removed Part",
        selection=[
            ("scrap", "Scrap"),
            ("ncr", "Open Follow-up NCR"),
        ],
        help="What happens to the defective part this component replaces: "
        "scrap it (documentary, no stock move), or open a follow-up NCR "
        "for it (no separate stock; tracked inside the parent unit).",
    )
    removed_product_id = fields.Many2one(
        string="Removed Product",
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
        string="Removed Lot/Serial",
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
        "CHECK(product_uom_qty > 0)",
        _("Line quantity must be positive."),
    )
    _removed_qty_positive = models.Constraint(
        "CHECK(removed_product_id IS NULL "
        "OR COALESCE(removed_product_uom_qty, 0) > 0)",
        _("Removed quantity must be positive."),
    )

    def _check_job_open(self):
        """Ensure the parent job is still editable by this user.

        :raises UserError: when the job is finished or foreign.
        """
        manager = self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
        )
        for line in self:
            if line.job_id.state not in ("open", "in_progress"):
                raise UserError(
                    _(
                        "Lines of finished %s cannot change.",
                        line.job_id.name,
                    )
                )
            if (
                not manager
                and line.job_id.operator_id != self.env.user
            ):
                raise UserError(
                    _(
                        "Only the technician or a manager can change lines "
                        "of %s.",
                        line.job_id.name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        """Block lines on finished or foreign jobs, and off-BOM products.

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
            product = self.env["product.product"].browse(
                vals.get("product_id")
            )
            assert_job_bom_product(self.env, job, product)
        records = super().create(vals_list)
        records._check_job_open()
        return records

    def write(self, vals):
        """Block edits on finished jobs, and off-BOM products.

        :param vals: values to write.
        :return: True.
        """
        if is_trusted_migration(self.env):
            return super().write(vals)
        self._check_job_open()
        if "product_id" in vals or "job_id" in vals:
            Jobs = self.env["matiamobility.ncr.rework"]
            Products = self.env["product.product"]
            for line in self:
                job = Jobs.browse(vals.get("job_id", line.job_id.id))
                product = Products.browse(
                    vals.get("product_id", line.product_id.id)
                )
                if job.exists() and product.exists():
                    assert_job_bom_product(self.env, job, product)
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

        :raises ValidationError: when a tracked component lacks a lot, or a
            serial quantity differs from one.
        """
        for line in self:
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

        :raises UserError: on the first gap.
        """
        self.ensure_one()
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
        if not (self.product_uom_qty > 0):
            raise UserError(
                _(
                    "Quantity must be positive for every consumed part of "
                    "%(job)s: enter the consumed amount.",
                    job=self.job_id.name,
                )
            )
        if not self.source_location_id:
            raise UserError(
                _(
                    "Set the source location of every consumed part of %s.",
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
        elif self.removed_mode:
            raise UserError(
                _(
                    "Set the removed product of %s first.",
                    self.job_id.name,
                )
            )

    def _execute(self):
        """Create and complete the consumption move (stock to production).

        If the line carries a removed part with a follow-up NCR decision,
        the child NCR is opened as well (stock-free, tracked inside the
        parent unit).

        :return: created stock.move.
        """
        self.ensure_one()
        dest = self.job_id._production_location()
        move = self.env["stock.move"].create(
            {
                "product_id": self.product_id.id,
                "product_uom_qty": self.product_uom_qty,
                "quantity": self.product_uom_qty,
                "product_uom": self.uom_id.id,
                # Same guard as NCR segregation moves: never inherit a
                # default_picking_id from the caller context.
                "picking_id": False,
                "location_id": self.source_location_id.id,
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
                            "quantity": self.product_uom_qty,
                            "location_id": self.source_location_id.id,
                            "location_dest_id": dest.id,
                            "lot_id": self.lot_id.id or False,
                        },
                    )
                ],
            }
        )
        move._action_done()
        self.move_id = move.id
        if self.removed_mode == "ncr" and not self.child_ncr_id:
            self.child_ncr_id = self.job_id._open_part_ncr(self).id
        return move
