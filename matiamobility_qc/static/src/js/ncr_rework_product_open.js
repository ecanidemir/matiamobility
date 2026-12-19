import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

// Consumed Parts rows: clicking the component name opens the product
// page in a popup instead of entering edit mode on a readonly cell.
// Scoped to repair consumption lines only (resModel guard), so every
// other list keeps the standard cell behavior. Defensive by design:
// anything unexpected falls through to the standard click handling.
function refId(ref) {
    if (!ref) {
        return false;
    }
    if (Array.isArray(ref)) {
        return ref[0] || false;
    }
    if (typeof ref === "object") {
        return ref.id || false;
    }
    return ref;
}

patch(ListRenderer.prototype, {
    async onCellClicked(record, column, ev, newWindow) {
        try {
            if (
                column &&
                column.name === "product_id" &&
                record &&
                record.resModel === "matiamobility.ncr.rework.line" &&
                ev &&
                ev.target &&
                !(ev.target.closest && ev.target.closest("button"))
            ) {
                const pid = refId(record.data && record.data.product_id);
                if (pid) {
                    const actionService =
                        this.action ||
                        (this.env &&
                            this.env.services &&
                            this.env.services.action);
                    if (actionService && actionService.doAction) {
                        await actionService.doAction({
                            type: "ir.actions.act_window",
                            res_model: "product.product",
                            res_id: pid,
                            view_mode: "form",
                            views: [[false, "form"]],
                            target: "new",
                        });
                        return;
                    }
                }
            }
        } catch {
            // Fall through to the standard cell handling.
        }
        return super.onCellClicked(record, column, ev, newWindow);
    },
});
