import { patch } from "@web/core/utils/patch";
import { X2ManyField } from "@web/views/fields/x2many/x2many_field";

// TEMPORARY DIAGNOSTIC (remove after the row-click flow is confirmed):
// toasts report whether the patch runs, which guards pass, and what
// doAction raises. The user reports the toast texts back, then this
// instrumentation is removed and only the clean override stays.
patch(X2ManyField.prototype, {
    async openRecord(record, context) {
        const note = (msg, type) => {
            try {
                if (this.notificationService) {
                    this.notificationService.add(msg, { type: type || "info" });
                }
            } catch {
                // Never break the record open for a diagnostic.
            }
        };
        try {
            if (this.props && this.props.name === "rework_job_ids") {
                const model =
                    this.props.record && this.props.record.resModel;
                const resId = record && record.resId;
                const svc =
                    this.action ||
                    (this.env &&
                        this.env.services &&
                        this.env.services.action);
                const hasAction = !!(svc && svc.doAction);
                note(
                    `patch-hit model=${model} resId=${resId} hasAction=${hasAction}`,
                    "warning"
                );
                if (
                    model === "matiamobility.ncr" &&
                    resId &&
                    hasAction
                ) {
                    await svc.doAction({
                        type: "ir.actions.act_window",
                        res_model: "matiamobility.ncr.rework",
                        res_id: resId,
                        view_mode: "form",
                    });
                    return;
                }
            }
        } catch (error) {
            note(`patch-error ${(error && error.message) || error}`, "danger");
        }
        return super.openRecord(record, context);
    },
});
