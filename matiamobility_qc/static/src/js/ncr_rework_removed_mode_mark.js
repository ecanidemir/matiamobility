import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

// Consumed Parts rows: the Removed Part Decision is mandatory once a
// changed quantity is entered (server finish guard), but a blocking
// arch `required` would lock the whole form save and with it the
// Pick Stock button. Instead, mark the decision cell with the core
// required-modifier class (red border via ncr_rework_required.scss)
// exactly while quantity > 0 and no decision is chosen, by toggling
// the class on the rendered cell after each list render. Scoped to
// repair consumption lines; defensive — any failure simply skips
// the marking and leaves standard rendering untouched.
patch(ListRenderer.prototype, {
    mounted() {
        super.mounted();
        this._markRemovedModeRequired();
    },
    updated() {
        super.updated();
        this._markRemovedModeRequired();
    },
    _markRemovedModeRequired() {
        try {
            const list = this.props && this.props.list;
            if (!list || list.resModel !== "matiamobility.ncr.rework.line") {
                return;
            }
            const rows = this.el.querySelectorAll("tbody tr");
            const records = list.records || [];
            records.forEach((rec, index) => {
                const row =
                    this.el.querySelector(
                        `tbody tr[data-id="${rec.id}"]`
                    ) || rows[index];
                if (!row) {
                    return;
                }
                const widget = row.querySelector(
                    'td[name="removed_mode"] .o_field_widget'
                );
                if (!widget) {
                    return;
                }
                const data = rec.data || {};
                const missing =
                    Number(data.product_uom_qty || 0) > 0 &&
                    !data.removed_mode;
                widget.classList.toggle("o_required_modifier", missing);
            });
        } catch {
            // Marking is cosmetic only: never break the list render.
        }
    },
});
