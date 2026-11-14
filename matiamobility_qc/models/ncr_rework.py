# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Rework jobs: the work record of a rework disposition (ISO 13485 §8.3.4).

One job per reworked batch (and per round). Without-material rework
(polish, repaint, re-weld, drilling) moves no stock; with-material
rework consumes replacement components from stock (executed when the
job finishes). Removed defective parts are recorded per job: disposed
(scrap, documentary — the part was never separate stock) or re-reworked
(a sub-job under the same NCR, fully traceable). The Quality Rework
list shows every job; the NCR closes only after all its jobs are done
and the re-verification passes.
"""

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class NcrRework(models.Model):
    """One rework execution for a single batch (and round)."""

    _name = "matiamobility.ncr.rework"
    _description = "NCR Rework Job"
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
        help="NCR this job reworks.",
    )
    ncr_line_id = fields.Many2one(
        string="Source NCR Batch",
        comodel_name="matiamobility.ncr.line",
        readonly=True,
        ondelete="restrict",
        help="Reworked batch (empty for part-level sub-jobs).",
    )
    parent_job_id = fields.Many2one(
        string="Parent Job",
        comodel_name="matiamobility.ncr.rework",
        readonly=True,
        ondelete="restrict",
        help="Job this part was removed in (part-level sub-jobs).",
    )
    child_job_ids = fields.One2many(
        string="Sub-Jobs",
        comodel_name="matiamobility.ncr.rework",
        inverse_name="parent_job_id",
        help="Part-level rework jobs opened from removed parts.",
    )
    removed_id = fields.Many2one(
        string="Removed Part",
        comodel_name="matiamobility.ncr.rework.removed",
        readonly=True,
        ondelete="restrict",
        help="Removed-part line this sub-job repairs.",
    )
    round = fields.Integer(
        string="Round",
        default=1,
        readonly=True,
        help="Rework round this job belongs to.",
    )
    company_id = fields.Many2one(
        string="Company",
        comodel_name="res.company",
        related="ncr_id.company_id",
        store=True,
        readonly=True,
    )
    rework_type = fields.Selection(
        string="Rework Type",
        selection=[
            ("no_material", "Without Material (No Stock Move)"),
            ("material", "With Material (Consumes Stock)"),
        ],
        required=True,
        help="Without material: polish, repaint, re-weld, drilling — no "
        "stock movement. With material: replace defective components "
        "with new ones from stock.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        required=True,
        readonly=True,
        help="Reworked product (or removed part for sub-jobs).",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        readonly=True,
        digits="Product Unit",
        help="Quantity being reworked.",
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
        help="Lot or serial being reworked, if tracked.",
    )
    operator_id = fields.Many2one(
        string="Technician",
        comodel_name="res.users",
        help="Technician doing the rework. Defaults to who starts the job.",
    )
    labor_hours = fields.Float(
        string="Labor Hours",
        digits="Product Unit",
        help="Hands-on rework time in hours.",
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
        help="What was done, and the outcome (mandatory when finishing).",
    )
    consumption_ids = fields.One2many(
        string="Consumed Parts",
        comodel_name="matiamobility.ncr.rework.line",
        inverse_name="job_id",
        help="New components taken from stock (material rework).",
    )
    removed_ids = fields.One2many(
        string="Removed Parts",
        comodel_name="matiamobility.ncr.rework.removed",
        inverse_name="job_id",
        help="Defective parts taken out: disposed or re-reworked.",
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
            "removed_id",
            "round",
        }
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Create jobs only for decided rework NCRs (or their sub-jobs).

        Jobs are born from the decision, the round button, or a removed
        part — never by hand.

        :param vals_list: list of value dicts.
        :raises UserError: when the parent NCR is not a decided rework.
        :return: created recordset.
        """
        if self.env.context.get("ncr_migration"):
            return super().create(vals_list)
        manager = self.env.user.has_group(
            "matiamobility_qc.group_ncr_manager"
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
                        "Rework jobs can only be created for a decided "
                        "rework NCR."
                    )
                )
            if not manager:
                parent_job = self.env[
                    "matiamobility.ncr.rework"
                ].browse(vals.get("parent_job_id"))
                if (
                    not parent_job.exists()
                    or parent_job.operator_id != self.env.user
                ):
                    raise UserError(
                        _(
                            "Only the NCR Manager group can create rework jobs "
                            "(they are created by the decision)."
                        )
                    )
        return super().create(vals_list)

    def write(self, vals):
        """Enforce job rights, state machine, and start-locks.

        :param vals: values to write.
        :raises UserError: on illegal transition, locked edit, or
            insufficient rights.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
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
                if (
                    self.env.context.get("ncr_job_button")
                    not in ("start", "finish", "cancel")
                ):
                    raise UserError(
                        _(
                            "Status of %(job)s can only be set by its button.",
                            job=job.name,
                        )
                    )
            elif job.state != "open" and (
                set(vals) & self._LOCKED_AFTER_START
                or (
                    "rework_type" in vals
                    and not job.parent_job_id
                )
            ):
                raise UserError(
                    _(
                        "Scope of %(job)s is locked after starting; only "
                        "execution details can change.",
                        job=job.name,
                    )
                )
        return super().write(vals)

    def _check_manpower(self):
        """Ensure technician and work result are recorded.

        :raises UserError: when either is missing.
        """
        self.ensure_one()
        if not self.operator_id:
            raise UserError(
                _("Set the technician of %s first.", self.name)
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
        """Validate, execute consumption, spawn part sub-jobs, and finish.

        :return: True.
        :raises UserError: on missing data or insufficient stock.
        """
        self.ensure_one()
        if self.state == "open":
            raise UserError(
                _("Start %s before finishing it.", self.name)
            )
        self._check_manpower()
        if self.rework_type == "material":
            if not self.consumption_ids:
                raise UserError(
                    _(
                        "Material rework %s needs at least one consumed "
                        "part (or change the type).",
                        self.name,
                    )
                )
            for line in self.consumption_ids:
                line._check_complete()
            self._check_consumption_stock()
        elif self.consumption_ids:
            raise UserError(
                _(
                    "Without-material job %s cannot consume parts "
                    "(change the type or remove them).",
                    self.name,
                )
            )
        for removed in self.removed_ids:
            removed._check_complete()
        for line in self.consumption_ids:
            line._execute()
        for removed in self.removed_ids:
            removed._execute()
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


class NcrReworkLine(models.Model):
    """One component consumed from stock by a material rework."""

    _name = "matiamobility.ncr.rework.line"
    _description = "NCR Rework Consumed Part"
    _order = "id"

    job_id = fields.Many2one(
        string="Rework Job",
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
        default=lambda self: self._default_source_location(),
        help="Stock is taken from here into production.",
    )
    move_id = fields.Many2one(
        string="Consumption Move",
        comodel_name="stock.move",
        readonly=True,
        help="Stock move executed when the job finished.",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        _("Line quantity must be positive."),
    )

    @api.model
    def _default_source_location(self):
        """Default to the company's main stock location.

        :return: stock.location record (may be empty).
        """
        warehouse = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        return warehouse.lot_stock_id if warehouse else False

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
        """Block lines on finished or foreign jobs.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        if self.env.context.get("ncr_migration"):
            return super().create(vals_list)
        for vals in vals_list:
            job = self.env["matiamobility.ncr.rework"].browse(
                vals.get("job_id")
            )
            if not job.exists() or job.state not in ("open", "in_progress"):
                raise UserError(
                    _(
                        "Rework lines can only be added to an open job."
                    )
                )
        records = super().create(vals_list)
        records._check_job_open()
        return records

    def write(self, vals):
        """Block edits on finished jobs.

        :param vals: values to write.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
            return super().write(vals)
        self._check_job_open()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_job_live(self):
        """Block deletion from finished jobs.

        :raises UserError: when the parent job is not open.
        """
        if self.env.context.get("ncr_migration"):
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
        if not self.product_id or not self.uom_id or not (
            self.product_uom_qty > 0
        ):
            raise UserError(
                _(
                    "Complete every consumed part of %s first.",
                    self.job_id.name,
                )
            )
        if not self.source_location_id:
            raise UserError(
                _(
                    "Set the source location of every consumed part of %s.",
                    self.job_id.name,
                )
            )

    def _execute(self):
        """Create and complete the consumption move (stock to production).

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
        return move


class NcrReworkRemoved(models.Model):
    """One defective part taken out during a rework.

    Scrap is documentary (the part was never separate stock — its value
    sat inside the reworked unit). Part rework opens a sub-job under the
    same NCR, keeping the whole chain traceable.
    """

    _name = "matiamobility.ncr.rework.removed"
    _description = "NCR Rework Removed Part"
    _order = "id"

    job_id = fields.Many2one(
        string="Rework Job",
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
        help="Defective part taken out of the reworked unit.",
    )
    product_uom_qty = fields.Float(
        string="Quantity",
        required=True,
        digits="Product Unit",
        help="Removed quantity in the line unit.",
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
        help="Lot or serial of the removed part, if known.",
    )
    disposition = fields.Selection(
        string="Part Disposition",
        selection=[
            ("scrap", "Scrap"),
            ("part_rework", "Part Rework"),
        ],
        help="Scrap: dispose physically (documentary, no stock move — "
        "the part was never separate stock). Part Rework: open a "
        "sub-job under the same NCR.",
    )
    note = fields.Char(
        string="Part Note",
        help="Where the removed part is stored, or why it was removed.",
    )
    sub_job_id = fields.Many2one(
        string="Sub-Job",
        comodel_name="matiamobility.ncr.rework",
        readonly=True,
        help="Part-level rework job opened from this line.",
    )

    _qty_positive = models.Constraint(
        "CHECK(product_uom_qty > 0)",
        _("Line quantity must be positive."),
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
        """Block lines on finished jobs.

        :param vals_list: list of value dicts.
        :return: created recordset.
        """
        if self.env.context.get("ncr_migration"):
            return super().create(vals_list)
        records = super().create(vals_list)
        records._check_job_open()
        return records

    def write(self, vals):
        """Block edits on finished jobs.

        :param vals: values to write.
        :return: True.
        """
        if self.env.context.get("ncr_migration"):
            return super().write(vals)
        self._check_job_open()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_job_live(self):
        """Block deletion from finished jobs.

        :raises UserError: when the parent job is not open.
        """
        if self.env.context.get("ncr_migration"):
            return
        if any(line.job_id.state not in ("open", "in_progress") for line in self):
            raise UserError(
                _("Lines of a finished job cannot be deleted.")
            )

    def _check_complete(self):
        """Ensure product, quantity, and disposition are set.

        :raises UserError: on the first gap.
        """
        self.ensure_one()
        if not self.product_id or not self.uom_id or not (
            self.product_uom_qty > 0
        ):
            raise UserError(
                _(
                    "Complete every removed part of %s first.",
                    self.job_id.name,
                )
            )
        if not self.disposition:
            raise UserError(
                _(
                    "Set the disposition of every removed part of %s "
                    "(scrap or part rework).",
                    self.job_id.name,
                )
            )

    def _execute(self):
        """Execute the part disposition at job finish.

        Scrap is documentary only; part rework opens a sub-job.

        :return: sub-job record or empty recordset.
        """
        self.ensure_one()
        if self.disposition == "part_rework" and (
            not self.sub_job_id or self.sub_job_id.state == "cancelled"
        ):
            job = self.job_id
            base = "%s-P" % job.name
            index = len(job.child_job_ids) + 1
            name = "%s%d" % (base, index)
            while self.env["matiamobility.ncr.rework"].search(
                [("name", "=", name)], limit=1
            ):
                index += 1
                name = "%s%d" % (base, index)
            self.sub_job_id = self.env[
                "matiamobility.ncr.rework"
            ].create(
                {
                    "name": name,
                    "ncr_id": job.ncr_id.id,
                    "parent_job_id": job.id,
                    "removed_id": self.id,
                    "round": job.round,
                    "rework_type": "no_material",
                    "product_id": self.product_id.id,
                    "product_uom_qty": self.product_uom_qty,
                    "uom_id": self.uom_id.id,
                    "lot_id": self.lot_id.id or False,
                }
            ).id
            return self.sub_job_id
        return self.env["matiamobility.ncr.rework"]
