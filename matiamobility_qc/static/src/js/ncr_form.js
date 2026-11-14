import { onMounted, onPatched } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// Submit-gate label marks for the NCR form.
//
// The gate itself stays server-side (ncr.py _check_state_requirements raises
// one UserError naming every missing item, and draft Save never blocks).
// This controller only colors the picture: every submit-gate label carries
// the gate color from the arch (matia-ncr-gate), and the labels that are
// still empty additionally get matia-ncr-missing (ncr_form.scss), so filled
// items fall back to the gate color on the next form update.
//
// The check mirrors the server gate at header level only: lot tracking of
// each batch line is NOT evaluated here (the product's tracking flag is not
// in the client record), the server still enforces it. If anything below
// fails to read, the marks are skipped and the form keeps working: visuals
// never block the record.
const GATE_MARKS = [
    { key: "severity", isMissing: (data) => !data.severity },
    {
        key: "spec",
        isMissing: (data) => !(data.spec_not_met && data.spec_not_met.trim()),
    },
    {
        key: "categories",
        isMissing: (data) => countX2many(data.requirement_category_ids) === 0,
    },
    { key: "description", isMissing: (data) => isHtmlEmpty(data.defect_description) },
    { key: "lines", isMissing: (data) => linesAreMissing(data.line_ids) },
    {
        key: "vendor",
        isMissing: (data) => Boolean(data.supplier_related) && !data.vendor_id,
    },
];

function countX2many(value) {
    if (!value) {
        return 0;
    }
    if (Array.isArray(value.records)) {
        return value.records.length;
    }
    if (Array.isArray(value.currentIds)) {
        return value.currentIds.length;
    }
    if (typeof value.count === "number") {
        return value.count;
    }
    if (Array.isArray(value)) {
        return value.length;
    }
    return 0;
}

function x2manyRecords(value) {
    if (!value) {
        return [];
    }
    if (Array.isArray(value.records)) {
        return value.records;
    }
    return [];
}

function isHtmlEmpty(value) {
    if (!value) {
        return true;
    }
    const text = String(value)
        .replace(/<[^>]*>/g, "")
        .replace(/&nbsp;|\u00a0/g, " ")
        .trim();
    return !text;
}

function lineIsIncomplete(lineData) {
    if (!lineData) {
        return true;
    }
    if (!lineData.product_id) {
        return true;
    }
    if (!lineData.product_uom_qty) {
        return true;
    }
    if (!lineData.origin_location_id) {
        return true;
    }
    return false;
}

function linesAreMissing(lineIds) {
    const records = x2manyRecords(lineIds);
    if (records.length === 0) {
        return true;
    }
    return records.some((record) => lineIsIncomplete(record.data));
}

export class MatiaNcrFormController extends FormController {
    setup() {
        super.setup(...arguments);
        onMounted(() => this.refreshGateMarks());
        onPatched(() => this.refreshGateMarks());
    }

    refreshGateMarks() {
        try {
            const root = this.model && this.model.root;
            const data = root && root.data;
            const formEl = this.el;
            if (!data || !formEl || typeof formEl.querySelector !== "function") {
                return;
            }
            for (const mark of GATE_MARKS) {
                const label = formEl.querySelector(`.matia-ncr-gate-${mark.key}`);
                if (!label || !label.classList) {
                    continue;
                }
                label.classList.toggle("matia-ncr-missing", mark.isMissing(data));
            }
        } catch {
            // Visual aid only: never break the form when the record
            // shape differs (e.g. another view reuses this controller).
        }
    }
}

registry.category("views").add("matia_ncr_form", {
    ...formView,
    Controller: MatiaNcrFormController,
});
