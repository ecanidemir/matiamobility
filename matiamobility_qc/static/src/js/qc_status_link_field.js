/** @odoo-module **/

import { registry } from "@web/core/registry";
import { BooleanField } from "@web/views/fields/boolean/boolean_field";

/**
 * Boolean status rendered as a clickable link icon.
 *
 * Extends the core BooleanField (official how-to pattern): the
 * template inherits ``web.BooleanField`` and replaces the checkbox
 * with a link when the value is true. Clicking calls the method
 * named in the ``qc_action`` option through the action service
 * (``doActionButton``, the same path as view buttons) and opens the
 * returned popup action. Used only in the readonly Document
 * Tracking list; clicks are ignored when readonly.
 */
export class QcStatusLinkField extends BooleanField {
    static template = "matiamobility_qc.QcStatusLinkField";
    static props = {
        ...BooleanField.props,
        actionName: { type: String, optional: true },
    };

    async onLinkClick() {
        if (this.props.readonly || !this.props.actionName) {
            return;
        }
        await this.env.services.action.doActionButton({
            name: this.props.actionName,
            type: "object",
            resModel: this.props.record.resModel,
            resId: this.props.record.resId,
        });
    }
}

export const qcStatusLinkField = {
    component: QcStatusLinkField,
    displayName: "QC Status Link",
    supportedTypes: ["boolean"],
    extractProps: ({ options }) => ({ actionName: options.qc_action }),
};

registry.category("fields").add("qc_status_link", qcStatusLinkField);
