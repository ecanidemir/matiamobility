/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Boolean status rendered as a clickable link icon.
 *
 * Used by the Document Tracking matrix: the column keeps its normal
 * boolean header (Instruction / Drawing / Photo), but a tick becomes
 * a link that calls the method named in the ``qc_action`` option on
 * the record and opens the returned action (PDF popup). Empty when
 * the boolean is false. Only used in the readonly tracking list.
 */
export class QcStatusLinkField extends Component {
    static template = "matiamobility_qc.QcStatusLinkField";
    static props = {
        ...standardFieldProps,
        actionName: { type: String, optional: true },
    };

    get value() {
        return this.props.record.data[this.props.name];
    }

    async onLinkClick(ev) {
        ev.preventDefault();
        if (!this.props.actionName || !this.props.record.resId) {
            return;
        }
        const orm = this.env.services.orm;
        const result = await orm.call(
            this.props.record.model,
            this.props.actionName,
            [[this.props.record.resId]]
        );
        if (result) {
            await this.env.services.action.doAction(result);
        }
    }
}

export const qcStatusLinkField = {
    component: QcStatusLinkField,
    displayName: "QC Status Link",
    supportedTypes: ["boolean"],
    extractProps: ({ options }) => ({ actionName: options.qc_action }),
};

registry.category("fields").add("qc_status_link", qcStatusLinkField);
