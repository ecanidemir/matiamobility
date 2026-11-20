// Copyright 2026 Matia Robotics
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
/** Square checkbox that saves on click for the Quality / Settings / Users list.
 *
 * A plain boolean cell can only be clicked inside an editable list. That
 * list has to stay read-only (NCR Managers have no write access to the
 * user record on purpose), so the base boolean checkbox is inert there.
 * This widget keeps the checkbox look and saves the single field right
 * away, exactly like the core boolean toggle does.
 */
import { registry } from "@web/core/registry";
import {
    booleanField,
    BooleanField,
} from "@web/views/fields/boolean/boolean_field";

export class NcrUserToggleField extends BooleanField {
    /**
     * @override
     * @param {boolean} newValue
     */
    async onChange(newValue) {
        this.state.value = newValue;
        await this.props.record.update(
            { [this.props.name]: newValue },
            { save: true }
        );
    }
}

export const ncrUserToggleField = {
    ...booleanField,
    component: NcrUserToggleField,
};

registry.category("fields").add("ncr_user_toggle", ncrUserToggleField);
