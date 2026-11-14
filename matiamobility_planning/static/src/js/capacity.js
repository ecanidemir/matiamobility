/** @odoo-module **/
/* Capacity dashboard (Owl2). Rewrite of the Odoo 15 AbstractAction.
 *
 * State-driven: rows carry runtime flags (_nodeId, _level, _expanded,
 * _children, _hidden); no jQuery DOM walking. Same RPCs, same payload
 * shapes, same export writer contract as the 15 page.
 */
import { Component, useState, onWillStart, onWillUnmount } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { ExportDialog } from "./export_dialog";

const MODEL = "matiamobility.planning.capacity";
const MAX_SUB_DEPTH = 8;

export class CapacityDashboard extends Component {
    static template = "matiamobility_planning.Capacity";

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = useState({
            include_tr: true,
            include_usa: true,
            show_bom_qty: true,
            show_reserved: true,
            show_ncr: true,
            dynamic_targets: [],
            groups: [],
            summary: { overall_min_devices: 0, overall_bottleneck: "-", total_products: 0 },
            hidden_groups: {},
            search: "",
            sort_col: null,
            sort_dir: "asc",
            expanding: false,
            searchLoading: false,
            searchToken: 0,
            searchMatches: [],
            searchDone: false,
            newTarget: "",
            loading: true,
            loadError: null,
        });
        this.sub_bom_cache = {};
        this.searchTimer = null;
        this._fetchGen = 0;
        this.nodeIndex = new Map();
        onWillUnmount(() => clearTimeout(this.searchTimer));
        onWillStart(async () => {
            await this.fetchData();
            this.state.loading = false;
        });
    }

    /* ---------- helpers ---------- */

    notify(message, title, type) {
        this.notification.add(message, { title: title || _t("Error"), type: type || "danger" });
    }

    groupByKey(key) {
        return (this.state.groups || []).find((g) => g.key === key) || null;
    }

    totalColumns() {
        let n = 4;
        if (this.state.show_bom_qty) n++;
        if (this.state.show_reserved) n++;
        if (this.state.show_ncr) n++;
        return n + this.state.dynamic_targets.length;
    }

    dynNeedsKey(item) {
        const parts = [];
        for (const t of this.state.dynamic_targets) {
            const k = String(t);
            const dyn = item && item.dynamic_needs && item.dynamic_needs[k];
            const v = dyn && dyn.status !== "OK" ? dyn.val || 0 : 0;
            parts.push(k + ":" + v);
        }
        return parts.join(";");
    }

    dynMapFromKey(dynKey) {
        const map = {};
        if (!dynKey) return map;
        for (const pair of String(dynKey).split(";")) {
            const kv = pair.split(":");
            if (kv.length !== 2 || !kv[0]) continue;
            const v = parseFloat(kv[1]);
            map[kv[0]] = isNaN(v) ? 0 : v;
        }
        return map;
    }

    subCacheKey(prodId, bomQty, parentReq20, parentDynKey, includeTr, includeUsa) {
        const req = parentReq20 === undefined || parentReq20 === null ? "g" : String(Number(parentReq20) || 0);
        const dyn = parentDynKey === undefined || parentDynKey === null ? "g" : String(parentDynKey || "");
        const scope = (includeTr === undefined ? this.state.include_tr : includeTr) + "/" + (includeUsa === undefined ? this.state.include_usa : includeUsa);
        return prodId + "|" + (bomQty || 1) + "|" + req + "|" + dyn + "|" + scope;
    }

    isCacheValid(key) {
        const cached = this.sub_bom_cache[key];
        if (!cached || !cached.items) return false;
        for (const t of this.state.dynamic_targets) {
            const k = String(t);
            for (const it of cached.items) {
                if (!it.dynamic_needs || !(k in it.dynamic_needs)) return false;
            }
        }
        return true;
    }

    /* ---------- data ---------- */

    async fetchData() {
        const gen = ++this._fetchGen;
        try {
            const res = await this.orm.call(MODEL, "get_capacity_planning_data", [], {
                include_tr: this.state.include_tr,
                include_usa: this.state.include_usa,
                dynamic_targets: [...this.state.dynamic_targets],
            });
            if (gen !== this._fetchGen) return;
            this.prepareGroups(res.groups || []);
            this.state.summary = res.summary || this.state.summary;
            this.state.loadError = null;
            if (this.state.sort_col) this.applySort();
        } catch (e) {
            if (gen !== this._fetchGen) return;
            this.state.loadError = e.message || _t("An error occurred while fetching stock data.");
            this.notification.add(this.state.loadError, {
                title: _t("Data Loading Error"),
                type: "danger",
            });
        }
    }

    prepareGroups(groups) {
        this.nodeIndex.clear();
        for (const g of groups) {
            for (const it of g.items || []) {
                it._nodeId = "g-" + g.key + "-" + it.product_id;
                it._path = String(it.product_id);
                it._level = 0;
                it._expanded = false;
                it._hidden = false;
                it._children = [];
                this.nodeIndex.set(it._nodeId, it);
            }
        }
        this.state.groups = groups;
    }

    /* ---------- sorting ---------- */

    onSort(col, ev) {
        if (ev) ev.preventDefault();
        if (this.state.sort_col === col) {
            this.state.sort_dir = this.state.sort_dir === "asc" ? "desc" : "asc";
        } else {
            this.state.sort_col = col;
            this.state.sort_dir = "asc";
        }
        this.applySort();
    }

    applySort() {
        const col = this.state.sort_col;
        const dir = this.state.sort_dir;
        const cmp = (a, b) => {
            let aVal, bVal;
            if (col === "name") {
                aVal = (a.product_name || "").toLowerCase();
                bVal = (b.product_name || "").toLowerCase();
            } else if (col === "bom_qty") {
                aVal = parseFloat(a.bom_qty) || 0;
                bVal = parseFloat(b.bom_qty) || 0;
            } else if (col === "stock") {
                aVal = parseFloat(a.stock_qty) || 0;
                bVal = parseFloat(b.stock_qty) || 0;
            } else if (col === "reserved") {
                aVal = parseFloat(a.reserved_qty) || 0;
                bVal = parseFloat(b.reserved_qty) || 0;
            } else if (col === "ncr") {
                aVal = parseFloat(a.ncr_qty) || 0;
                bVal = parseFloat(b.ncr_qty) || 0;
            } else if (col === "max_dev") {
                aVal = parseFloat(a.max_devices) || 0;
                bVal = parseFloat(b.max_devices) || 0;
            } else if (col === "req_20") {
                aVal = a.req_20_status === "OK" ? -1 : a.req_20_val || 0;
                bVal = b.req_20_status === "OK" ? -1 : b.req_20_val || 0;
            } else if (col && col.startsWith("dyn_")) {
                const target = col.replace("dyn_", "");
                const aDyn = a.dynamic_needs && a.dynamic_needs[target];
                const bDyn = b.dynamic_needs && b.dynamic_needs[target];
                aVal = aDyn && aDyn.status === "OK" ? -1 : (aDyn ? aDyn.val : 0);
                bVal = bDyn && bDyn.status === "OK" ? -1 : (bDyn ? bDyn.val : 0);
            } else {
                return 0;
            }
            if (aVal < bVal) return dir === "asc" ? -1 : 1;
            if (aVal > bVal) return dir === "asc" ? 1 : -1;
            return 0;
        };
        const sortTree = (items) => {
            items.sort(cmp);
            for (const it of items) {
                if (it._children && it._children.length) sortTree(it._children);
            }
        };
        for (const grp of this.state.groups) {
            sortTree(grp.items || []);
        }
    }

    /* ---------- toolbar ---------- */

    async onRefresh(ev) {
        if (ev) ev.preventDefault();
        if (this.state.expanding) {
            this.notify(_t("Please wait for the expansion to finish."), _t("Busy"), "info");
            return;
        }
        this.sub_bom_cache = {};
        await this.fetchData();
        this.notification.add(_t("Stock data updated successfully."), {
            title: _t("Success"),
            type: "success",
        });
    }

    async onLocationChange(ev) {
        if (this.state.expanding) {
            ev.target.checked = ev.target.name === "tr" ? this.state.include_tr : this.state.include_usa;
            this.notify(_t("Please wait for the expansion to finish."), _t("Busy"), "info");
            return;
        }
        const tr = ev.target.name === "tr" ? ev.target.checked : this.state.include_tr;
        const usa = ev.target.name === "usa" ? ev.target.checked : this.state.include_usa;
        if (!tr && !usa) {
            ev.target.checked = true;
            this.notification.add(
                _t("At least one location (TR or USA) must be selected for calculation!"),
                { title: _t("Location Required"), type: "warning" }
            );
            return;
        }
        this.state.include_tr = tr;
        this.state.include_usa = usa;
        this.sub_bom_cache = {};
        await this.fetchData();
    }

    toggleFlag(flag) {
        this.state[flag] = !this.state[flag];
    }

    /* ---------- translatable dynamic titles (t-att-title is not extracted) ---------- */

    showBomQtyTitle() {
        return this.state.show_bom_qty ? _t("Hide Usage Qty") : _t("Show Usage Qty");
    }

    showReservedTitle() {
        return this.state.show_reserved ? _t("Hide Reserved") : _t("Show Reserved");
    }

    showNcrTitle() {
        return this.state.show_ncr ? _t("Hide NCR") : _t("Show NCR");
    }

    bottleneckTitle(product) {
        return _t("Bottleneck: %(p)s", { p: product });
    }

    groupToggleTitle(key) {
        return this.state.hidden_groups[key] ? _t("Show this BOM group") : _t("Hide this BOM group (also excluded from Excel export)");
    }

    subBomTitle(item) {
        return !item._isCycle && item.has_bom ? _t("Click to view sub-assembly BOM components") : "";
    }

    bomLevelTitle(item) {
        return _t("BOM Level %(n)s", { n: item._level });
    }

    async addColumn() {
        const raw = (this.state.newTarget || "").trim();
        if (this.state.dynamic_targets.length >= 3) {
            this.notification.add(_t("You can add a maximum of 3 dynamic target device columns."), {
                title: _t("Limit Exceeded"), type: "warning",
            });
            return;
        }
        if (!raw) {
            this.notification.add(_t("Please enter a target device count first."), {
                title: _t("Input Required"), type: "warning",
            });
            return;
        }
        const target = parseInt(raw, 10);
        if (isNaN(target) || target <= 0) {
            this.notification.add(_t("Please enter a valid positive integer greater than zero."), {
                title: _t("Invalid Input"), type: "warning",
            });
            return;
        }
        if (target === 20) {
            this.notification.add(_t("The 20 Devices requirement column is already present by default."), {
                title: _t("Column Exists"), type: "info",
            });
            this.state.newTarget = "";
            return;
        }
        if (this.state.dynamic_targets.includes(target)) {
            this.notification.add(_t("Devices target column is already in the table."), {
                title: _t("Already Added"), type: "info",
            });
            this.state.newTarget = "";
            return;
        }
        this.state.dynamic_targets.push(target);
        this.state.dynamic_targets.sort((a, b) => a - b);
        this.state.newTarget = "";
        this.sub_bom_cache = {};
        await this.fetchData();
    }

    onTargetKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.addColumn();
        }
    }

    async removeColumn(target) {
        this.state.dynamic_targets = this.state.dynamic_targets.filter((t) => t !== target);
        if (this.state.sort_col === "dyn_" + target) this.state.sort_col = null;
        this.sub_bom_cache = {};
        await this.fetchData();
    }

    /* ---------- expand / collapse ---------- */

    async toggleSubBom(item) {
        if (item._loading) return;
        if (item._children && item._children.length) {
            if (item._expanded) {
                this.hideSubtree(item);
            } else {
                this.showChildren(item);
            }
            return;
        }
        item._loading = true;
        try {
            await this.loadChildren(item);
        } finally {
            item._loading = false;
        }
    }

    hideSubtree(item) {
        item._expanded = false;
        for (const ch of item._children || []) {
            ch._wasExpanded = ch._expanded;
            ch._hidden = true;
            this.hideSubtree(ch);
        }
    }

    showChildren(item) {
        item._expanded = true;
        for (const ch of item._children || []) {
            ch._hidden = false;
            if (ch._wasExpanded) {
                ch._wasExpanded = false;
                this.showChildren(ch);
            }
        }
    }

    async loadChildren(item) {
        const parentReq20 = item.req_20_status === "OK" ? 0 : item.req_20_val || 0;
        const parentDynKey = this.dynNeedsKey(item);
        const key = this.subCacheKey(item.product_id, item.bom_qty, parentReq20, parentDynKey);
        let result = null;
        if (this.isCacheValid(key)) {
            result = this.sub_bom_cache[key];
        } else {
            try {
                result = await this.orm.call(MODEL, "get_sub_bom_details", [parseInt(item.product_id, 10)], {
                    parent_bom_qty: parseFloat(item.bom_qty) || 1.0,
                    dynamic_targets: [...this.state.dynamic_targets],
                    include_tr: this.state.include_tr,
                    include_usa: this.state.include_usa,
                    parent_req_20: parentReq20,
                    parent_dynamic_needs: this.dynMapFromKey(parentDynKey),
                });
            } catch (e) {
                this.notification.add(e.message || _t("Could not load sub-assembly BOM components."), {
                    title: _t("Error Loading BOM"), type: "danger",
                });
                return;
            }
            if (!result || !result.has_bom) {
                this.notification.add(_t("No Bill of Materials (BOM) found for this product."), {
                    title: _t("No BOM Found"), type: "info",
                });
                return;
            }
            this.sub_bom_cache[key] = result;
            if (Object.keys(this.sub_bom_cache).length > 500) this.sub_bom_cache = { [key]: result };
        }
        if (!result.items || !result.items.length) {
            this.notification.add(_t("No sub-BOM."), { title: _t("Info"), type: "info" });
            return;
        }
        const childLevel = (item._level || 0) + 1;
        const pathParts = (item._path || "").split("/");
        item._children = (result.items || []).map((it) => {
            const child = {
                ...it,
                _nodeId: item._nodeId + "/" + it.product_id,
                _path: item._path + "/" + it.product_id,
                _level: childLevel,
                _expanded: false,
                _hidden: true,
                _children: [],
                _isCycle: pathParts.includes(String(it.product_id)),
            };
            this.nodeIndex.set(child._nodeId, child);
            return child;
        });
        this.showChildren(item);
    }

    async expandAll() {
        if (this.state.expanding) return;
        if ((this.state.search || "").trim()) {
            this.notify(_t("Clear the search first: expanding always covers the full tree."), _t("Search active"), "info");
            return;
        }
        clearTimeout(this.searchTimer);
        this.state.search = "";
        this.applySearchFilter();
        this.state.expanding = true;
        let fails = 0;
        try {
            for (let pass = 0; pass < MAX_SUB_DEPTH; pass++) {
                const jobs = [];
                for (const grp of this.state.groups) {
                    if (this.state.hidden_groups[grp.key]) continue;
                    const walk = (items) => {
                        for (const it of items) {
                            if (it._hidden || !it.has_bom || it._isCycle) continue;
                            if ((it._level || 0) >= MAX_SUB_DEPTH) continue;
                            if (!it._expanded && !(it._children && it._children.length)) {
                                jobs.push(it);
                            } else if (it._expanded && it._children) {
                                walk(it._children);
                            }
                        }
                    };
                    walk(grp.items || []);
                }
                if (!jobs.length) break;
                const CHUNK = 10;
                for (let i = 0; i < jobs.length; i += CHUNK) {
                    await Promise.all(
                        jobs.slice(i, i + CHUNK).map((it) =>
                            this.loadChildren(it).catch(() => {
                                fails++;
                            })
                        )
                    );
                }
            }
        } finally {
            this.state.expanding = false;
        }
        if (fails) {
            this.notification.add(_t("%(n)s sub-assemblies could not be loaded.", { n: fails }), {
                title: _t("Partially Expanded"), type: "warning",
            });
        } else {
            this.notification.add(_t("All available sub-assembly BOMs have been expanded."), {
                title: _t("Expanded"), type: "success",
            });
        }
    }

    collapseAll() {
        for (const grp of this.state.groups) {
            if (this.state.hidden_groups[grp.key]) continue;
            const walk = (items) => {
                for (const it of items) {
                    if (it._level > 0) it._hidden = true;
                    it._wasExpanded = it._expanded;
                    it._expanded = false;
                    if (it._children) walk(it._children);
                }
            };
            walk(grp.items || []);
        }
        this.notification.add(_t("All sub-assembly BOMs have been collapsed."), {
            title: _t("Collapsed"), type: "info",
        });
    }

    toggleGroup(key) {
        if (this.state.hidden_groups[key]) {
            delete this.state.hidden_groups[key];
            for (const grp of this.state.groups) {
                if (grp.key !== key) continue;
                const walk = (items, parentVisible) => {
                    for (const it of items) {
                        if (it._level === 0) {
                            it._hidden = false;
                            walk(it._children || [], it._expanded);
                        } else {
                            it._hidden = !parentVisible;
                            walk(it._children || [], parentVisible && it._expanded);
                        }
                    }
                };
                walk(grp.items || [], true);
            }
        } else {
            this.state.hidden_groups[key] = true;
        }
    }

    /* ---------- search ---------- */

    onSearchInput(ev) {
        const q = (ev.target.value || "").trim().toLowerCase();
        this.state.search = q;
        this.state.searchDone = false;
        clearTimeout(this.searchTimer);
        if (q.length < 2) {
            this.state.searchToken++;
            this.state.searchLoading = false;
            this.state.searchMatches = [];
            this.applySearchFilter();
            return;
        }
        this.applySearchFilter();
        const token = ++this.state.searchToken;
        this.state.searchLoading = true;
        this.searchTimer = setTimeout(async () => {
            try {
                const res = await this.orm.call(MODEL, "search_tree", [q]);
                if (token !== this.state.searchToken) return;
                this.state.searchMatches = (res && res.matches) || [];
                this.state.searchDone = true;
                await this.expandSearchPaths(token);
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.applySearchFilter();
            } catch (e) {
                if (token !== this.state.searchToken) return;
                this.state.searchLoading = false;
                this.state.searchMatches = [];
                this.notification.add(e.message || String(e), { title: _t("Search failed"), type: "danger" });
                this.applySearchFilter();
            }
        }, 350);
    }

    async expandSearchPaths(token) {
        for (const m of this.state.searchMatches || []) {
            if (token !== undefined && token !== this.state.searchToken) return;
            await this.expandPath(m.group_key, m.path_ids || [], token);
            if (token !== undefined && token !== this.state.searchToken) return;
        }
    }

    async expandPath(groupKey, ids, token) {
        for (let i = 0; i < ids.length - 1; i++) {
            if (token !== undefined && token !== this.state.searchToken) return;
            const nodeId = "g-" + groupKey + "-" + ids.slice(0, i + 1).join("/");
            const item = this.findNode(nodeId);
            if (!item) continue;
            const hasKids = item._children && item._children.length;
            if (!hasKids && item.has_bom && !item._isCycle) {
                await this.loadChildren(item);
            } else if (hasKids && !item._expanded) {
                this.showChildren(item);
            }
        }
    }

    findNode(nodeId) {
        const hit = this.nodeIndex.get(nodeId);
        if (hit) return hit;
        for (const grp of this.state.groups) {
            const walk = (items) => {
                for (const it of items) {
                    if (it._nodeId === nodeId) return it;
                    const found = it._children ? walk(it._children) : null;
                    if (found) return found;
                }
                return null;
            };
            const found = walk(grp.items || []);
            if (found) return found;
        }
        return null;
    }

    matchName(item, q) {
        const hay = ((item.display_name || "") + " " + (item.product_name || "") + " " + (item.product_code || "")).toLowerCase();
        return hay.includes(q);
    }

    applySearchFilter() {
        const rawQ = (this.state.search || "").toLowerCase().trim();
        const q = rawQ.length >= 2 ? rawQ : "";
        if (q && this.state.searchDone) {
            const keep = {};
            for (const m of this.state.searchMatches || []) {
                const ids = m.path_ids || [];
                for (let l = 1; l <= ids.length; l++) {
                    keep[m.group_key + ":" + ids.slice(0, l).join("/")] = true;
                }
            }
            for (const grp of this.state.groups) {
                const walk = (items) => {
                    for (const it of items) {
                        it._hidden = !keep[grp.key + ":" + it._path];
                        if (it._children) walk(it._children);
                    }
                };
                walk(grp.items || []);
            }
            return;
        }
        if (!q) {
            this.state.searchToken++;
            this.state.searchMatches = [];
            this.state.searchDone = false;
            this.state.searchLoading = false;
            for (const grp of this.state.groups) {
                const walk = (items, parentVisible) => {
                    for (const it of items) {
                        if (it._level === 0) {
                            it._hidden = false;
                        } else {
                            it._hidden = !parentVisible;
                        }
                        walk(it._children || [], !it._hidden && it._expanded);
                    }
                };
                walk(grp.items || [], true);
            }
            return;
        }
        for (const grp of this.state.groups) {
            const walk = (items, ancestors) => {
                let anyVisible = false;
                for (const it of items) {
                    const selfHit = this.matchName(it, q);
                    const kids = it._children || [];
                    const kidHits = kids.length ? walk(kids, [...ancestors, it]) : false;
                    it._hidden = !(selfHit || kidHits);
                    if (!it._hidden) {
                        for (const a of ancestors) a._hidden = false;
                        anyVisible = true;
                    }
                }
                return anyVisible;
            };
            walk(grp.items || [], []);
        }
    }

    hasVisibleRows() {
        for (const g of this.state.groups) {
            if (this.state.hidden_groups[g.key]) continue;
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

    /* ---------- export ---------- */

    buildExportCells(item) {
        const cells = [];
        cells.push({ val: item.product_code || "", type: "text" });
        cells.push({ val: item.product_name || "", type: "text" });
        if (this.state.show_bom_qty) {
            cells.push({ val: (item.bom_qty || "") + " " + (item.uom_name || ""), type: "text" });
        }
        const numOrZero = (v) => (v !== undefined && v !== null && v !== false ? v : 0);
        cells.push({ val: numOrZero(item.stock_qty), type: "number" });
        if (this.state.show_reserved) {
            cells.push({ val: numOrZero(item.reserved_qty), type: "number" });
        }
        if (this.state.show_ncr) {
            cells.push({ val: numOrZero(item.ncr_qty), type: "number" });
        }
        cells.push({ val: numOrZero(item.max_devices), type: "number" });
        if (item.req_20_status === "OK") {
            cells.push({ val: "OK", type: "ok" });
        } else {
            cells.push({ val: item.req_20_val, type: "need" });
        }
        for (const target of this.state.dynamic_targets) {
            const dyn = item.dynamic_needs && item.dynamic_needs[String(target)];
            if (dyn && dyn.status === "OK") {
                cells.push({ val: "OK", type: "ok" });
            } else if (dyn) {
                cells.push({ val: dyn.val, type: "need" });
            } else {
                cells.push({ val: "-", type: "text" });
            }
        }
        return cells;
    }

    appendSubRows(items, item, level, query, keep, groupKey) {
        if (!item._expanded) return;
        for (const ch of item._children || []) {
            // Mirror the screen exactly: a row is exported iff it is
            // visible on screen (server keep-map or local filter).
            const visible = !query || (keep ? !!keep[groupKey + ":" + ch._path] : !ch._hidden);
            if (visible) {
                items.push({ cells: this.buildExportCells(ch), is_sub: true, level });
            }
            this.appendSubRows(items, ch, level + 1, query, keep, groupKey);
        }
    }

    buildCapacityPayload() {
        this.applySearchFilter();
        const headers = [_t("Part Code"), _t("Part Name")];
        if (this.state.show_bom_qty) headers.push(_t("Usage Qty"));
        headers.push(_t("On Hand (incl. reserved)"));
        if (this.state.show_reserved) headers.push(_t("Reserved"));
        if (this.state.show_ncr) headers.push(_t("NCR Storage"));
        headers.push(_t("Producible Devices"));
        headers.push(_t("20 Devices Needed"));
        for (const t of this.state.dynamic_targets) headers.push(_t("%s Devices Needed", t));
        const query = (this.state.search || "").toLowerCase().trim();
        let keep = null;
        if (query && this.state.searchDone) {
            keep = {};
            for (const m of this.state.searchMatches || []) {
                const ids = m.path_ids || [];
                for (let l = 1; l <= ids.length; l++) {
                    keep[m.group_key + ":" + ids.slice(0, l).join("/")] = true;
                }
            }
        }
        const exportGroups = [];
        for (const grp of this.state.groups) {
            if (this.state.hidden_groups[grp.key]) continue;
            const grpItems = [];
            for (const item of grp.items || []) {
                const visible = !query || (keep ? !!keep[grp.key + ":" + item._path] : !item._hidden);
                if (visible) {
                    grpItems.push({ cells: this.buildExportCells(item), is_sub: false, level: 0 });
                }
                this.appendSubRows(grpItems, item, 1, query, keep, grp.key);
            }
            exportGroups.push({ key: grp.key, title: grp.title, items: grpItems });
        }
        const filterInfo = [];
        if (this.state.include_tr) filterInfo.push(_t("TR (WHTR/Stock)"));
        if (this.state.include_usa) filterInfo.push(_t("USA (WHUS/Stock)"));
        return {
            headers,
            groups: exportGroups,
            filter_info: filterInfo.join(" + ") + " " + _t("[On Hand: incl. reserved | Reserved & NCR excluded in capacity]"),
        };
    }

    postExcel(payload, route) {
        const form = document.createElement("form");
        form.action = route || "/matiamobility_planning/capacity/export_xlsx";
        form.method = "POST";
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

    onExportExcel(ev) {
        if (ev) ev.preventDefault();
        const payload = this.buildCapacityPayload();
        const open = (slotList, canAdmin) => {
            this.dialog.add(ExportDialog, {
                slots: slotList,
                activeSlot: null,
                dirtyMsg: null,
                preselectCapacity: true,
                canExportAdmin: !!canAdmin,
                supplierNeedsSlot: true,
                onExport: (sel, withSup, withCost, withCap) => {
                    if (!sel.length && !withSup && !withCost && !withCap) return;
                    if (!sel.length && withCap && !withSup && !withCost) {
                        this.postExcel({ mode: "capacity_only", capacity_payload: payload });
                        return;
                    }
                    if (withSup && !sel.length) {
                        this.notification.add(_t("Select at least one study slot for Suppliers."), {
                            title: _t("No slot selected"), type: "warning",
                        });
                        return;
                    }
                    if (!sel.length) {
                        this.postExcel({ mode: "cost_only", withCost: 1, withCapacity: withCap ? 1 : 0, capacity_payload: withCap ? payload : null }, "/matiamobility_planning/export_xlsx");
                        return;
                    }
                    this.postExcel({ mode: "cost_slots", slots: sel, withSupplier: withSup, withCost, withCapacity: withCap, capacity_payload: withCap ? payload : null }, "/matiamobility_planning/export_xlsx");
                },
            });
        };
        this.orm.call("matiamobility.planning.plan", "get_slot_list", []).then(
            (res) => open((res && res.slots) || [], !!(res && res.can_export_admin)),
            () => open([], false)
        );
    }

    openCountSheet(company) {
        window.open("/matiamobility_planning/count_sheet/" + company, "_blank");
    }
}

registry.category("actions").add("matiamobility_planning.capacity", CapacityDashboard);
