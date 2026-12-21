import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";

// Row click on the NCR Repair tab opens the job page itself, not a
// dialog. Odoo has no declarative switch for this (x2many rows always
// open FormViewDialog), so openRecord is overridden for this one
// field only. The navigation mirrors the core switchToForm call
// (views [[false, "form"]] + resIds pager); every other x2many list
// keeps the standard dialog.
//
// Defensive by design: anything unexpected falls through to the
// standard dialog, so the worst case is the old behavior, never a
// broken click.
patch(X2ManyField.prototype, {
    async openRecord(record, context) {
        try {
            if (
                this.props &&
                (this.props.name === "rework_job_ids" ||
                    this.props.name === "x_rework_job_ids") &&
                this.props.record &&
                this.props.record.resModel === "matiamobility.ncr" &&
                record &&
                record.resId &&
                this.list
            ) {
                const actionService =
                    this.action ||
                    (this.env &&
                        this.env.services &&
                        this.env.services.action);
                if (actionService && actionService.doAction) {
                    await actionService.doAction(
                        {
                            type: "ir.actions.act_window",
                            views: [[false, "form"]],
                            res_id: record.resId,
                            res_model: "matiamobility.ncr.rework",
                        },
                        {
                            props: { resIds: this.list.resIds || [record.resId] },
                        }
                    );
                    return;
                }
            }
        } catch {
            // Fall through to the standard dialog below.
        }
        return super.openRecord(record, context);
    },
});
