import { onMounted, onPatched, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

// Phase-gate for the NCR form: red first, message second.
//
// Clicking Submit for Review / Record Decision / Close first checks the
// phase-gate fields and paints every missing one with the core
// `o_field_invalid` class (the same class the web client puts on invalid
// required fields, e.g. the Inspection Plan page). Submit and Close then
// STOP SILENTLY: no confirmation dialog, no server call, no message.
// Record Decision instead continues to the server, which names the first
// missing item (`ncr.py` `_check_state_requirements`, single-item text
// unchanged): red marks first, message second. Only a complete form gets
// the confirmation dialog; enforcement stays server-side in `ncr.py`
// (RPC fallback, names one item).
//
// The three confirmations live here, not as view `confirm=` attributes:
// the view attribute would pop the dialog BEFORE the gate check. `_t()`
// is called at click time so the dialog follows the user's language;
// module-level `_t()` would freeze to the bundle-load language.
//
// The check mirrors the server gate at header level only: batch-line lot
// tracking is NOT evaluated here (the product's tracking flag is not in the
// client record) and stock/execution shortfalls have no form field to paint;
// the server still enforces both and names them. If anything below fails to
// read, the marks are skipped and the form keeps working: visuals never break
// the record.
const GATE_BY_BUTTON = {
    action_submit: "submitted",
    action_decide: "decided",
    action_close: "closed",
};

const SOURCE_STATE = {
    submitted: "draft",
    decided: "submitted",
    closed: "decided",
};

// Confirmation texts for the three phase buttons, resolved at click time
// (per-user language). Identical to the former view `confirm=` attributes;
// the view attributes were removed so the gate check runs first.
function gateConfirmText(button) {
    if (button === "action_submit") {
        return _t(
            "Submit for review? After submitting, the Description phase locks and cannot change."
        );
    }
    if (button === "action_decide") {
        return _t(
            "Record this decision? This creates the draft execution documents and locks the Containment and Evaluation phases."
        );
    }
    return _t(
        "Close this NCR? This completes the execution documents and locks the record."
    );
}

// Every field this file may paint (clearing is scoped to this set, so core
// marks on other fields are never touched).
const MANAGED_FIELDS = [
    "line_ids",
    "defect_description",
    "spec_not_met",
    "requirement_category_ids",
    "severity",
    "corrective_proposal_preset",
    "plan_id",
    "vendor_id",
    "supplier_related",
    "decision",
    "decision_note",
    "risk_assessment",
    "risk_level",
    "scope_note",
    "distributed_affected",
    "distributed_impact",
    "advisory_required",
    "advisory_ref",
    "advisory_no_reason",
    "customer_notification_required",
    "customer_notify_date",
    "investigation_required",
    "investigation_note",
    "supplier_notified",
    "supplier_notify_date",
    "external_party_note",
    "regulatory_reporting",
    "regulatory_ref",
    "containment_actions",
    "concession_justification",
    "concession_approved_by",
    "customer_regulatory_ok",
    "rework_instructions",
    "rework_adverse_effect",
    "rework_verification",
    "rework_verified_by",
    "rework_verify_date",
    "rework_verdict",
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

function isBlank(value) {
    return !value || !String(value).trim();
}

function isTextBlank(value) {
    return !value || !String(value).trim();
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
    if (isBlank(data.spec_not_met)) {
        missing.push("spec_not_met");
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
    if (data.supplier_related && !data.vendor_id) {
        missing.push("vendor_id");
    } else if (!data.supplier_related && data.vendor_id) {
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
    if (isBlank(data.risk_assessment)) {
        missing.push("risk_assessment");
    }
    if (!data.risk_level) {
        missing.push("risk_level");
    }
    if (isBlank(data.scope_note)) {
        missing.push("scope_note");
    }
    if (data.distributed_affected) {
        if (isBlank(data.distributed_impact)) {
            missing.push("distributed_impact");
        }
        if (data.advisory_required) {
            if (isBlank(data.advisory_ref)) {
                missing.push("advisory_ref");
            }
        } else if (isBlank(data.advisory_no_reason)) {
            missing.push("advisory_no_reason");
        }
    }
    if (data.customer_notification_required && !data.distributed_affected) {
        missing.push("customer_notification_required", "distributed_affected");
    }
    if (data.customer_notification_required && !data.customer_notify_date) {
        missing.push("customer_notify_date");
    }
    if (data.investigation_required && isBlank(data.investigation_note)) {
        missing.push("investigation_note");
    }
    if (data.supplier_notified) {
        if (!data.supplier_notify_date) {
            missing.push("supplier_notify_date");
        }
        if (isBlank(data.external_party_note)) {
            missing.push("external_party_note");
        }
    }
    if (data.regulatory_reporting && isBlank(data.regulatory_ref)) {
        missing.push("regulatory_ref");
    }
    if (countX2many(data.containment_actions) === 0 && !data.segregated) {
        missing.push("containment_actions");
    }
    if (data.decision === "conditional_accept" || data.decision === "return_stock") {
        if (isBlank(data.concession_justification)) {
            missing.push("concession_justification");
        }
        if (!data.concession_approved_by) {
            missing.push("concession_approved_by");
        }
        if (!data.customer_regulatory_ok) {
            missing.push("customer_regulatory_ok");
        }
    }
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
            if (isBlank(data.concession_justification)) {
                missing.push("concession_justification");
            }
            if (!data.concession_approved_by) {
                missing.push("concession_approved_by");
            }
            if (!data.customer_regulatory_ok) {
                missing.push("customer_regulatory_ok");
            }
        }
    }
    return missing;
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

// Notebook tab headers: Odoo 19 ships the mechanism (`o_page_invalid` on the
// `a.nav-link`; core notebook.scss paints that class in the danger color with
// the invalid-input background). It is fed by `Notebook.computeInvalidPages`
// from `record._invalidFields`, which only a CORE Save fills
// (relational_model/record.js `_checkValidity`, which does flag a required
// one2many). This form preempts that Save for the empty batch
// (saveButtonClicked returns before it, and the phase gate returns before
// record.save()), so core never learns about it; the tab is painted here with
// the same core class. Core's own path keeps working for everything else:
// line_ids now has its own page, so a core Save that does flag it lights this
// same tab natively.
//
// The tab hook is the page `name` attribute: form_compiler.js puts it on the
// notebook slot and notebook.xml renders it as t-att-name on the nav-link.
const LINES_PAGE = "page_affected_products";
const LINES_SELECTOR = '.o_field_widget[name="line_ids"]';

// Live empty-draft state, kept apart from the core `o_field_invalid` class:
// the gate also marks `line_ids` when rows exist but are incomplete, and that
// mark must not be overwritten by the emptiness rule.
const LINES_EMPTY_CLASS = "matia-ncr-lines-empty";

function isEmptyDraftBatch(data) {
    return Boolean(
        data &&
            (!data.state || data.state === "draft") &&
            x2manyRecords(data.line_ids).length === 0
    );
}

// Tab rule: red while the batch page is the reason (empty draft, or the
// gate/Save marked the list). The answer is passed IN, never read back from
// the DOM: notebook.xml renders only the active page
// (`t-key="state.currentPage"`), so the `line_ids` widget disappears as soon
// as the user opens another tab and a DOM-derived check would silently clear
// the red header. The nav-link itself is part of the header row and always
// stays mounted.
function syncPageMarks(formEl, bad) {
    for (const link of formEl.querySelectorAll(
        `.o_notebook_headers a.nav-link[name="${LINES_PAGE}"]`
    )) {
        link.classList.toggle("o_page_invalid", Boolean(bad));
    }
}

// Live mirror of the batch list emptiness (draft only). Runs on mount and on
// every patch, so the red tab and the container frame drop the moment the
// first line is added, without waiting for a Save.
function syncEmptyBatchMark(formEl, empty, bad) {
    for (const widget of formEl.querySelectorAll(LINES_SELECTOR)) {
        widget.classList.toggle(LINES_EMPTY_CLASS, empty);
    }
    syncPageMarks(formEl, bad);
}

function clearGateMarks(formEl) {
    for (const name of MANAGED_FIELDS) {
        for (const widget of formEl.querySelectorAll(`.o_field_widget[name="${name}"]`)) {
            widget.classList.remove("o_field_invalid");
        }
        for (const label of formEl.querySelectorAll(`label[for="${name}"]`)) {
            label.classList.remove("o_field_invalid");
        }
    }
}

// Scoped clear for the Save-path batch mark only: core marks on other
// fields must survive a successful save, so clearGateMarks (which
// clears every managed field) is wrong here.
function clearLinesMark(formEl) {
    for (const widget of formEl.querySelectorAll(
        '.o_field_widget[name="line_ids"]'
    )) {
        widget.classList.remove("o_field_invalid");
    }
    for (const label of formEl.querySelectorAll('label[for="line_ids"]')) {
        label.classList.remove("o_field_invalid");
    }
}

function paintMissing(formEl, fields) {
    clearGateMarks(formEl);
    for (const name of fields) {
        const widgets = formEl.querySelectorAll(`.o_field_widget[name="${name}"]`);
        for (const widget of widgets) {
            widget.classList.add("o_field_invalid");
            // Plain `<field/>` nodes render an auto label with no hook class,
            // so also try the label sharing the field's layout cell (best
            // effort; explicit `<label for="...">` nodes are painted below).
            try {
                const cell = widget.closest(".o_cell");
                const cellLabel = cell && cell.querySelector(":scope > label, label");
                if (cellLabel && cellLabel.classList) {
                    cellLabel.classList.add("o_field_invalid");
                }
            } catch {
                // Keep the widget mark.
            }
        }
        for (const label of formEl.querySelectorAll(`label[for="${name}"]`)) {
            label.classList.add("o_field_invalid");
        }
    }
}

export class MatiaNcrGateController extends FormController {
    setup() {
        super.setup(...arguments);
        this.dialogService = useService("dialog");
        this.notification = useService("notification");
        this._gateTarget = null;
        // Whether the current gate marks include the batch list (kept apart
        // from the DOM: the batch page unmounts when another tab is opened).
        this._linesGateMarked = false;
        this._batchObserver = null;
        onMounted(() => {
            this.startBatchObserver();
            this.repaintGate();
        });
        onPatched(() => this.repaintGate());
        onWillUnmount(() => this.stopBatchObserver());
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
        let missing = [];
        try {
            const root = this.model && this.model.root;
            const data = root && root.data;
            if (!data || typeof this.el.querySelectorAll !== "function") {
                return super.beforeExecuteActionButton(clickParams);
            }
            missing = missingFor(target, data);
            this._gateTarget = target;
            this.paintGate(target);
        } catch {
            // Visual aid only: a broken mark must never stop the button.
            return super.beforeExecuteActionButton(clickParams);
        }
        if (missing.length) {
            // Decide paints first, then lets the server name the first
            // missing item (single-item text unchanged); Submit/Close
            // keep the silent red behavior.
            if (target === "decided") {
                return super.beforeExecuteActionButton(clickParams);
            }
            return false;
        }
        let confirmed = false;
        try {
            confirmed = await this.askGateConfirm(button);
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

    // Save path: the core `_checkValidity` (relational_model/record.js)
    // does cover required one2many, but an empty batch list must never
    // slip through on Save regardless of core/arch state, so this
    // explicit check runs first. Only the empty-batch case is
    // intercepted; every other field keeps its core Save behavior
    // untouched.
    async saveButtonClicked(params = {}) {
        if (this.isNcrForm() && this.el) {
            try {
                const root = this.model && this.model.root;
                const data = root && root.data;
                if (
                    data &&
                    (!data.state || data.state === "draft") &&
                    x2manyRecords(data.line_ids).length === 0
                ) {
                    this._linesGateMarked = true;
                    paintMissing(this.el, ["line_ids"]);
                    this.syncBatchMarks();
                    this.notification.add(
                        _t(
                            "Add at least one batch line under Affected Products before saving."
                        ),
                        { type: "danger" }
                    );
                    return false;
                }
            } catch {
                // Visual aid only: a broken mark must never stop the button.
            }
        }
        const saved = await super.saveButtonClicked(params);
        if (saved !== false && this.el) {
            this._linesGateMarked = false;
            clearLinesMark(this.el);
            this.syncBatchMarks();
        }
        return saved;
    }

    askGateConfirm(button) {
        const body = gateConfirmText(button);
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

    paintGate(target) {
        const root = this.model && this.model.root;
        const data = root && root.data;
        const formEl = this.el;
        if (!data || !formEl || typeof formEl.querySelectorAll !== "function") {
            return;
        }
        const missing = missingFor(target, data);
        this._linesGateMarked = missing.includes("line_ids");
        paintMissing(formEl, missing);
        this.syncBatchMarks();
    }

    // Live batch marks (empty-draft tab + container frame). Form-wide, so it
    // runs on mount and on every patch, gate or not.
    syncBatchMarks() {
        const root = this.model && this.model.root;
        const data = root && root.data;
        if (!this.el || !data) {
            return;
        }
        const empty = isEmptyDraftBatch(data);
        syncEmptyBatchMark(this.el, empty, empty || this._linesGateMarked);
    }

    // Resilience: the empty-batch marks are toggled manually on Owl-managed
    // nodes (Notebook header link, Field wrapper). Any child re-render
    // (Notebook page switch, Field classNames recompute) re-asserts the
    // class attribute from `t-att-class` and wipes the manual classes, and
    // such child-only updates do NOT fire this controller's `onPatched`.
    // The observer re-applies the (idempotent) marks on any subtree change;
    // toggles with the same value are DOM no-ops, so there is no feedback loop.
    startBatchObserver() {
        if (
            this._batchObserver ||
            !this.el ||
            typeof MutationObserver === "undefined"
        ) {
            return;
        }
        this._batchObserver = new MutationObserver(() => {
            try {
                this.syncBatchMarks();
            } catch {
                // Visual aid only: never break the form.
            }
        });
        this._batchObserver.observe(this.el, {
            childList: true,
            subtree: true,
            attributes: true,
            attributeFilter: ["class"],
        });
    }

    stopBatchObserver() {
        if (this._batchObserver) {
            this._batchObserver.disconnect();
            this._batchObserver = null;
        }
    }

    repaintGate() {
        try {
            if (!this.el) {
                return;
            }
            const root = this.model && this.model.root;
            const data = root && root.data;
            if (!data) {
                return;
            }
            if (this._gateTarget && this.isNcrForm()) {
                // The gate belongs to the source state; once the record moved
                // on, the marks have served their purpose.
                if (data.state !== SOURCE_STATE[this._gateTarget]) {
                    this._gateTarget = null;
                    this._linesGateMarked = false;
                } else {
                    const missing = missingFor(this._gateTarget, data);
                    this._linesGateMarked = missing.includes("line_ids");
                    paintMissing(this.el, missing);
                }
            }
            this.syncBatchMarks();
        } catch {
            // Visual aid only: never break the form.
        }
    }
}

registry.category("views").add("matia_ncr_gate", {
    ...formView,
    Controller: MatiaNcrGateController,
});
