/** @odoo-module **/
/* Procurement plan dashboard (Owl2). Rewrite of the Odoo 15 AbstractAction.
 *
 * Tab 1 Plan: kit tops with editable Needed + netted lazy tree.
 * Tab 2 Suppliers & Production: RFQ/MO creation.
 * Tab 3 Release: single-button release + frozen tracking.
 */
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { ConfirmDialog } from "./cost";
import { ExportDialog } from "./export_dialog";

const PLAN_MODEL = "matiamobility.planning.plan";
const MAX_DEPTH = 10;

export class PromptDialog extends Component {
    static template = "matiamobility_planning.PromptDialog";
    static components = { Dialog };
    static props = ["title", "message", "okLabel", "placeholder", "onOk", "close"];

    setup() {
        this.state = useState({ value: "" });
    }

    confirm() {
        this.doConfirm();
    }

    async doConfirm() {
        try {
            await this.props.onOk(this.state.value);
        } finally {
            this.props.close();
        }
    }
}

export class PlanDashboard extends Component {
    static template = "matiamobility_planning.Plan";
    static components = { PromptDialog };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = useState({
            activeTab: 1,
            summary: null,
            treeGroups: [],
            targets: {},
            slots: [],
            activeSlot: 0,
            slotNote: "",
            dirtySlotNote: false,
            needMap: {},
            dirtyNeeds: false,
            fillN: { base: 50, outdoor: 50, seat: 50, screws: 50 },
            collapsedGroups: {},
            search: "",
            searchToken: 0,
            searchMatches: [],
            searchDone: false,
            searchLoading: false,
            treeSort: { key: "planned", dir: -1 },
            supSummary: null,
            canCreateDocs: false,
            releaseData: null,
            planLocked: false,
            cacheUsed: false,
            expandedSup: {},
            collapsedSupGroups: {},
            pendingRfq: null,
            relMode: "update",
            relAttentionOnly: false,
            relChecked: {},
            relMinChoice: {},
            exporting: false,
            expanding: false,
            loading: true,
        });
        this.expanded = {};
        this.subCache = {};
        this.searchTimer = null;
        this.nodeIndex = new Map();
        onWillUnmount(() => clearTimeout(this.searchTimer));
        onWillStart(async () => {
            await this.fetchStartup();
            this.state.loading = false;
        });
    }

    notify(message, title, type) {
        this.notification.add(message, { title: title || _t("Warning"), type: type || "warning" });
    }

    planId() {
        const pid = this.state.summary && this.state.summary.plan_id;
        return (pid && parseInt(pid, 10)) || false;
    }

    isLocked() {
        const st = (this.state.summary && this.state.summary.release_state) || (this.state.releaseData && this.state.releaseData.release_state) || "draft";
        return st === "released" || st === "closed";
    }

    /* ---------------- startup / summary ---------------- */

    async fetchStartup() {
        try {
            const res = await this.orm.call(PLAN_MODEL, "get_startup_tree", []);
            this.applySummary(res);
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    applySummary(res) {
        res = res || {};
        this.state.summary = res;
        this.state.treeGroups = this.enrichGroups(res.tree_groups || []);
        this.state.targets = res.targets || {};
        const nm = {};
        for (const [k, v] of Object.entries(this.state.targets)) nm[k] = v;
        this.state.needMap = nm;
        this.state.dirtyNeeds = false;
        this.state.slots = res.slots || this.state.slots;
        this.state.activeSlot = res.active_slot ?? this.state.activeSlot;
        this.state.slotNote = res.slot_note || "";
        this.state.dirtySlotNote = false;
        this.state.canCreateDocs = !!res.can_create_docs;
        this.state.planLocked = this.isLockedState(res.release_state);
        this.state.cacheUsed = !!res.cache_used;
        this.state.supSummary = null;
        this.state.releaseData = null;
        this.state.search = "";
        this.state.searchMatches = [];
        this.state.searchDone = false;
        this.state.searchLoading = false;
        this.state.searchToken++;
        this.expanded = {};
        this.subCache = {};
        this.nodeIndex = new Map();
    }

    isLockedState(st) {
        return st === "released" || st === "closed";
    }

    enrichGroups(groups) {
        for (const g of groups) {
            for (const it of g.items || []) {
                it._nodeId = g.key + ":" + it.product_id;
                it._path = [it.product_id];
                it._level = 0;
                it._expanded = false;
                it._hidden = false;
                it._children = [];
                this.nodeIndex.set(it._nodeId, it);
            }
        }
        return groups;
    }

    /* ---------------- tabs ---------------- */

    showTab(n) {
        if ((n === 2 || n === 3) && !this.state.summary) {
            this.notify(_t("The plan is still loading."));
            return;
        }
        this.state.activeTab = n;
        if (n === 2 && !this.state.supSummary) this.fetchSupSummary();
        if (n === 3 && !this.state.releaseData) this.openRelease();
    }

    /* ---------------- slots ---------------- */

    async onSlotChange(ev) {
        if (this.state.exporting) {
            ev.target.value = this.state.activeSlot;
            return;
        }
        const slot = parseInt(ev.target.value, 10);
        try {
            const res = await this.orm.call(PLAN_MODEL, "load_slot", [slot]);
            this.applySummary(res);
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    onSlotNoteInput(ev) {
        this.state.slotNote = ev.target.value || "";
        this.state.dirtySlotNote = true;
    }

    async onSlotSave() {
        const doSave = async () => {
            try {
                const res = await this.orm.call(PLAN_MODEL, "save_slot", [this.state.activeSlot, { ...this.state.needMap }, this.state.slotNote]);
                this.applySummary(res);
                this.notify(_t("Study saved."), _t("Saved"), "success");
            } catch (e) {
                this.notify((e && e.message) || String(e), _t("Error"), "danger");
            }
        };
        const slot = (this.state.slots || []).find((s) => s.slot === this.state.activeSlot);
        if (slot && slot.plan_id && (slot.rfq_count || 0) > 0) {
            this.dialog.add(ConfirmDialog, {
                title: _t("Overwrite study?"),
                message: _t("This study slot already holds data. Overwrite it?"),
                okLabel: _t("Overwrite"),
                onOk: doSave,
            });
            return;
        }
        await doSave();
    }

    /* ---------------- rebuild ---------------- */

    fmtNum(v, dec) {
        if (v === undefined || v === null || v === "") return "";
        const n = parseFloat(v);
        if (isNaN(n)) return v;
        return n.toLocaleString(undefined, { minimumFractionDigits: dec || 0, maximumFractionDigits: dec !== undefined ? dec : 2 });
    }

    costKpiTotal(g) {
        return (g.items || []).reduce((s, it) => s + (parseFloat(it.rolled_total_usd) || 0), 0);
    }

    needOf(item) {
        const v = this.state.needMap[item.product_id] ?? this.state.needMap[String(item.product_id)];
        return v === undefined || v === null ? 0 : Math.max(0, v);
    }

    onNeedInput(item, ev) {
        const raw = (ev.target.value || "").trim();
        const v = raw === "" ? 0 : Math.max(0, parseInt(raw, 10) || 0);
        this.state.needMap[item.product_id] = v;
        this.state.dirtyNeeds = true;
    }

    onFillNInput(gkey, ev) {
        const n = parseInt(ev.target.value, 10);
        this.state.fillN[gkey] = isNaN(n) ? 0 : n;
    }

    applyFillN(gkey) {
        const N = Math.max(0, parseInt(this.state.fillN[gkey], 10) || 0);
        for (const g of this.state.treeGroups) {
            if (g.key !== gkey) continue;
            for (const it of g.items || []) {
                const bq = parseFloat(it.bom_qty) || 1.0;
                this.state.needMap[it.product_id] = Math.max(0, Math.ceil(N * bq));
            }
        }
        this.state.dirtyNeeds = true;
    }

    async onRebuild(force) {
        const pid = this.planId();
        if (!pid) return;
        if (this.isLocked()) {
            this.notify(_t("Plan is released and locked. Open it for revision first."), _t("Locked"), "warning");
            return;
        }
        try {
            const res = await this.orm.call(PLAN_MODEL, "set_targets_and_rebuild", [pid, { ...this.state.needMap }, !!force]);
            this.applySummary(res);
            this.notify(_t("Plan rebuilt."), _t("Success"), "success");
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    /* ---------------- tree sort / expand / search ---------------- */

    onSort(col) {
        if (this.state.treeSort.key === col) this.state.treeSort.dir *= -1;
        else this.state.treeSort = { key: col, dir: -1 };
    }

    rowNet(r) {
        for (const v of [r.net, r.planned, r.gross]) {
            if (v !== undefined && v !== null && v !== "") {
                const f = parseFloat(v);
                if (!isNaN(f)) return f;
            }
        }
        return 0;
    }

    rowEst(r, level) {
        if (!level || level === 0) {
            const ret = parseFloat(r.retained_total_usd);
            if (!isNaN(ret) && ret > 0) return ret;
        }
        const q = r.order_qty !== undefined && r.order_qty !== null && r.order_qty !== "" ? parseFloat(r.order_qty) || 0 : this.rowNet(r);
        return (parseFloat(r.rolled_usd) || 0) * q;
    }

    availTotal(r) {
        const a = r.avail_total;
        if (a !== undefined && a !== null && a !== "") {
            const f = parseFloat(a);
            if (!isNaN(f)) return f;
        }
        return (parseFloat(r.avail_tr) || 0) + (parseFloat(r.avail_us) || 0);
    }

    sortVal(r, k) {
        if (k === "avail" || k === "tr" || k === "us") {
            if (k === "tr") return parseFloat(r.avail_tr) || 0;
            if (k === "us") return parseFloat(r.avail_us) || 0;
            return this.availTotal(r);
        }
        if (k === "need" || k === "planned" || k === "producible" || k === "est") {
            // Live Needed: unsaved edits sort by their entered value.
            if (k === "need") {
                if ((r._level || 0) === 0) return this.needOf(r);
                return parseFloat(r.need) || 0;
            }
            if (k === "planned" && (r._level || 0) === 0) {
                return Math.max(0, this.needOf(r) - this.availTotal(r));
            }
            if (k === "producible") {
                const p = r.producible;
                if (p === undefined || p === null || p === "") {
                    const bq = parseFloat(r.bom_qty) || 0;
                    const av = this.availTotal(r);
                    if (bq > 0) return Math.max(0, Math.floor(av / bq));
                    return Math.max(0, av);
                }
                return parseFloat(p) || 0;
            }
            if (k === "est") return this.rowEst(r, r._level || 0);
            return this.rowNet(r);
        }
        return ((r.code || "") + " " + (r.name || "")).toLowerCase();
    }

    sortedItems(g) {
        const items = (g.items || []).slice();
        const k = this.state.treeSort.key;
        const d = this.state.treeSort.dir;
        const self = this;
        items.sort((a, b) => {
            let va, vb;
            if (k === "est") {
                va = self.rowEst(a, 0);
                vb = self.rowEst(b, 0);
            } else {
                va = self.sortVal(a, k);
                vb = self.sortVal(b, k);
            }
            if (va < vb) return -d;
            if (va > vb) return d;
            return 0;
        });
        return items;
    }

    canonUid(groupKey, pathIds) {
        return groupKey + ":" + pathIds.join("/");
    }

    async toggleSubBom(item, groupKey) {
        if (item._loading) return;
        item._loading = true;
        try {
            const nodeId = item._nodeId;
            if (item._expanded) {
                this.collapseNode(nodeId);
                item._expanded = false;
                return;
            }
            if (item._children && item._children.length) {
                item._expanded = true;
                this.showKids(item);
                return;
            }
            await this.loadSubRows(item, groupKey);
        } finally {
            item._loading = false;
        }
    }

    async loadSubRows(item, groupKey) {
        const net = this.rowNet(item);
        const key = this.canonUid(groupKey, [...item._path]) + "|" + net;
        let sub = this.subCache[key];
        if (!sub) {
            try {
                const res = await this.orm.call(PLAN_MODEL, "get_sub_bom_cost", [item.product_id, net, this.planId() || false]);
                sub = (res && res.items) || [];
                this.subCache[key] = sub;
                if (Object.keys(this.subCache).length > 500) this.subCache = { [key]: sub };
            } catch (e) {
                this.notify((e && e.message) || String(e), _t("Error"), "danger");
                return;
            }
        }
        if (!sub.length) {
            this.notify(_t("No sub-BOM."), _t("Info"), "info");
            return;
        }
        const pathSet = new Set(item._path.map(String));
        item._children = (sub || []).map((it) => {
            const child = {
                ...it,
                _nodeId: item._nodeId + "/" + it.product_id,
                _path: [...item._path, it.product_id],
                _level: (item._level || 0) + 1,
                _expanded: false,
                _hidden: false,
                _children: [],
                _isCycle: pathSet.has(String(it.product_id)),
                _group: groupKey,
            };
            this.nodeIndex.set(child._nodeId, child);
            return child;
        });
        item._expanded = true;
        this.expanded[item._nodeId] = true;
        this.showKids(item);
    }

    showKids(item) {
        item._expanded = true;
        for (const ch of item._children || []) {
            ch._hidden = false;
            if (ch._wasExpanded) {
                ch._wasExpanded = false;
                this.showKids(ch);
            }
        }
    }

    collapseNode(nodeId) {
        const node = this.findNode(nodeId);
        if (!node) return;
        node._expanded = false;
        const walk = (items) => {
            for (const ch of items) {
                ch._hidden = true;
                ch._expanded = false;
                if (ch._children) walk(ch._children);
            }
        };
        walk(node._children || []);
        for (const k of Object.keys(this.expanded)) {
            if (k === nodeId || k.startsWith(nodeId + "/")) delete this.expanded[k];
        }
    }

    findNode(nodeId) {
        const hit = this.nodeIndex.get(nodeId);
        if (hit) return hit;
        for (const g of this.state.treeGroups) {
            const walk = (items) => {
                for (const it of items) {
                    if (it._nodeId === nodeId) return it;
                    const f = it._children ? walk(it._children) : null;
                    if (f) return f;
                }
                return null;
            };
            const f = walk(g.items || []);
            if (f) return f;
        }
        return null;
    }

    async expandAll() {
        if (this.state.expanding) return;
        this.state.search = "";
        this.applyTreeSearchFilter();
        this.state.collapsedGroups = {};
        const topNets = {};
        for (const g of this.state.treeGroups) {
            for (const it of g.items || []) topNets[this.canonUid(g.key, [it.product_id])] = this.rowNet(it);
        }
        this.state.expanding = true;
        try {
            const res = await this.orm.call(PLAN_MODEL, "get_full_tree", [this.planId() || false, topNets, MAX_DEPTH]);
            this.applyFullTree(res);
            if (res && res.capped) this.notify(_t("Tree capped at 2000 nodes."), _t("Partially expanded"), "warning");
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        } finally {
            this.state.expanding = false;
        }
    }

    applyFullTree(res) {
        const trees = (res && res.trees) || {};
        for (const g of this.state.treeGroups) {
            const attach = (uid, level, path) => (trees[uid] || []).map((r) => {
                const cu = uid + "/" + r.product_id;
                const node = {
                    ...r,
                    _nodeId: g.key + ":" + cu.split(":")[1],
                    _path: [...path, r.product_id],
                    _level: level,
                    _expanded: false,
                    _hidden: true,
                    _children: [],
                    _group: g.key,
                };
                node._children = attach(cu, level + 1, node._path);
                if (node._children.length) {
                    node._expanded = true;
                    this.expanded[node._nodeId] = true;
                }
                this.nodeIndex.set(node._nodeId, node);
                return node;
            });
            for (const it of g.items || []) {
                const uid = this.canonUid(g.key, [it.product_id]);
                it._children = attach(uid, 1, [it.product_id]);
                if (it._children.length) {
                    it._expanded = true;
                    this.expanded[it._nodeId] = true;
                    this.showKids(it);
                }
            }
        }
    }

    collapseAll() {
        this.expanded = {};
        for (const g of this.state.treeGroups) {
            const walk = (items) => {
                for (const it of items) {
                    if ((it._level || 0) > 0) it._hidden = true;
                    it._expanded = false;
                    if (it._children) walk(it._children);
                }
            };
            walk(g.items || []);
        }
        this.applyTreeSearchFilter();
    }

    toggleGroup(key) {
        if (this.state.collapsedGroups[key]) delete this.state.collapsedGroups[key];
        else this.state.collapsedGroups[key] = true;
    }

    onTreeSearchInput(ev) {
        const q = (ev.target.value || "").trim().toLowerCase();
        this.state.search = q;
        this.state.searchDone = false;
        clearTimeout(this.searchTimer);
        if (q.length < 2) {
            this.state.searchLoading = false;
            this.state.searchMatches = [];
            this.applyTreeSearchFilter();
            return;
        }
        this.applyTreeSearchFilter();
        const token = ++this.state.searchToken;
        this.state.searchLoading = true;
        this.searchTimer = setTimeout(async () => {
            try {
                const res = await this.orm.call(PLAN_MODEL, "search_tree", [this.planId() || false, q]);
                if (token !== this.state.searchToken) return;
                this.state.searchMatches = (res && res.matches) || [];
                this.state.searchDone = true;
                await this.expandSearchPaths(token);
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.applyTreeSearchFilter();
            } catch (e) {
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.state.searchMatches = [];
                this.notify((e && e.message) || String(e), _t("Search failed"), "danger");
                this.applyTreeSearchFilter();
            }
        }, 350);
    }

    async expandSearchPaths(token) {
        for (const m of this.state.searchMatches || []) {
            if (token !== undefined && token !== this.state.searchToken) return;
            const ids = m.path_ids || [];
            for (let i = 0; i < ids.length - 1; i++) {
                if (token !== undefined && token !== this.state.searchToken) return;
                const nodeId = m.group_key + ":" + ids.slice(0, i + 1).join("/");
                const node = this.findNode(nodeId);
                if (!node) continue;
                if (!node._expanded) {
                    if (node._children && node._children.length) this.showKids(node);
                    else await this.loadSubRows(node, m.group_key);
                }
                if (token !== undefined && token !== this.state.searchToken) return;
            }
        }
    }

    matchName(r, q) {
        return (((r.code || "") + " " + (r.name || "")).toLowerCase().includes(q));
    }

    subtreeMatch(item, q) {
        if (this.matchName(item, q)) return true;
        for (const ch of item._children || []) {
            if (this.subtreeMatch(ch, q)) return true;
        }
        return false;
    }

    applyTreeSearchFilter() {
        const q = this.state.search;
        if (q && q.length >= 2 && this.state.searchDone) {
            const keep = {};
            for (const m of this.state.searchMatches || []) {
                const ids = m.path_ids || [];
                for (let l = 1; l <= ids.length; l++) keep[m.group_key + ":" + ids.slice(0, l).join("/")] = true;
            }
            for (const g of this.state.treeGroups) {
                const walk = (items) => {
                    for (const it of items) {
                        it._hidden = !keep[g.key + ":" + it._path.join("/")];
                        if (it._children) walk(it._children);
                    }
                };
                walk(g.items || []);
            }
            return;
        }
        for (const g of this.state.treeGroups) {
            const walk = (items, parentVisible) => {
                for (const it of items) {
                    if ((it._level || 0) === 0) {
                        it._hidden = q ? !this.subtreeMatch(it, q) : false;
                    } else {
                        it._hidden = !parentVisible || (q ? !this.subtreeMatch(it, q) : false);
                    }
                    if (it._children) walk(it._children, !it._hidden && it._expanded);
                }
            };
            walk(g.items || [], true);
        }
    }

    hasVisiblePlanRows() {
        for (const g of this.state.treeGroups) {
            if (this.state.collapsedGroups[g.key]) continue;
            const walk = (items) => {
                for (const it of items) {
                    if (!it._hidden) return true;
                    if (it._children && walk(it._children)) return true;
                }
                return false;
            };
            if (walk(g.items || [])) return true;
        }
        return false;
    }

    /* ---------------- export ---------------- */

    postForm(action, payload) {
        const form = document.createElement("form");
        form.method = "POST";
        form.action = action;
        form.target = "_blank";
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = "data";
        input.value = JSON.stringify(payload);
        form.appendChild(input);
        document.body.appendChild(form);
        form.submit();
        document.body.removeChild(form);
    }

    collectExportRows() {
        const rows = [];
        const q = this.state.search;
        for (const g of this.state.treeGroups) {
            if (this.state.collapsedGroups[g.key]) continue;
            rows.push({ is_header: true, code: "[" + g.title + "] BOM", group: g.title, gkey: g.key });
            for (const r of this.sortedItems(g)) {
                if (q && !this.subtreeMatch(r, q)) continue;
                rows.push({
                    group: g.title, gkey: g.key, pid: r.product_id, code: r.code, name: r.name,
                    level: 0, bom_qty: r.bom_qty, uom: r.uom,
                    tr: r.avail_tr, us: r.avail_us, avail: this.availTotal(r),
                    producible: r.producible, need: r.need, planned: this.rowNet(r),
                    seller: r.seller, source: r.last_company, last: r.last_price ? r.last_price + " " + (r.last_currency || "") : "",
                    usd: r.last_usd, date: r.last_date, rolled_usd: r.rolled_usd,
                    scratch_usd: r.scratch_usd, est_usd: this.rowEst(r, 0), breakdown: r.top_breakdown,
                });
                this.collectSubRows(rows, r, 1, q);
            }
        }
        return rows;
    }

    collectSubRows(rows, item, level, q) {
        if (!item._expanded) return;
        for (const ch of item._children || []) {
            if (q && !this.subtreeMatch(ch, q)) continue;
            rows.push({
                group: ch._group, gkey: ch._group, pid: ch.product_id, code: ch.code, name: ch.name,
                level, bom_qty: ch.bom_qty, uom: ch.uom,
                tr: ch.avail_tr, us: ch.avail_us, avail: this.availTotal(ch),
                producible: ch.producible, need: "", planned: this.rowNet(ch),
                seller: ch.seller, source: ch.last_company, last: "", usd: ch.last_usd, date: ch.last_date,
                rolled_usd: ch.rolled_usd, scratch_usd: ch.scratch_usd, est_usd: this.rowEst(ch, level), breakdown: "",
            });
            this.collectSubRows(rows, ch, level + 1, q);
        }
    }

    onExportTree(withCost, withCap) {
        const entry = (this.state.slots || []).find((s) => s.slot === this.state.activeSlot);
        const planName = (entry && entry.note) || (this.state.summary && this.state.summary.name) || "Plan";
        this.postForm("/matiamobility_planning/export_xlsx", {
            mode: "tree",
            plan_name: planName,
            tree_rows: this.collectExportRows(),
            kits: (this.state.summary && this.state.summary.kits) || [],
            combo: this.planCombos(),
            scratch_total: (this.state.summary && this.state.summary.scratch_total_usd) || 0,
            withCost: withCost ? 1 : 0,
            withCapacity: withCap ? 1 : 0,
        });
    }

    supplierV2(sup) {
        const groups = [];
        for (const sp of (sup && sup.suppliers) || []) {
            groups.push({ title: sp.seller_name || "", company: sp.company || "", cost: sp.total_usd || 0, items: sp.lines || [] });
        }
        return {
            v: 2,
            plan_name: (sup && sup.plan_name) || (this.state.summary && this.state.summary.name) || "",
            groups,
            total: (sup && sup.grand_total_usd) || 0,
            grand_rolled_usd: (sup && sup.grand_rolled_usd) || 0,
            unpriced_count: (sup && sup.unpriced_count) || 0,
            unsourced_count: (sup && sup.unsourced_count) || 0,
            fx_unverified_count: (sup && sup.fx_unverified_count) || 0,
            unknown_total_usd: (sup && sup.unknown_total_usd) || 0,
            unknown_count: (sup && sup.unknown_count) || 0,
            kits: (this.state.summary && this.state.summary.kits) || [],
            scratch_total: (this.state.summary && this.state.summary.scratch_total_usd) || 0,
        };
    }

    async withSupSummary(pid) {
        if (this.state.supSummary && this.state.supSummary.plan_id === pid) return this.state.supSummary;
        const res = await this.orm.call(PLAN_MODEL, "get_supplier_summary", [pid]);
        this.state.supSummary = res;
        return res;
    }

    planCombos() {
        const totals = {};
        for (const g of this.state.treeGroups || []) {
            let net = 0;
            for (const it of g.items || []) {
                const rv = parseFloat(it.retained_total_usd);
                net += it.hasOwnProperty("retained_total_usd") && !isNaN(rv) ? rv : parseFloat(it.rolled_total_usd) || 0;
            }
            totals[g.key] = net;
        }
        const base = (totals.base || 0) + (totals.screws || 0);
        return { full: Math.round(base + (totals.outdoor || 0) + (totals.seat || 0)), outdoor: Math.round(base + (totals.outdoor || 0)), seat: Math.round(base + (totals.seat || 0)) };
    }

    async onExportSupplierOnly(withCost, withCap) {
        const pid = this.planId();
        if (!pid) return;
        try {
            const sup = await this.withSupSummary(pid);
            this.postForm("/matiamobility_planning/export_xlsx", {
                mode: "supplier",
                supplier: this.supplierV2(sup),
                withCost: withCost ? 1 : 0,
                withCapacity: withCap ? 1 : 0,
            });
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    onExportCost(withCap) {
        this.postForm("/matiamobility_planning/export_xlsx", {
            plan_name: (this.state.summary && this.state.summary.name) || "Cost",
            mode: "cost_only",
            withCost: 1,
            withCapacity: withCap ? 1 : 0,
        });
    }

    onExportCapacityOnly() {
        this.postForm("/matiamobility_planning/export_xlsx", { mode: "capacity_only" });
    }

    async onExportPlanSupplier(withCost, withCap) {
        const pid = this.planId();
        if (!pid) return;
        const entry = (this.state.slots || []).find((s) => s.slot === this.state.activeSlot);
        const planName = (entry && entry.note) || (this.state.summary && this.state.summary.name) || "";
        try {
            const sup = await this.withSupSummary(pid);
            this.postForm("/matiamobility_planning/export_xlsx", {
                plan_name: planName,
                mode: "plan_supplier",
                tree_rows: this.collectExportRows(),
                kits: (this.state.summary && this.state.summary.kits) || [],
                combo: this.planCombos(),
                scratch_total: (this.state.summary && this.state.summary.scratch_total_usd) || 0,
                supplier: this.supplierV2(sup),
                withCost: withCost ? 1 : 0,
                withCapacity: withCap ? 1 : 0,
            });
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    async exportSlotsCollect(slots, withSupplier, withCost, withCap) {
        if (this.state.exporting || !this.state.summary) return;
        this.state.exporting = true;
        const orig = this.state.activeSlot;
        const notes = {};
        for (const s of this.state.slots || []) notes[s.slot] = s.note || "";
        const plans = [];
        const failed = [];
        this.notify(_t("Collecting %(n)s slots...", { n: slots.length }), _t("Export"), "info");
        try {
            for (const s of slots) {
                try {
                    const res = await this.orm.call(PLAN_MODEL, "load_slot", [s]);
                    this.applySummary(res);
                    this.state.collapsedGroups = {};
                    const topNets = {};
                    for (const g of this.state.treeGroups) {
                        for (const r of g.items || []) topNets[g.key + ":" + r.product_id] = this.rowNet(r);
                    }
                    const pid = this.planId() || false;
                    const full = await this.orm.call(PLAN_MODEL, "get_full_tree", [pid, topNets, MAX_DEPTH]);
                    this.applyFullTree(full);
                    let sup = null;
                    if (withSupplier && pid) {
                        try {
                            sup = this.supplierV2(await this.withSupSummary(pid));
                        } catch (e) {
                            sup = null;
                        }
                    }
                    plans.push({
                        slot: s,
                        name: notes[s] || (this.state.summary && this.state.summary.name) || "",
                        combo: this.planCombos(),
                        scratch_total: (this.state.summary && this.state.summary.scratch_total_usd) || 0,
                        kits: (this.state.summary && this.state.summary.kits) || [],
                        tree_rows: this.collectExportRows(),
                        supplier: sup,
                    });
                } catch (e) {
                    failed.push(s);
                    this.notify(_t("Slot %(s)s: %(err)s", { s: s, err: (e && e.message) || String(e) }), _t("Error"), "danger");
                }
            }
        } finally {
            try {
                const res = await this.orm.call(PLAN_MODEL, "load_slot", [orig]);
                this.applySummary(res);
            } catch (e) {
                this.notify((e && e.message) || String(e), _t("Error"), "danger");
            }
            this.state.exporting = false;
        }
        if (failed.length) {
            this.notify(_t("Slots failed: %(items)s — export cancelled, nothing posted.", { items: failed.join(", ") }), _t("Incomplete"), "warning");
            return;
        }
        if (plans.length === 1 && !withSupplier) {
            const p = plans[0];
            this.postForm("/matiamobility_planning/export_xlsx", {
                plan_name: p.name, mode: "tree", tree_rows: p.tree_rows, kits: p.kits,
                combo: p.combo, scratch_total: p.scratch_total,
                withCost: withCost ? 1 : 0, withCapacity: withCap ? 1 : 0,
            });
        } else if (plans.length === 1 && withSupplier) {
            const p = plans[0];
            this.postForm("/matiamobility_planning/export_xlsx", {
                plan_name: p.name, mode: "plan_supplier", tree_rows: p.tree_rows, kits: p.kits,
                combo: p.combo, scratch_total: p.scratch_total, supplier: p.supplier,
                withCost: withCost ? 1 : 0, withCapacity: withCap ? 1 : 0,
            });
        } else if (plans.length) {
            this.postForm("/matiamobility_planning/export_xlsx", {
                mode: "slots", plans,
                withCost: withCost ? 1 : 0, withCapacity: withCap ? 1 : 0,
            });
        }
    }

    async onExportPlanPopup() {
        if (!this.state.summary) return;
        let dirtyMsg = null;
        if (this.state.dirtyNeeds || this.state.dirtySlotNote) {
            dirtyMsg = _t("Unsaved Needed/description changes are NOT included for other slots - Save first.");
        }
        let slots = this.state.slots || [];
        let canAdmin = false;
        try {
            const res = await this.orm.call(PLAN_MODEL, "get_slot_list", []);
            slots = (res && res.slots) || slots;
            canAdmin = !!(res && res.can_export_admin);
        } catch (e) {
            void e;
        }
        this.dialog.add(ExportDialog, {
            slots,
            activeSlot: this.state.activeSlot,
            dirtyMsg,
            preselectCapacity: false,
            canExportAdmin: !!canAdmin,
            supplierNeedsSlot: false,
            onExport: (sel, withSup, withCost, withCap) => {
                if (!sel.length && !withSup && !withCost && !withCap) return;
                if (!sel.length) {
                    if (withSup) this.onExportSupplierOnly(withCost, withCap);
                    else if (withCap && !withCost) this.onExportCapacityOnly();
                    else this.onExportCost(withCap);
                    return;
                }
                if (sel.length === 1 && sel[0] === this.state.activeSlot) {
                    if (withSup) this.onExportPlanSupplier(withCost, withCap);
                    else this.onExportTree(withCost, withCap);
                    return;
                }
                this.exportSlotsCollect(sel, withSup, withCost, withCap);
            },
        });
    }

    /* ---------------- tab 2: suppliers ---------------- */

    async fetchSupSummary() {
        const pid = this.planId();
        if (!pid) return;
        try {
            const res = await this.orm.call(PLAN_MODEL, "get_supplier_summary", [pid]);
            this.state.supSummary = res;
            this.state.canCreateDocs = !!res.can_create_docs;
            this.state.planLocked = this.isLockedState(res.release_state);
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    toggleSup(sellerId, companyId) {
        const k = sellerId + ":" + companyId;
        if (this.state.expandedSup[k]) delete this.state.expandedSup[k];
        else this.state.expandedSup[k] = true;
    }

    toggleSupGroup(company) {
        if (this.state.collapsedSupGroups[company]) delete this.state.collapsedSupGroups[company];
        else this.state.collapsedSupGroups[company] = true;
    }

    openPo(poid) {
        if (!poid) return;
        window.open("/web#id=" + poid + "&model=purchase.order&view_type=form", "_blank");
    }

    async createRfq(sellerId, companyId) {
        if (!this.state.canCreateDocs || this.state.planLocked) {
            if (this.state.pendingRfq) this.state.pendingRfq = null;
            this.notify(this.state.planLocked ? _t("Plan is released and locked.") : _t("Admin only."), _t("Not allowed"), "warning");
            return;
        }
        const pid = this.planId();
        if (!pid) return;
        this.state.pendingRfq = null;
        try {
            const res = await this.orm.call(PLAN_MODEL, "action_create_supplier_rfq", [pid, sellerId, companyId, false]);
            if (res && res.needs_confirm) {
                this.state.pendingRfq = { sellerId, companyId, existing: res.existing || [], updatable: res.updatable || [], message: res.message };
            } else {
                if (res && res.supplier_summary) {
                    this.state.supSummary = res.supplier_summary;
                    this.state.canCreateDocs = !!res.supplier_summary.can_create_docs;
                }
                const names = [];
                for (const c of (res && res.created) || []) names.push(c.name || ("#" + c.id));
                for (const u of (res && res.updated) || []) names.push(u.name || ("#" + u.id));
                this.notify(names.length ? _t("Draft RFQ(s): %(items)s", { items: names.join(", ") }) : _t("Draft RFQ(s) created."), _t("RFQs created"), "success");
            }
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    cancelRfq() {
        this.state.pendingRfq = null;
    }

    async confirmRfq(create) {
        const p = this.state.pendingRfq;
        if (!p) return;
        if (!this.state.canCreateDocs || this.state.planLocked) {
            this.state.pendingRfq = null;
            this.notify(this.state.planLocked ? _t("Plan is released and locked.") : _t("Admin only."), _t("Not allowed"), "warning");
            return;
        }
        const pid = this.planId();
        try {
            const res = await this.orm.call(PLAN_MODEL, "action_create_supplier_rfq", [pid, p.sellerId, p.companyId, true, create ? "create" : "update"]);
            this.state.pendingRfq = null;
            if (res && res.supplier_summary) {
                this.state.supSummary = res.supplier_summary;
                this.state.canCreateDocs = !!res.supplier_summary.can_create_docs;
            }
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    async createMo(lineId) {
        if (!this.state.canCreateDocs || this.state.planLocked) {
            this.notify(this.state.planLocked ? _t("Plan is released and locked.") : _t("Admin only."), _t("Not allowed"), "warning");
            return;
        }
        const pid = this.planId();
        if (!pid) return;
        try {
            const res = await this.orm.call(PLAN_MODEL, "action_create_mos", [pid, [lineId]]);
            if (res && res.supplier_summary) {
                this.state.supSummary = res.supplier_summary;
                this.state.canCreateDocs = !!res.supplier_summary.can_create_docs;
            }
            const skipped = (res && res.skipped) || [];
            const created = (res && res.created) || [];
            if (!created.length && skipped.length) {
                this.notify(skipped.map((s) => s.reason).join("; "), _t("Skipped"), "warning");
            }
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    /* ---------------- tab 3: release ---------------- */

    async openRelease() {
        const pid = this.planId();
        if (!pid) return;
        try {
            if (this.isLocked()) {
                this.state.releaseData = await this.orm.call(PLAN_MODEL, "get_release_tracking", [pid, this.state.relAttentionOnly]);
                this.state.releaseData.mode = "tracking";
            } else {
                this.state.releaseData = await this.orm.call(PLAN_MODEL, "get_release_preview", [pid]);
                this.state.releaseData.mode = "preview";
                this.state.relChecked = {};
                this.state.relMinChoice = {};
                for (const m of this.state.releaseData.mo_eligible || []) this.state.relChecked[m.line_id] = true;
            }
        } catch (e) {
            this.state.releaseData = { mode: "error", error: (e && e.message) || String(e) };
        }
    }

    async refreshRelease() {
        this.state.releaseData = null;
        await this.openRelease();
    }

    toggleRelCheck(lineId, ev) {
        if (ev.target.checked) this.state.relChecked[lineId] = true;
        else delete this.state.relChecked[lineId];
    }

    setMinChoice(lineId, choice) {
        if (choice === "as_is") delete this.state.relMinChoice[lineId];
        else this.state.relMinChoice[lineId] = choice;
    }

    onAttentionInput(ev) {
        this.state.relAttentionOnly = ev.target.checked;
        this.refreshRelease();
    }

    async confirmRelease() {
        const pid = this.planId();
        if (!pid) return;
        const moLines = Object.keys(this.state.relChecked).map((k) => parseInt(k, 10)).filter((v) => v);
        const mode = this.state.relMode || "update";
        const minChoices = Object.assign({}, this.state.relMinChoice || {});
        this.dialog.add(ConfirmDialog, {
            title: _t("Release plan?"),
            message: _t("Create RFQs and MOs for the open lines and lock the plan?"),
            okLabel: _t("Release"),
            onOk: async () => {
                try {
                    const res = await this.orm.call(PLAN_MODEL, "action_release_confirm", [pid, mode, moLines, minChoices]);
                    this.state.releaseData = null;
                    await this.fetchStartup();
                    await this.openRelease();
                    const parts = [];
                    for (const n of (res.rfq_created || []).concat(res.rfq_updated || [])) parts.push(n);
                    for (const n of (res.mo_created || []).concat(res.mo_relinked || [])) parts.push(n);
                    this.notify(_t("Plan released (rev %(rev)s). %(items)s", { rev: res.rev, items: parts.length ? parts.join(", ") : "" }), _t("Released"), "success");
                } catch (e) {
                    this.notify((e && e.message) || String(e), _t("Error"), "danger");
                }
            },
        });
    }

    async confirmDocs() {
        const pid = this.planId();
        if (!pid) return;
        this.dialog.add(ConfirmDialog, {
            title: _t("Confirm all drafts?"),
            message: _t("Confirm every draft RFQ of this release? This sends the orders to suppliers."),
            okLabel: _t("Confirm all"),
            onOk: async () => {
                try {
                    const res = await this.orm.call(PLAN_MODEL, "action_release_confirm_docs", [pid]);
                    await this.refreshRelease();
                    const failed = res.failed || [];
                    const failPart = failed.length ? _t(" — failed: %(items)s", { items: failed.join("; ") }) : "";
                    this.notify(
                        _t("Confirmed: %(items)s%(fail)s", { items: (res.confirmed || []).join(", "), fail: failPart }),
                        failed.length ? _t("Partially confirmed") : _t("Confirm RFQs"),
                        failed.length ? "warning" : "success"
                    );
                } catch (e) {
                    this.notify((e && e.message) || String(e), _t("Error"), "danger");
                }
            },
        });
    }

    unrelease() {
        const pid = this.planId();
        if (!pid) return;
        this.dialog.add(PromptDialog, {
            title: _t("Open for revision"),
            message: _t("Reason (optional):"),
            placeholder: "",
            okLabel: _t("Revise"),
            onOk: async (reason) => {
                try {
                    await this.orm.call(PLAN_MODEL, "action_release_unrelease", [pid, reason || false]);
                    this.state.releaseData = null;
                    await this.fetchStartup();
                    await this.openRelease();
                } catch (e) {
                    this.notify((e && e.message) || String(e), _t("Error"), "danger");
                }
            },
        });
    }

    async closeRelease() {
        const pid = this.planId();
        if (!pid) return;
        try {
            await this.orm.call(PLAN_MODEL, "action_release_close", [pid]);
            this.state.releaseData = null;
            await this.fetchStartup();
            await this.openRelease();
        } catch (e) {
            this.notify((e && e.message) || String(e), _t("Error"), "danger");
        }
    }

    gotoSup() {
        this.showTab(2);
    }

    trackStatusLabel(code) {
        const map = {
            no_mo: _t("No MO"), mo_draft: _t("MO draft"), mo_open: _t("MO open"), mo_done: _t("MO done"),
            mo_cancelled: _t("MO cancelled"), no_rfq: _t("No RFQ"), rfq_draft: _t("RFQ draft"),
            rfq_sent: _t("RFQ sent"), po_confirmed: _t("PO confirmed"), po_cancelled: _t("PO cancelled"),
            no_need: _t("No order"), unknown: _t("Unknown"),
        };
        return map[code] || code;
    }
}

registry.category("actions").add("matiamobility_planning.plan", PlanDashboard);
