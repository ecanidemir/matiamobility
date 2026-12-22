/** @odoo-module **/

import { registry } from "@web/core/registry";
import { BooleanField } from "@web/views/fields/boolean/boolean_field";

/**
 * Boolean status rendered as a clickable link icon.
 *
 * Used by the Document Tracking matrix: the column keeps its normal
 * boolean header (Instruction / Drawing / Photo), but a tick becomes
 * a link that calls the method named in the ``qc_action`` option on
 * the record and opens the returned action (PDF popup). Empty when
 * the boolean is false. Only used in the readonly tracking list.
 */
export class QcStatusLinkField extends BooleanField {
    static template = "matiamobility_qc.QcStatusLinkField";

    async onLinkClick() {
        const actionName = this.props.options && this.props.options.qc_action;
        if (!actionName || !this.props.record.resId) {
            return;
        }
        const result = await this.env.services.rpc(
            `/web/dataset/call_button/${this.props.record.model}/${actionName}`,
            [this.props.record.resId]
        );
        if (result) {
            await this.env.services.action.doAction(result);
        }
    }
}

registry.category("fields").add("qc_status_link", QcStatusLinkField);
