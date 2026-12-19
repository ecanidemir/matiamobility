import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";

// Pick Stock must stay usable while finish-mandatory fields are still
// empty. Those fields carry core `required` expressions (red marking
// plus save validation), and the form controller saves the record
// before every object button — which would block the picker until
// technician, labor, work note and verification are all filled.
// For the picker button only, skip that save: the picker writes the
// source/lot server-side, and any dirty edits stay in the client
// record/session untouched. Every other button keeps the standard
// save-first behavior. Defensive: unexpected shapes fall through.
patch(FormController.prototype, {
    async beforeExecuteActionButton(clickParams) {
        try {
            const name = clickParams && clickParams.name;
            const resModel =
                this.model && this.model.root && this.model.root.resModel;
            if (
                name === "action_open_stock_picker" &&
                resModel === "matiamobility.ncr.rework"
            ) {
                return true;
            }
        } catch {
            // Fall through to the standard save-first behavior.
        }
        return super.beforeExecuteActionButton(clickParams);
    },
});
