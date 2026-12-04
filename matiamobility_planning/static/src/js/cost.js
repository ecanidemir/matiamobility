/** @odoo-module **/
/* Product Cost dashboard (Owl2). Rewrite of the Odoo 15 AbstractAction.
 *
 * Tab 1 Cost: live bottom-up rolled USD per 1-device set.
 * Tab 2 Prices: quantity-free global manual price list with dirty-tracked
 * edits, bulk actions, CSV roundtrip. English-only, no translations.
 */
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { ExportDialog } from "./export_dialog";

const COST_MODEL = "matiamobility.planning.cost";
const PLAN_MODEL = "matiamobility.planning.plan";
const MAX_DEPTH = 6;

export class ConfirmDialog extends Component {
    static template = "matiamobility_planning.ConfirmDialog";
    static components = { Dialog };
    static props = ["title", "message", "okLabel", "onOk", "close"];

    confirm() {
        this.doConfirm();
    }

    async doConfirm() {
        try {
            await this.props.onOk();
        } finally {
            this.props.close();
        }
    }
}

export class CostDashboard extends Component {
    static template = "matiamobility_planning.Cost";
    static components = { ConfirmDialog };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = useState({
            activeTab: 1,
            costData: null,
            costLoaded: false,
            costSort: { key: "part", dir: 1 },
            collapsedGroups: {},
            search: "",
            searchToken: 0,
            searchMatches: [],
            searchDone: false,
            searchLoading: false,
            costExpanding: false,
            priceRows: [],
            priceCount: 0,
            priceOverrideCount: 0,
            priceLoaded: false,
            priceSel: {},
            priceFilters: { part: "", type: "", seller: "", last: "", usd: "", date: "", std: "", corr: "", loc: "" },
            priceSort: { key: "part", dir: 1 },
            priceDrafts: {},
            loading: true,
        });
        this.subCache = {};
        this.expanded = {};
        this.searchTimer = null;
        onWillUnmount(() => clearTimeout(this.searchTimer));
        onWillStart(async () => {
            await this.fetchCost();
            this.state.loading = false;
        });
    }

    notify(message, title, type) {
        this.notification.add(message, { title: title || _t("Error"), type: type || "danger" });
    }

    /* ---------------- tab 1: cost tree ---------------- */

    async fetchCost() {
        try {
            const res = await this.orm.call(COST_MODEL, "get_cost_tree", []);
            this.state.costData = res || { groups: [], combos: {} };
            this.state.costLoaded = true;
            this.expanded = {};
            this.subCache = {};
            this.prepareCostRows();
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    onRecalculate() {
        this.fetchCost();
        if (this.state.priceLoaded) this.fetchPrices();
    }

    prepareCostRows() {
        for (const g of this.state.costData.groups || []) {
            for (const it of g.items || []) {
                it._nodeId = "c-" + g.key + "-" + it.product_id;
                it._path = "";
                it._level = 0;
                it._expanded = false;
                it._hidden = false;
                it._children = [];
            }
        }
    }

    costGroupByKey(key) {
        return ((this.state.costData && this.state.costData.groups) || []).find((g) => g.key === key) || null;
    }

    costSortVal(r, k) {
        if (k === "usage") return parseFloat(r.usage) || 0;
        if (k === "cost") return parseFloat(r.ext_usd) || 0;
        if (k === "unit") return parseFloat(r.unit_usd) || 0;
        return ((r.code || "") + " " + (r.name || "")).toLowerCase();
    }

    onCostSort(col) {
        if (this.state.costSort.key === col) {
            this.state.costSort.dir *= -1;
        } else {
            this.state.costSort = { key: col, dir: 1 };
        }
    }

    sortedGroupItems(g) {
        const items = (g.items || []).slice();
        const k = this.state.costSort.key;
        const d = this.state.costSort.dir;
        const self = this;
        items.sort((a, b) => {
            const va = self.costSortVal(a, k);
            const vb = self.costSortVal(b, k);
            if (va < vb) return -d;
            if (va > vb) return d;
            return 0;
        });
        return items;
    }

    fmtNum(v, dec) {
        if (v === undefined || v === null || v === "") return "";
        const n = parseFloat(v);
        if (isNaN(n)) return v;
        return n.toLocaleString(undefined, { minimumFractionDigits: dec || 0, maximumFractionDigits: dec !== undefined ? dec : 2 });
    }

    fmtQty(v) {
        if (v === undefined || v === null || v === "") return "";
        const n = parseFloat(v);
        if (isNaN(n)) return v;
        const r2 = Math.round(n * 100) / 100;
        if (Math.abs(r2 - Math.round(r2)) < 1e-9) {
            return Math.round(r2).toLocaleString(undefined, { minimumFractionDigits: 0, maximumFractionDigits: 0 });
        }
        return r2.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    plainName(code, name) {
        let n = (name || "").toString();
        if (code) {
            const prefix = "[" + code + "]";
            if (n.indexOf(prefix) === 0) n = n.slice(prefix.length).replace(/^\s+/, "");
        } else {
            n = n.replace(/^\[[^\]]+\]\s*/, "");
        }
        return n;
    }

    subCacheKey(pid, path) {
        return pid + "|" + (path || "");
    }

    async toggleCostSub(item, gkey, chain, path) {
        if (item._loading) return;
        const nodeKey = item.product_id + "|" + path + "|" + chain;
        if (this.expanded[nodeKey]) {
            this.collapseCostNode(path ? path + "," + item.product_id : String(item.product_id));
            delete this.expanded[nodeKey];
            item._expanded = false;
            return;
        }
        const key = this.subCacheKey(item.product_id, path);
        if (this.subCache[key]) {
            this.renderCostChildren(item, this.subCache[key], gkey, chain, path);
            return;
        }
        item._loading = true;
        const pathArr = path ? String(path).split(",").map((x) => parseInt(x, 10)).filter((x) => x > 0) : [];
        try {
            const res = await this.orm.call(COST_MODEL, "get_sub_bom_cost", [item.product_id, 1.0, pathArr]);
            const items = (res && res.items) || [];
            if (!items.length) {
                item._hasChildren = false;
                this.notify(_t("No sub-BOM."), _t("Info"), "info");
                return;
            }
            this.subCache[key] = items;
            if (Object.keys(this.subCache).length > 500) this.subCache = { [key]: items };
            this.renderCostChildren(item, items, gkey, chain, path);
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        } finally {
            item._loading = false;
        }
    }

    renderCostChildren(item, items, gkey, chain, path) {
        const nodeKey = item.product_id + "|" + path + "|" + chain;
        this.expanded[nodeKey] = true;
        item._expanded = true;
        const level = (item._level || 0) + 1;
        const childPath = path ? path + "," + item.product_id : String(item.product_id);
        item._children = (items || []).map((it) => {
            const scaled = (parseFloat(it.usage_per_parent) || 0) * chain;
            return {
                ...it,
                _scaled: scaled,
                _ext: (parseFloat(it.unit_usd) || 0) * scaled,
                _nodeId: item._nodeId + "/" + it.product_id,
                _path: childPath,
                _chain: scaled,
                _level: level,
                _expanded: false,
                _hidden: true,
                _children: [],
                _group: gkey,
            };
        });
        item._hasChildren = item._children.length > 0;
        this.showCostChildren(item);
    }

    showCostChildren(item) {
        item._expanded = true;
        for (const ch of item._children || []) {
            ch._hidden = false;
            if (ch._wasExpanded) {
                ch._wasExpanded = false;
                this.showCostChildren(ch);
            }
        }
    }

    collapseCostNode(prefix) {
        for (const grp of this.state.costData.groups || []) {
            const walk = (items) => {
                for (const it of items) {
                    const p = it._path || "";
                    if (p === prefix || p.indexOf(prefix + ",") === 0) {
                        it._hidden = true;
                        it._wasExpanded = it._expanded;
                        it._expanded = false;
                    }
                    if (it._children) walk(it._children);
                }
            };
            walk(grp.items || []);
        }
        for (const k of Object.keys(this.expanded)) {
            const epath = k.split("|")[1] || "";
            if (epath === prefix || epath.indexOf(prefix + ",") === 0) delete this.expanded[k];
        }
    }

    async expandAllCost() {
        if (this.state.costExpanding) return;
        this.state.costExpanding = true;
        const fails = [];
        try {
            for (let pass = 0; pass < MAX_DEPTH; pass++) {
                const jobs = [];
                const collect = (items, gkey) => {
                    for (const it of items) {
                        if (it._hidden || !it.has_bom || it.is_cycle) continue;
                        if ((it._level || 0) >= MAX_DEPTH) continue;
                        const nodeKey = it.product_id + "|" + (it._path || "") + "|" + (it._chain ?? it.usage ?? 0);
                        if (!this.expanded[nodeKey] && !(it._children && it._children.length)) {
                            jobs.push({ it, gkey, nodeKey });
                        } else if (this.expanded[nodeKey] && it._children) {
                            collect(it._children, gkey);
                        }
                    }
                };
                for (const g of this.state.costData.groups || []) {
                    if (this.state.collapsedGroups[g.key]) continue;
                    collect(g.items || [], g.key);
                }
                if (!jobs.length) break;
                const CHUNK = 5;
                for (let i = 0; i < jobs.length; i += CHUNK) {
                    await Promise.all(
                        jobs.slice(i, i + CHUNK).map(({ it, gkey, nodeKey }) => (async () => {
                            const pathArr = it._path ? String(it._path).split(",").map((x) => parseInt(x, 10)).filter((x) => x > 0) : [];
                            try {
                                const res = await this.orm.call(COST_MODEL, "get_sub_bom_cost", [it.product_id, 1.0, pathArr]);
                                const items = (res && res.items) || [];
                                if (!items.length) return;
                                const ck = this.subCacheKey(it.product_id, it._path);
                                this.subCache[ck] = items;
                                if (Object.keys(this.subCache).length > 500) this.subCache = { [ck]: items };
                                this.expanded[nodeKey] = true;
                                this.renderCostChildren(it, items, gkey, it._chain ?? it.usage ?? 0, it._path || "");
                            } catch (e) {
                                fails.push(it.product_id);
                            }
                        })())
                    );
                }
            }
        } finally {
            this.state.costExpanding = false;
        }
        if (fails.length) {
            this.notify(_t("%(n)s branch(es) could not be loaded.", { n: fails.length }), _t("Partially expanded"), "warning");
        } else {
            this.notify(_t("All available sub-assembly BOMs have been expanded."), _t("Expanded"), "success");
        }
    }

    collapseAllCost() {
        this.expanded = {};
        for (const grp of this.state.costData.groups || []) {
            const walk = (items) => {
                for (const it of items) {
                    if ((it._level || 0) > 0) it._hidden = true;
                    it._wasExpanded = it._expanded;
                    it._expanded = false;
                    if (it._children) walk(it._children);
                }
            };
            walk(grp.items || []);
        }
    }

    toggleCostGroup(key) {
        if (this.state.collapsedGroups[key]) delete this.state.collapsedGroups[key];
        else this.state.collapsedGroups[key] = true;
    }

    /* ----- cost search ----- */

    onTreeSearchInput(ev) {
        const q = (ev.target.value || "").trim().toLowerCase();
        this.state.search = q;
        this.state.searchDone = false;
        clearTimeout(this.searchTimer);
        if (q.length < 2 || !this.state.costLoaded) {
            this.state.searchLoading = false;
            this.state.searchMatches = [];
            this.applyCostSearchFilter();
            return;
        }
        this.applyCostSearchFilter();
        const token = ++this.state.searchToken;
        this.state.searchLoading = true;
        this.searchTimer = setTimeout(async () => {
            try {
                const res = await this.orm.call(COST_MODEL, "search_tree", [q]);
                if (token !== this.state.searchToken) return;
                this.state.searchMatches = (res && res.matches) || [];
                this.state.searchDone = true;
                await this.expandCostSearchPaths(token);
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.applyCostSearchFilter();
            } catch (e) {
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.state.searchMatches = [];
                this.notify((e && e.message) || String(e), _t("Search failed"));
                this.applyCostSearchFilter();
            }
        }, 350);
    }

    async expandCostSearchPaths(token) {
        for (const m of this.state.searchMatches || []) {
            if (token !== undefined && token !== this.state.searchToken) return;
            await this.expandCostPath(m.group_key, m.path_ids || [], token);
            if (token !== undefined && token !== this.state.searchToken) return;
        }
    }

    async expandCostPath(groupKey, ids, token) {
        for (let i = 0; i < ids.length - 1; i++) {
            if (token !== undefined && token !== this.state.searchToken) return;
            const pid = ids[i];
            const path = ids.slice(0, i).join(",");
            const node = this.findCostNode(groupKey, pid, path);
            if (!node || !node.has_bom) continue;
            const nodeKey = pid + "|" + path + "|" + (node._chain ?? node.usage ?? 0);
            if (this.expanded[nodeKey]) continue;
            const key = this.subCacheKey(pid, path);
            let items = this.subCache[key];
            if (!items) {
                const pathArr = path ? path.split(",").map((x) => parseInt(x, 10)).filter((x) => x > 0) : [];
                try {
                    const res = await this.orm.call(COST_MODEL, "get_sub_bom_cost", [pid, 1.0, pathArr]);
                    if (token !== undefined && token !== this.state.searchToken) return;
                    items = (res && res.items) || [];
                    this.subCache[key] = items;
                } catch (e) {
                    continue;
                }
            }
            this.expanded[nodeKey] = true;
            this.renderCostChildren(node, items, groupKey, node._chain ?? node.usage ?? 0, path);
        }
    }

    findCostNode(groupKey, pid, path) {
        const grp = this.costGroupByKey(groupKey);
        if (!grp) return null;
        const walk = (items) => {
            for (const it of items) {
                if (it.product_id === pid && (it._path || "") === path) return it;
                const found = it._children ? walk(it._children) : null;
                if (found) return found;
            }
            return null;
        };
        return walk(grp.items || []);
    }

    applyCostSearchFilter() {
        const q = this.state.search;
        if (q && q.length >= 2 && this.state.searchDone) {
            const keep = {};
            for (const m of this.state.searchMatches || []) {
                const ids = m.path_ids || [];
                for (let l = 1; l <= ids.length; l++) keep[m.group_key + ":" + ids.slice(0, l).join(",")] = true;
            }
            for (const grp of this.state.costData.groups || []) {
                const walk = (items, prefix) => {
                    for (const it of items) {
                        const full = prefix ? prefix + "," + it.product_id : String(it.product_id);
                        it._hidden = !keep[grp.key + ":" + full];
                        if (it._children) walk(it._children, full);
                    }
                };
                walk(grp.items || [], "");
            }
            return;
        }
        for (const grp of this.state.costData.groups || []) {
            const walk = (items, parentVisible) => {
                for (const it of items) {
                    if ((it._level || 0) === 0) {
                        it._hidden = q ? !((it.code || "") + " " + (it.name || "")).toLowerCase().includes(q) : false;
                    } else {
                        it._hidden = !parentVisible || (q ? !((it.code || "") + " " + (it.name || "")).toLowerCase().includes(q) : false);
                    }
                    if (it._children) walk(it._children, !it._hidden && it._expanded);
                }
            };
            walk(grp.items || [], true);
        }
    }

    hasVisibleCostRows() {
        for (const g of (this.state.costData && this.state.costData.groups) || []) {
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

    /* ----- cost export ----- */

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

    onExportExcel() {
        const groups = (this.state.costData && this.state.costData.groups) || [];
        if (!groups.length) {
            this.notify(_t("The cost tree is still loading."), _t("Nothing to export"), "warning");
            return;
        }
        const payload = { combos: this.state.costData.combos || {}, groups: [] };
        const pushSubs = (out, pid, chain, path, level) => {
            const key = this.subCacheKey(pid, path);
            const items = this.subCache[key] || [];
            for (const it of items) {
                const scaled = (parseFloat(it.usage_per_parent) || 0) * chain;
                out.push({
                    code: it.code, name: it.name, usage: scaled, uom: it.uom,
                    unit_usd: it.unit_usd, ext_usd: (parseFloat(it.unit_usd) || 0) * scaled, level,
                });
                const childPath = path ? path + "," + pid : String(pid);
                const childOpen = Object.keys(this.expanded).some((k) => k.indexOf(it.product_id + "|" + childPath + "|") === 0);
                if (childOpen && level < 8) pushSubs(out, it.product_id, scaled, childPath, level + 1);
            }
        };
        for (const g of groups) {
            const out = { key: g.key, title: g.title, set_total: g.set_total, items: [] };
            for (const r of this.sortedGroupItems(g)) {
                out.items.push({ code: r.code, name: r.name, usage: r.usage, uom: r.uom, unit_usd: r.unit_usd, ext_usd: r.ext_usd, level: 0 });
                const isOpen = Object.keys(this.expanded).some((k) => k === r.product_id + "||" + (parseFloat(r.usage) || 0));
                if (isOpen) pushSubs(out.items, r.product_id, parseFloat(r.usage) || 0, "", 1);
            }
            payload.groups.push(out);
        }
        this.postForm("/matiamobility_planning/cost/export_xlsx", payload);
    }

    async onExportPopup() {
        let slots = [];
        let canAdmin = false;
        try {
            const res = await this.orm.call(PLAN_MODEL, "get_slot_list", []);
            slots = (res && res.slots) || [];
            canAdmin = !res || res.can_export_admin !== false;
        } catch (e) {
            slots = [];
            canAdmin = false;
        }
        this.dialog.add(ExportDialog, {
            slots,
            activeSlot: null,
            dirtyMsg: null,
            preselectCapacity: false,
            canExportAdmin: !!canAdmin,
            supplierNeedsSlot: true,
            onExport: (sel, withSup, withCost, withCap) => {
                if (!sel.length && !withSup && !withCost && !withCap) return;
                if (!sel.length) {
                    if (withSup) {
                        this.notify(_t("Select at least one study slot for Suppliers."), _t("No slot selected"), "warning");
                    } else if (withCost) {
                        this.postExcelCostCap(withCap);
                    } else {
                        this.postExcelCapacityOnly();
                    }
                    return;
                }
                this.postForm("/matiamobility_planning/export_xlsx", {
                    mode: "cost_slots",
                    slots: sel,
                    withSupplier: withSup,
                    withCost,
                    withCapacity: withCap,
                });
            },
        });
    }

    postExcelCostCap(withCap) {
        if (!withCap) {
            this.onExportExcel();
            return;
        }
        this.postForm("/matiamobility_planning/export_xlsx", { mode: "cost_only", withCost: 1, withCapacity: 1 });
    }

    postExcelCapacityOnly() {
        this.postForm("/matiamobility_planning/export_xlsx", { mode: "capacity_only" });
    }

    openProduct(pid) {
        if (!pid) return;
        window.open("/web#id=" + pid + "&model=product.product&view_type=form", "_blank");
    }

    /* ---------------- tab 2: prices ---------------- */

    showTab(n) {
        this.state.activeTab = n;
        if (n === 2 && !this.state.priceLoaded) this.fetchPrices();
    }

    async fetchPrices() {
        try {
            const res = await this.orm.call(COST_MODEL, "get_prices", []);
            this.state.priceRows = (res && res.items) || [];
            this.state.priceCount = (res && res.count) || this.state.priceRows.length;
            this.state.priceOverrideCount = (res && res.override_count) || 0;
            this.state.priceLoaded = true;
            const keep = {};
            for (const r of this.state.priceRows) {
                if (this.state.priceSel[r.product_id]) keep[r.product_id] = true;
            }
            this.state.priceSel = keep;
            this.state.priceDrafts = {};
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    get filteredPrices() {
        const f = this.state.priceFilters;
        const part = (f.part || "").toLowerCase();
        const seller = (f.seller || "").toLowerCase();
        const last = (f.last || "").toLowerCase();
        const usd = (f.usd || "").toLowerCase();
        const date = (f.date || "").toLowerCase();
        const corr = (f.corr || "").toLowerCase();
        let rows = this.state.priceRows.filter((r) => {
            if (part && (((r.code || "") + " " + (r.name || "")).toLowerCase().indexOf(part) < 0)) return false;
            if (f.type && (r.route || "") !== f.type) return false;
            if (seller && (r.seller || "").toLowerCase().indexOf(seller) < 0) return false;
            if (last && ((r.last_price || "") + " " + (r.last_currency || "")).toLowerCase().indexOf(last) < 0) return false;
            if (usd && String(r.last_usd || "").indexOf(usd) < 0) return false;
            if (date && (r.last_date || "").toLowerCase().indexOf(date) < 0) return false;
            if (f.std) {
                let stdHay = String(r.std_usd_display || "");
                if (r.std_needs_location) stdHay += " location needed";
                if (stdHay.toLowerCase().indexOf(f.std.toLowerCase()) < 0) return false;
            }
            if (corr && String(r.corrected_display ?? r.corrected ?? "").toLowerCase().indexOf(corr) < 0) return false;
            if (f.loc === "none") {
                if (r.location) return false;
            } else if (f.loc && (r.location || "") !== f.loc) return false;
            return true;
        });
        const k = this.state.priceSort.key;
        const d = this.state.priceSort.dir;
        rows = rows.slice().sort((a, b) => {
            const va = this.priceSortVal(a, k);
            const vb = this.priceSortVal(b, k);
            if (va < vb) return -d;
            if (va > vb) return d;
            const ca = a.code || "";
            const cb = b.code || "";
            if (ca < cb) return -1;
            if (ca > cb) return 1;
            return 0;
        });
        return rows;
    }

    priceSortVal(r, k) {
        if (k === "part") return ((r.code || "") + " " + (r.name || "")).toLowerCase();
        if (k === "type") return r.route_label || "";
        if (k === "seller") return (r.seller || "").toLowerCase();
        if (k === "last") return parseFloat(r.last_price) || 0;
        if (k === "usd") return parseFloat(r.last_usd) || 0;
        if (k === "date") return r.last_date || "";
        if (k === "std") return parseFloat(r.std_usd_display) || 0;
        if (k === "corr") return parseFloat(r.corrected_display ?? r.corrected) || 0;
        if (k === "loc") return r.location || "";
        return "";
    }

    onPriceSort(col) {
        if (!col) return;
        if (this.state.priceSort.key === col) {
            this.state.priceSort.dir *= -1;
        } else {
            this.state.priceSort = { key: col, dir: 1 };
        }
    }

    onPriceFilter(field, ev) {
        this.state.priceFilters[field] = ev.target.value || "";
        this.state.priceSel = {};
    }

    toggleCheck(pid, ev) {
        if (ev.target.checked) this.state.priceSel[pid] = true;
        else delete this.state.priceSel[pid];
    }

    toggleCheckAll(ev) {
        const on = !!ev.target.checked;
        if (on) {
            for (const r of this.filteredPrices) this.state.priceSel[r.product_id] = true;
        } else {
            this.state.priceSel = {};
        }
    }

    get selCount() {
        return Object.keys(this.state.priceSel).length;
    }

    selIds() {
        return Object.keys(this.state.priceSel).map((k) => parseInt(k, 10)).filter((v) => v > 0);
    }

    origVals(r) {
        const disp = r.corrected_display !== undefined && r.corrected_display !== null && r.corrected_display !== "" ? r.corrected_display : r.corrected;
        return { corr: (parseFloat(disp) || 0) > 0 ? String(disp) : "", loc: (r.location || "").toLowerCase() };
    }

    draftFor(pid) {
        if (!this.state.priceDrafts[pid]) this.state.priceDrafts[pid] = {};
        return this.state.priceDrafts[pid];
    }

    isDirty(r) {
        const d = this.state.priceDrafts[r.product_id];
        return !!(d && (d.corrected !== undefined || d.location !== undefined));
    }

    get dirtyCount() {
        return Object.keys(this.state.priceDrafts).length;
    }

    onDraftInput(r, field, ev) {
        const orig = this.origVals(r);
        const cur = String(ev.target.value || "").trim();
        const key = field === "corrected" ? "corr" : "loc";
        const curNorm = field === "location" ? cur.toLowerCase() : cur;
        const d = this.draftFor(r.product_id);
        if (curNorm !== orig[key]) {
            if (field === "corrected") d.corrected = cur;
            else d.location = curNorm;
        } else {
            if (field === "corrected") delete d.corrected;
            else delete d.location;
        }
        if (d.corrected === undefined && d.location === undefined) delete this.state.priceDrafts[r.product_id];
    }

    async saveRow(r) {
        const pid = r.product_id;
        const entry = this.state.priceDrafts[pid] || {};
        const orig = this.origVals(r);
        const corrRaw = entry.corrected !== undefined ? entry.corrected : orig.corr;
        const loc = entry.location !== undefined ? entry.location : false;
        let corr = false;
        if (String(corrRaw).trim() !== "") {
            corr = parseFloat(corrRaw);
            if (isNaN(corr) || corr < 0) {
                this.notify(_t("Corrected price must be zero or more."), _t("Invalid price"), "warning");
                return;
            }
        }
        try {
            await this.orm.call(PLAN_MODEL, "save_price_override", [pid, corr, loc]);
            delete this.state.priceDrafts[pid];
            await this.fetchPrices();
            this.notify(_t("Manual values stored in the database."), _t("Saved"), "success");
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    async saveAll() {
        const rows = [];
        const invalid = [];
        for (const k of Object.keys(this.state.priceDrafts)) {
            const pid = parseInt(k, 10);
            if (!pid) continue;
            const entry = this.state.priceDrafts[pid] || {};
            let corr = false;
            if (entry.corrected !== undefined) {
                if (String(entry.corrected).trim() !== "") {
                    corr = parseFloat(entry.corrected);
                    if (isNaN(corr) || corr < 0) corr = null;
                }
            }
            if (corr === null) {
                invalid.push(pid);
                continue;
            }
            rows.push({ product_id: pid, corrected: corr, location: entry.location !== undefined ? entry.location : false });
        }
        if (!rows.length) {
            const bad = invalid.length > 0 || Object.keys(this.state.priceDrafts).length > 0;
            this.notify(bad ? _t("Corrected price must be zero or more.") : _t("Edit a Corrected price or Location first."), bad ? _t("Invalid price") : _t("Nothing to save"), "warning");
            return;
        }
        try {
            const res = await this.orm.call(PLAN_MODEL, "bulk_save_price_overrides", [rows]);
            this.state.priceDrafts = {};
            await this.fetchPrices();
            let msg = _t("%(n)s row(s) saved in one go.", { n: res && res.updated ? res.updated : 0 });
            if (invalid.length) msg += " " + _t("Invalid (not sent): %(items)s", { items: invalid.join(", ") }) + ".";
            if (res && res.skipped && res.skipped.length) msg += " " + _t("Skipped (manufactured/kit): %(items)s", { items: res.skipped.slice(0, 10).join(", ") });
            if (res && res.errors && res.errors.length) msg += " " + _t("Errors: %(items)s", { items: res.errors.slice(0, 5).join(" ") });
            this.notify(msg, _t("All saved"), "success");
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    async bulkLocation(loc) {
        const ids = this.selIds();
        if (!ids.length) {
            this.notify(_t("Check one or more rows first."), _t("Nothing selected"), "warning");
            return;
        }
        try {
            const res = await this.orm.call(PLAN_MODEL, "bulk_set_location", [ids, loc]);
            this.state.priceSel = {};
            await this.fetchPrices();
            this.notify(_t("%(n)s product(s) set to %(loc)s.", { n: res && res.updated ? res.updated : 0, loc: loc === "tr" ? "TR" : "US" }), _t("Saved"), "success");
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    async clearSelected() {
        const ids = this.selIds();
        if (!ids.length) {
            this.notify(_t("Check one or more rows first."), _t("Nothing selected"), "warning");
            return;
        }
        try {
            const res = await this.orm.call(PLAN_MODEL, "clear_price_overrides", [ids]);
            this.state.priceSel = {};
            await this.fetchPrices();
            this.notify(_t("%(n)s override(s) deleted.", { n: res && res.cleared ? res.cleared : 0 }), _t("Cleared"), "success");
        } catch (e) {
            this.notify((e && e.message) || _t("Operation failed."));
        }
    }

    confirmAction(title, message, okLabel, onOk) {
        this.dialog.add(ConfirmDialog, { title, message, okLabel, onOk });
    }

    resetSelected() {
        const ids = this.selIds();
        if (!ids.length) {
            this.notify(_t("Check one or more rows first."), _t("Nothing selected"), "warning");
            return;
        }
        this.confirmAction(_t("Reset to USD"), _t("Copy the computed USD into Corrected for %(n)s product(s)? Existing corrected values are overwritten.", { n: ids.length }), _t("Reset"), async () => {
            try {
                const res = await this.orm.call(COST_MODEL, "reset_prices_to_usd", [ids]);
                this.state.priceSel = {};
                await this.fetchPrices();
                let msg = _t("%(n)s corrected price(s) set from computed USD.", { n: res && res.updated ? res.updated : 0 });
                if (res && res.skipped && res.skipped.length) msg += " " + _t("Skipped (manufactured/kit): %(items)s", { items: res.skipped.join(", ") });
                this.notify(msg, _t("Reset done"), "success");
            } catch (e) {
                this.notify((e && e.message) || _t("Operation failed."));
            }
        });
    }

    copyStdSelected() {
        const ids = this.selIds();
        if (!ids.length) {
            this.notify(_t("Check one or more rows first."), _t("Nothing selected"), "warning");
            return;
        }
        this.confirmAction(_t("Copy Std to Corrected"), _t("Copy the standard-price USD into Corrected for %(n)s product(s)? Existing corrected values are overwritten.", { n: ids.length }), _t("Copy"), async () => {
            try {
                const res = await this.orm.call(COST_MODEL, "copy_std_to_corrected", [ids]);
                this.state.priceSel = {};
                await this.fetchPrices();
                let msg = _t("%(n)s corrected price(s) set from standard-price USD.", { n: res && res.updated ? res.updated : 0 });
                if (res && res.skipped && res.skipped.length) msg += " " + _t("Skipped (manufactured/kit or no standard price): %(items)s", { items: res.skipped.join(", ") });
                this.notify(msg, _t("Copy done"), "success");
            } catch (e) {
                this.notify((e && e.message) || _t("Operation failed."));
            }
        });
    }

    exportCsv() {
        const rows = this.filteredPrices;
        if (!rows.length) {
            this.notify(_t("No products match the filters."), _t("Nothing to export"), "warning");
            return;
        }
        const q = (v) => {
            const s = v === undefined || v === null ? "" : String(v);
            if (s.indexOf(";") >= 0 || s.indexOf('"') >= 0 || s.indexOf("\n") >= 0) return '"' + s.replace(/"/g, '""') + '"';
            return s;
        };
        const lines = ["product_id;code;name;type;seller;last_price;last_currency;last_uom;last_usd;last_buy_date;std_usd_po;std_rate_date;corrected_usd_po;price_uom;location;manual"];
        for (const r of rows) {
            const corr = r.corrected_display !== undefined && r.corrected_display !== null && r.corrected_display !== "" ? r.corrected_display : r.corrected;
            const stdLate = r.std_needs_location ? "NEEDS-LOC" : ((parseFloat(r.std_usd_display) || 0) > 0 ? this.fmtNum(r.std_usd_display, 4) + (r.std_rate_latest ? " *" : "") : "");
            lines.push([
                q(r.product_id || ""), q(r.code || ""), q(this.plainName(r.code, r.name)),
                q(r.route_label || r.route || ""), q(r.seller || ""),
                q(r.last_price ? this.fmtNum(r.last_price, 4) : ""), q(r.last_currency || ""),
                q(r.last_uom || ""), q(r.last_usd ? this.fmtNum(r.last_usd, 4) : ""),
                q(r.last_date || ""),
                q(stdLate || ""),
                q(r.std_rate_date || ""), q(corr || ""), q(r.price_uom || r.uom || ""),
                q((r.location || "").toLowerCase()), q(r.has_override ? "yes" : ""),
            ].join(";"));
        }
        const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        const d = new Date();
        const pad = (n) => (n < 10 ? "0" : "") + n;
        a.download = "Prices_" + d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + "_" + pad(d.getHours()) + pad(d.getMinutes()) + ".csv";
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {
            URL.revokeObjectURL(a.href);
            a.remove();
        }, 1000);
    }

    triggerImport(ev) {
        if (ev) ev.preventDefault();
        const input = document.querySelector(".mpp-price-import-file");
        if (input) {
            input.value = "";
            input.click();
        }
    }

    onImportFile(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = () => {
            try {
                const parsed = this.parsePriceCsv(reader.result || "");
                if (!parsed.length) {
                    this.notify(_t("No data rows found in the CSV."), _t("Empty file"), "warning");
                    return;
                }
                this.confirmAction(_t("Import Prices"), _t("Update %(n)s product(s) from this file? Empty cells keep the stored values.", { n: parsed.length }), _t("Import"), async () => {
                    try {
                        const res = await this.orm.call(COST_MODEL, "import_price_overrides", [parsed]);
                        this.state.priceSel = {};
                        await this.fetchPrices();
                        let msg = _t("%(n)s product(s) updated.", { n: res && res.updated ? res.updated : 0 });
                        if (res && res.skipped && res.skipped.length) msg += " " + _t("Skipped: %(items)s", { items: res.skipped.slice(0, 10).join(", ") });
                        if (res && res.warnings && res.warnings.length) msg += " " + _t("Warnings: %(items)s", { items: res.warnings.slice(0, 5).join(" ") });
                        if (res && res.errors && res.errors.length) msg += " " + _t("Errors: %(items)s", { items: res.errors.slice(0, 5).join(" ") });
                        this.notify(msg, _t("Import done"), "success");
                    } catch (e) {
                        this.notify((e && e.message) || _t("Operation failed."));
                    }
                });
            } catch (e) {
                this.notify((e && e.message) || _t("Parse failed."), _t("Invalid file"), "danger");
            }
        };
        reader.readAsText(file, "utf-8");
        ev.target.value = "";
    }

    parsePriceCsv(text) {
        const t = String(text || "").replace(/^﻿/, "");
        const lines = t.split(/\r?\n/).filter((ln) => ln.trim() !== "");
        if (lines.length < 2) return [];
        const delim = lines[0].indexOf(";") >= 0 ? ";" : ",";
        const split = (ln) => {
            const out = [];
            let cur = "";
            let inQ = false;
            for (let i = 0; i < ln.length; i++) {
                const c = ln[i];
                if (inQ) {
                    if (c === '"') {
                        if (ln[i + 1] === '"') {
                            cur += '"';
                            i++;
                        } else inQ = false;
                    } else cur += c;
                } else if (c === '"') inQ = true;
                else if (c === delim) {
                    out.push(cur);
                    cur = "";
                } else cur += c;
            }
            out.push(cur);
            return out;
        };
        const head = split(lines[0]).map((h) => h.trim().toLowerCase());
        const ci = (...names) => {
            for (const n of names) {
                const ix = head.indexOf(n);
                if (ix >= 0) return ix;
            }
            return -1;
        };
        const iCode = ci("code", "default_code");
        const iName = ci("name", "product_name");
        const iPid = ci("product_id", "id");
        const iCorr = ci("corrected_usd_po", "corrected_usd", "corrected", "corrected_price_usd");
        const iLoc = ci("location", "loc");
        if (iCode < 0 && iPid < 0) throw new Error(_t("No code/product_id column found."));
        const rows = [];
        for (let n = 1; n < lines.length; n++) {
            const cols = split(lines[n]);
            const code = iCode >= 0 ? (cols[iCode] || "").trim() : "";
            const name = iName >= 0 ? (cols[iName] || "").trim() : "";
            const pidRaw = iPid >= 0 ? (cols[iPid] || "").trim() : "";
            const corrRaw = iCorr >= 0 ? (cols[iCorr] || "").trim() : "";
            const locRaw = iLoc >= 0 ? (cols[iLoc] || "").trim().toLowerCase() : "";
            if (!code && !pidRaw) continue;
            const pid = parseInt(pidRaw, 10);
            rows.push({ code, name, product_id: isNaN(pid) ? 0 : pid, corrected: corrRaw, location: locRaw });
        }
        return rows;
    }
}

registry.category("actions").add("matiamobility_planning.cost", CostDashboard);
