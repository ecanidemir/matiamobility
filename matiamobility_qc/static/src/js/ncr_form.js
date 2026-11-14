import { onMounted, onPatched } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";

// Submit-gate marks for the NCR form, painted with the Inspection Plan
// mechanism (standard required fields on the plan page need no custom code:
// core field.js `fieldVisualFeedback` + form_label.js add the core
// `o_field_invalid` class to BOTH the field widget and its label on a failed
// Save, and core fields.scss paints the danger border + danger label text).
//
// The NCR draft MUST stay saveable (the submit-time server gate enforces the
// items with one message), so real `required=` cannot be used. This controller
// mirrors the CORE VISUAL ONLY: for each still-empty gate item it adds the
// core `o_field_invalid` class to the label (`.matia-ncr-gate-<key>`, which
// always carries `o_form_label`) and to the field widget
// (`div.o_field_widget[name=...]`), so empty items look exactly like an
// invalid required field on the plan page. Filled items carry no extra class
// (plain labels, like the plan page). Enforcement stays server-side
// (ncr.py _check_state_requirements); draft Save never blocks.
//
// The check mirrors the server gate at header level only: lot tracking of
// each batch line is NOT evaluated here (the product's tracking flag is not
// in the client record), the server still enforces it. If anything below
// fails to read, the marks are skipped and the form keeps working: visuals
// never block the record.
const GATE_MARKS = [
    {
        key: "severity",
        field: "severity",
        isMissing: (data) => !data.severity,
    },
    {
        key: "spec",
        field: "spec_not_met",
        isMissing: (data) => !(data.spec_not_met && data.spec_not_met.trim()),
    },
    {
        key: "categories",
        field: "requirement_category_ids",
        isMissing: (data) => countX2many(data.requirement_category_ids) === 0,
    },
    {
        key: "description",
        field: "defect_description",
        isMissing: (data) => isHtmlEmpty(data.defect_description),
    },
    {
        key: "lines",
        field: "line_ids",
        isMissing: (data) => linesAreMissing(data.line_ids),
    },
    {
        key: "vendor",
        field: "vendor_id",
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

// Save-path blockers: when Save (or a button that saves first) is stopped,
// the message MUST name the missing field in one sentence (no generic
// "missing fields"). Draft Save stays open for the submit-gate items above
// (severity, requirement, description, vendor): those block only Submit via
// the server bulk list. Only the rows below block Save, exactly the cells
// the core client would otherwise stop with its generic invalid-fields
// dialog: this specific message replaces it by aborting first.
function findFirstSaveBlocker(data) {
    if (!data) {
        return null;
    }
    if (!data.report_date) {
        return _t(
            "Report date is required: pick the day the nonconformity was reported."
        );
    }
    if (!data.detected_at_location) {
        return _t(
            "Detection stage is required: pick where the nonconformity was found."
        );
    }
    const records = x2manyRecords(data.line_ids);
    for (let idx = 0; idx < records.length; idx++) {
        const line = (records[idx] && records[idx].data) || {};
        const n = idx + 1;
        if (!line.product_id) {
            return _t(
                "Batch %(n)s: Product is required, pick the nonconforming product for this batch.",
                { n }
            );
        }
        if (!line.product_uom_qty) {
            return _t(
                "Batch %(n)s: Quantity is required, enter a positive segregated quantity.",
                { n }
            );
        }
        if (!line.origin_location_id) {
            return _t(
                "Batch %(n)s: Source location is required, pick the shelf the quantity was taken from.",
                { n }
            );
        }
    }
    return null;
}

export class MatiaNcrFormController extends FormController {
    setup() {
        super.setup(...arguments);
        this.notification = useService("notification");
        onMounted(() => this.refreshGateMarks());
        onPatched(() => this.refreshGateMarks());
    }

    notifySaveBlocker(message) {
        try {
            if (this.notification && message) {
                this.notification.add(message, {
                    title: _t("Cannot save"),
                    type: "danger",
                });
            }
        } catch {
            // Visual aid only: never break the form when the
            // notification service is unavailable.
        }
    }

    async save(params) {
        try {
            const root = this.model && this.model.root;
            const blocker = findFirstSaveBlocker(root && root.data);
            if (blocker) {
                this.notifySaveBlocker(blocker);
                return false;
            }
        } catch {
            // Fall through to the core save on unexpected shapes.
        }
        return super.save(params);
    }

    async beforeExecuteActionButton(clickParams) {
        try {
            if (!clickParams || clickParams.special !== "cancel") {
                const root = this.model && this.model.root;
                const blocker = findFirstSaveBlocker(root && root.data);
                if (blocker) {
                    this.notifySaveBlocker(blocker);
                    return false;
                }
            }
        } catch {
            // Fall through to the core flow on unexpected shapes.
        }
        return super.beforeExecuteActionButton(clickParams);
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
                const missing = mark.isMissing(data);
                // Same class the core web client puts on invalid required
                // fields (plan page): paints the label (o_form_label) and
                // the field widget with the danger style from fields.scss.
                const label = formEl.querySelector(`.matia-ncr-gate-${mark.key}`);
                if (label && label.classList) {
                    label.classList.toggle("o_field_invalid", missing);
                }
                const widget = formEl.querySelector(
                    `.o_field_widget[name="${mark.field}"]`
                );
                if (widget && widget.classList) {
                    widget.classList.toggle("o_field_invalid", missing);
                }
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
