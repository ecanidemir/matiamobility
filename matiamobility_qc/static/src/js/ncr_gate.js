import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

// Phase-gate for the NCR form: static star first, names second, never red.
//
// Every gate-required field carries a permanent `matia-ncr-required` star on
// its label (view `ncr_views.xml`, pure CSS in `ncr_gate.scss`); the Affected
// Products tab carries the same star for the batch list. The Odoo core red
// (`o_field_invalid`) and the tab marks are gone on purpose: nothing is ever
// painted, so there is no paint/clear/observer machinery in this file.
//
// Clicking Submit for Review / Record Decision / Close checks the phase-gate
// fields first: when items are missing the click stops with NO side
// effects (no Save, no RPC, no dialog) and a danger notification names EVERY
// missing item of that step, in the user's language (`root.fields[name]`
// `.string`, raw name as fallback). Only a complete form gets the
// confirmation dialog; enforcement stays server-side in `ncr.py`
// (`_check_state_requirements`, RPC fallback naming the first item).
//
// Draft Save is gated the same way: a draft missing any submit item cannot
// be saved, and the same all-names message says what is missing. Saving a
// recorded (non-draft) NCR keeps its core behavior untouched; phase locks
// stay server-side in `ncr.py`.
//
// The three confirmations live here, not as view `confirm=` attributes:
// the view attribute would pop the dialog BEFORE the gate check. `_t()`
// is called at click time so the dialog follows the user's language;
// module-level `_t()` would freeze to the bundle-load language.
//
// The check mirrors the server gate at header level only: batch-line lot
// tracking is NOT evaluated here (the product's tracking flag is not in the
// client record) and stock/execution shortfalls have no form field to name;
// the server still enforces both. If anything below fails to read, the
// button falls through to the plain run: the gate never breaks the record.
const GATE_BY_BUTTON = {
    action_submit: "submitted",
    action_decide: "decided",
    action_close: "closed",
};

// Confirmation texts for the three phase buttons, resolved at click time
// (per-user language). Identical to the former view `confirm=` attributes;
// the view attributes were removed so the gate check runs first. The submit
// text names the supplier answer explicitly so a forgotten tick is caught
// before 1. Report locks.
function vendorDisplayName(vendor) {
    if (!vendor) {
        return "";
    }
    if (Array.isArray(vendor)) {
        return vendor[1] || "";
    }
    if (typeof vendor === "object") {
        return vendor.display_name || vendor.name || "";
    }
    return "";
}

function gateConfirmText(button, data) {
    if (button === "action_submit") {
        if (data && data.supplier_related === "yes") {
            const vendorName = vendorDisplayName(data.vendor_id);
            const suffix = vendorName ? " (" + vendorName + ")" : "";
            return _t(
                "Submit for review? After submitting, 1. Report locks and cannot change. Supplier Related: Yes%(vendor)s.",
                { vendor: suffix }
            );
        }
        return _t(
            "Submit for review? After submitting, 1. Report locks and cannot change. Supplier Related: No — continue only if the fault is really not supplier-related."
        );
    }
    if (button === "action_decide") {
        return _t(
            "Record this decision? This creates the ready execution documents and locks 2. Decide."
        );
    }
    return _t(
        "Close this NCR? Closing verifies that the decision's documents are completed in Inventory (scrap order / decision transfer); it moves no stock. The record locks after closing."
    );
}

// Phase-gate message: names EVERY missing item of the step, in the user's
// language (`root.fields[name].string`; raw name as fallback). Called at
// click time so `_t()` follows the user's language; module-level `_t()`
// would freeze to the bundle-load language. The server guards in `ncr.py`
// stay the enforcing fallback (RPC bypass names the first item only).
function gateMissingText(target, root, missing) {
    const names = missing.map((name) => fieldLabel(root, name));
    const fields = names.join(", ");
    if (target === "decided") {
        return _t("Before recording the decision, fill in: %(fields)s.", {
            fields,
        });
    }
    if (target === "closed") {
        return _t("Before closing, fill in: %(fields)s.", { fields });
    }
    return _t("Before submitting, fill in: %(fields)s.", { fields });
}

function fieldLabel(root, name) {
    try {
        const info = root && root.fields && root.fields[name];
        if (info && info.string) {
            return info.string;
        }
    } catch {
        // Fall through to the raw name.
    }
    return name;
}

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

// Plain-text emptiness: trims only. Use for Text/char fields that never
// carry markup (decision_note, rework_*). Do NOT use for defect_description.
function isBlank(value) {
    return !value || !String(value).trim();
}

// Markup-tolerant emptiness: strips tags plus nbsp variants, mirroring the
// server-side post-migration plain-text assumption
// (migrations 19.0.1.3.72 post-migrate to_plain). Use for
// defect_description, whose legacy Html values may linger in old DBs.
function isTextBlank(value) {
    if (!value) {
        return true;
    }
    let text = String(value).replace(/<[^>]+>/g, "");
    text = text.replace(/\u00a0/g, " ").replace(/&nbsp;/g, " ");
    return !text.trim();
}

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

function missingForSubmit(data) {
    const missing = [];
    const records = x2manyRecords(data.line_ids);
    let linesBad = records.length === 0;
    const seenProducts = new Set();
    for (const record of records) {
        const line = (record && record.data) || {};
        if (!line.product_id || !line.product_uom_qty || !line.origin_location_id) {
            linesBad = true;
        }
        const pid = refId(line.product_id);
        if (pid) {
            seenProducts.add(pid);
        }
    }
    if (linesBad || seenProducts.size > 1) {
        missing.push("line_ids");
    }
    if (isTextBlank(data.defect_description)) {
        missing.push("defect_description");
    }
    if (countX2many(data.requirement_category_ids) === 0) {
        missing.push("requirement_category_ids");
    }
    if (!data.severity) {
        missing.push("severity");
    }
    if (!data.corrective_proposal_preset) {
        missing.push("corrective_proposal_preset");
    }
    if (countX2many(data.available_plan_ids) > 0 && !refId(data.plan_id)) {
        missing.push("plan_id");
    }
    if (!data.supplier_related) {
        missing.push("supplier_related");
    } else if (data.supplier_related === "yes" && !data.vendor_id) {
        missing.push("vendor_id");
    } else if (data.supplier_related === "no" && data.vendor_id) {
        missing.push("vendor_id", "supplier_related");
    }
    return missing;
}

function missingForDecide(data) {
    const missing = [];
    if (!data.decision) {
        missing.push("decision");
    }
    if (isBlank(data.decision_note)) {
        missing.push("decision_note");
    }
    // Impact lives on its own tab and is completed after the
    // decision; the decide hint never asks for it.
    if (countX2many(data.containment_actions) === 0 && !data.segregated) {
        missing.push("containment_actions");
    }
    // Return to stock needs no extra input: the decision rationale
    // (checked above) is the concession record.
    if (data.decision === "rework") {
        if (isBlank(data.rework_instructions)) {
            missing.push("rework_instructions");
        }
        if (isBlank(data.rework_adverse_effect)) {
            missing.push("rework_adverse_effect");
        }
    }
    if (data.decision === "vendor_return" && !data.vendor_id) {
        missing.push("vendor_id");
    }
    return missing;
}

function missingForClose(data) {
    const missing = [];
    if (!data.decision) {
        missing.push("decision");
    }
    if (data.decision === "rework") {
        if (isBlank(data.rework_verification)) {
            missing.push("rework_verification");
        }
        if (!data.rework_verified_by) {
            missing.push("rework_verified_by");
        }
        if (!data.rework_verify_date) {
            missing.push("rework_verify_date");
        }
        if (!data.rework_verdict) {
            missing.push("rework_verdict");
        }
        if (data.rework_verdict === "conditional") {
            if (isBlank(data.decision_note)) {
                missing.push("decision_note");
            }
        }
    }
    // Impact tab mirrors the server close gate (_check_impact_complete):
    // risk assessment plus every yes/no answer, and the detail fields
    // each Yes answer pulls in. Without this the impact blanks only
    // surfaced one-by-one from the server after the work was done.
    if (isTextBlank(data.risk_assessment)) {
        missing.push("risk_assessment");
    }
    for (const name of [
        "distributed_affected",
        "customer_notification_required",
        "advisory_required",
        "supplier_notified",
        "capa_required",
    ]) {
        if (data[name] !== "yes" && data[name] !== "no") {
            missing.push(name);
        }
    }
    if (data.distributed_affected === "yes") {
        if (isTextBlank(data.distributed_impact)) {
            missing.push("distributed_impact");
        }
        if (data.advisory_required === "yes") {
            if (isBlank(data.advisory_ref)) {
                missing.push("advisory_ref");
            }
        } else if (data.advisory_required === "no") {
            if (isTextBlank(data.advisory_no_reason)) {
                missing.push("advisory_no_reason");
            }
        }
    }
    if (data.customer_notification_required === "yes") {
        if (data.distributed_affected !== "yes") {
            missing.push("distributed_affected");
        } else if (!data.customer_notify_date) {
            missing.push("customer_notify_date");
        }
    }
    if (data.supplier_notified === "yes") {
        if (!data.supplier_notify_date) {
            missing.push("supplier_notify_date");
        }
        if (isTextBlank(data.external_party_note)) {
            missing.push("external_party_note");
        }
    }
    if (data.capa_required === "yes" && isBlank(data.capa_ref)) {
        missing.push("capa_ref");
    }
    return [...new Set(missing)];
}

function missingFor(target, data) {
    if (target === "decided") {
        return missingForDecide(data);
    }
    if (target === "closed") {
        return missingForClose(data);
    }
    return missingForSubmit(data);
}

export class MatiaNcrGateController extends FormController {
    setup() {
        super.setup(...arguments);
        this.dialogService = useService("dialog");
        this.notification = useService("notification");
    }

    isNcrForm() {
        const resModel = this.model && this.model.resModel;
        return !resModel || resModel === "matiamobility.ncr";
    }

    async beforeExecuteActionButton(clickParams) {
        const button = (clickParams && clickParams.name) || "";
        const target = GATE_BY_BUTTON[button];
        if (!target || !this.el || !this.isNcrForm()) {
            return super.beforeExecuteActionButton(clickParams);
        }
        let root = null;
        let missing = [];
        try {
            root = this.model && this.model.root;
            const data = root && root.data;
            if (!data) {
                return super.beforeExecuteActionButton(clickParams);
            }
            missing = missingFor(target, data);
        } catch {
            // Gate aid only: a broken check must never stop the button.
            return super.beforeExecuteActionButton(clickParams);
        }
        if (missing.length) {
            // Name every missing item of the step; nothing is saved or sent.
            try {
                this.notification.add(gateMissingText(target, root, missing), {
                    type: "danger",
                });
            } catch {
                // A broken notification must never strand the record.
            }
            return false;
        }
        let confirmed = false;
        try {
            const data = (root && root.data) || null;
            confirmed = await this.askGateConfirm(button, data);
        } catch {
            // Dialog failure must never strand the record: fall back to
            // the plain button run (server guards still enforce).
            return super.beforeExecuteActionButton(clickParams);
        }
        if (!confirmed) {
            return false;
        }
        return super.beforeExecuteActionButton(clickParams);
    }

    // Draft Save path: a draft missing any submit item cannot be saved, and
    // the all-names message says what is missing. Only the draft state is
    // intercepted; every other state keeps its core Save behavior untouched,
    // and phase locks stay server-side.
    async saveButtonClicked(params = {}) {
        if (this.isNcrForm() && this.el) {
            try {
                const root = this.model && this.model.root;
                const data = root && root.data;
                if (data && (!data.state || data.state === "draft")) {
                    const missing = missingForSubmit(data);
                    if (missing.length) {
                        this.notification.add(
                            gateMissingText("submitted", root, missing),
                            { type: "danger" }
                        );
                        return false;
                    }
                }
            } catch {
                // Gate aid only: a broken check must never stop the button.
            }
        }
        return super.saveButtonClicked(params);
    }

    askGateConfirm(button, data) {
        const body = gateConfirmText(button, data);
        return new Promise((resolve) => {
            this.dialogService.add(
                ConfirmationDialog,
                {
                    body,
                    confirm: () => resolve(true),
                    cancel: () => resolve(false),
                },
                { onClose: () => resolve(false) }
            );
        });
    }
}

registry.category("views").add("matia_ncr_gate", {
    ...formView,
    Controller: MatiaNcrGateController,
});
