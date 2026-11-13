import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { ListRenderer } from "@web/views/list/list_renderer";

// One-time cleanup of stale per-browser MO list column choices.
//
// The list renderer keeps each user's column selection in localStorage
// (keys starting with `optional_fields,mrp.production,list,`) and prefers
// it over the view's `optional` defaults. After the defaults changed
// (1.2.40), every browser that ever opened the MO list keeps showing the
// old columns. Removing those keys once lets the new defaults apply;
// users can still re-customize afterwards through the column picker,
// which writes fresh keys that this cleanup never touches again
// (guarded by the marker below, bump it when defaults change again).
const RESET_MARK_KEY = "matia_mo_list_columns_reset";
const RESET_MARK_VALUE = "1.2.40";
const MO_LIST_KEY_PREFIX = "optional_fields,mrp.production,list,";

function resetStaleMoListColumns() {
    if (browser.localStorage.getItem(RESET_MARK_KEY) === RESET_MARK_VALUE) {
        return;
    }
    const staleKeys = [];
    for (let i = 0; i < browser.localStorage.length; i++) {
        const key = browser.localStorage.key(i);
        if (key && key.startsWith(MO_LIST_KEY_PREFIX)) {
            staleKeys.push(key);
        }
    }
    for (const key of staleKeys) {
        browser.localStorage.removeItem(key);
    }
    browser.localStorage.setItem(RESET_MARK_KEY, RESET_MARK_VALUE);
}

patch(ListRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        try {
            resetStaleMoListColumns();
        } catch {
            // Storage is unavailable (private mode, quota): keep the
            // user's current columns, never break the list itself.
        }
    },
});
