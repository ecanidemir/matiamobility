import { onWillUnmount } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

// Consumed Parts rows: the Removed Part Decision is mandatory once a
// changed quantity is entered (server finish guard), but a blocking
// arch `required` would lock the whole form save and with it the
// Pick Stock button. Instead, mark the decision cell with the core
// required-modifier class (red border via ncr_rework_required.scss)
// exactly while quantity > 0 and no decision is chosen.
// Typing a quantity only re-renders that cell, so neither the list
// renderer's mounted/updated hooks nor the model bus "update" event
// (load-time only) fire on quantity changes. A MutationObserver on
// the list DOM (started at mount, disconnected on unmount) catches
// every cell commit and re-applies the marking; toggling only on
// actual state change keeps the observer from looping on its own
// writes. Scoped to repair consumption lines; defensive — any
// failure simply skips the marking and leaves rendering untouched.
patch(ListRenderer.prototype, {
    setup() {
        super.setup();
        onWillUnmount(() => {
            if (this._removedModeObserver) {
                this._removedModeObserver.disconnect();
                this._removedModeObserver = null;
            }
        });
    },
    mounted() {
        super.mounted();
        try {
            const list = this.props && this.props.list;
            if (
                list &&
                list.resModel === "matiamobility.ncr.rework.line" &&
                typeof MutationObserver === "function" &&
                this.el
            ) {
                this._removedModeObserver = new MutationObserver(() => {
                    this._scheduleRemovedModeMark();
                });
                this._removedModeObserver.observe(this.el, {
                    childList: true,
                    subtree: true,
                    attributes: true,
                    characterData: true,
                });
            }
        } catch {
            // Observing is an enhancement only; mounted/updated
            // marking below still applies on full list renders.
        }
        this._markRemovedModeRequired();
    },
    updated() {
        super.updated();
        this._markRemovedModeRequired();
    },
    _scheduleRemovedModeMark() {
        if (this._removedModeMarkPending) {
            return;
        }
        this._removedModeMarkPending = true;
        const mark = () => {
            this._removedModeMarkPending = false;
            this._markRemovedModeRequired();
        };
        if (typeof requestAnimationFrame === "function") {
            requestAnimationFrame(mark);
        } else {
            setTimeout(mark, 0);
        }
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
                if (widget.classList.contains("o_required_modifier") !== missing) {
                    widget.classList.toggle("o_required_modifier", missing);
                }
            });
        } catch {
            // Marking is cosmetic only: never break the list render.
        }
    },
});
