/** @odoo-module **/
/* Shared Excel export picker (Owl2). Replaces the jQuery export_popup.
 *
 * Same contract: slots (slot 0 never offered), admin gating (cosmetic;
 * the server re-checks per mode), supplierNeedsSlot hint, dirty notice,
 * onExport(sel, withSup, withCost, withCap).
 */
import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";

export class ExportDialog extends Component {
    static template = "matiamobility_planning.ExportDialog";
    static components = { Dialog };
    static props = ["slots", "activeSlot", "dirtyMsg", "preselectCapacity", "canExportAdmin", "supplierNeedsSlot", "onExport", "close", "title?"];
    static defaultProps = { title: _t("Export to Excel") };

    setup() {
        const admin = this.props.canExportAdmin !== false;
        this.state = useState({
            sup: false,
            cost: false,
            cap: !!this.props.preselectCapacity,
            sel: admin ? this.defaultSel() : [],
            admin,
        });
    }

    get offerSlots() {
        return (this.props.slots || []).filter((s) => s && s.slot !== 0);
    }

    defaultSel() {
        const out = [];
        for (const s of this.offerSlots) {
            if (s.plan_id && s.slot === this.props.activeSlot) out.push(s.slot);
        }
        return out;
    }

    toggleSlot(slot) {
        const i = this.state.sel.indexOf(slot);
        if (i >= 0) this.state.sel.splice(i, 1);
        else this.state.sel.push(slot);
    }

    confirm() {
        this.props.onExport([...this.state.sel], this.state.sup, this.state.cost, this.state.cap);
        this.props.close();
    }
}
