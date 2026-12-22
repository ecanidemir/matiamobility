/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Product name rendered as a link to the product form.
 *
 * Char fields are plain text in lists (not links), so the tracking
 * matrix Product column uses this widget: the classic
 * ``[code] name`` display text opens the template form on click.
 */
export class QcProductLinkField extends Component {
    static template = "matiamobility_qc.QcProductLinkField";
    static props = {
        ...standardFieldProps,
    };

    get value() {
        return this.props.record.data[this.props.name];
    }

    async onOpenProduct() {
        if (!this.props.record.resId) {
            return;
        }
        await this.env.services.action.doAction({
            type: "ir.actions.act_window",
            res_model: "product.template",
            res_id: this.props.record.resId,
            views: [[false, "form"]],
        });
    }
}

export const qcProductLinkField = {
    component: QcProductLinkField,
    displayName: "QC Product Link",
    supportedTypes: ["char"],
};

registry.category("fields").add("qc_product_link", qcProductLinkField);
