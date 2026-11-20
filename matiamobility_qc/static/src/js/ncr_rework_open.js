import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";

// Row click on the NCR Repair tab opens the job page itself, not a
// dialog. Odoo has no declarative switch for this (x2many rows always
// open FormViewDialog), so openRecord is overridden for this one field
// only: the NCR repair-job list navigates the main content to the job
// form, every other x2many list keeps the standard dialog.
//
// Defensive by design: anything unexpected (missing services, renamed
// internals) falls through to the standard dialog, so the worst case
// is the old behavior, never a broken click.
patch(X2ManyField.prototype, {
    async openRecord(record, context) {
        const openJobPage = async () => {
            if (
                !this.props ||
                this.props.name !== "rework_job_ids" ||
                !record ||
                !record.resId
            ) {
                return false;
            }
            const parent = this.props.record;
            if (!parent || parent.resModel !== "matiamobility.ncr") {
                return false;
            }
            const services = (this.env && this.env.services) || {};
            const actionService = this.action || services.action;
            if (!actionService || !actionService.doAction) {
                return false;
            }
            await actionService.doAction({
                type: "ir.actions.act_window",
                res_model: "matiamobility.ncr.rework",
                res_id: record.resId,
                view_mode: "form",
            });
            return true;
        };
        try {
            if (await openJobPage()) {
                return;
            }
        } catch {
            // Fall through to the standard dialog below.
        }
        return super.openRecord(record, context);
    },
});
