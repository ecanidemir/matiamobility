import { onWillStart } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { user } from "@web/core/user";
import { ProductDocumentKanbanController } from "@product/js/product_document_kanban/product_document_kanban_controller";

// Hide the product Documents kanban Upload button from non-admins.
//
// Uploading a product PDF requires Settings administration (the server
// `AccessError` in `product_document.py` stays the enforcing backstop,
// including the `/product/document/upload` route and direct RPC). This
// patch only hides the entry button so non-admins never reach the
// failure: the fail-closed default (`false`) means a broken group check
// hides the button instead of showing it. Reads (open/download/preview)
// and quote/manufacturing sends are untouched.
patch(ProductDocumentKanbanController.prototype, {
    setup() {
        super.setup(...arguments);
        this.canUploadProductPdf = false;
        onWillStart(async () => {
            try {
                this.canUploadProductPdf = await user.hasGroup(
                    "base.group_system"
                );
            } catch {
                this.canUploadProductPdf = false;
            }
        });
    },
});
