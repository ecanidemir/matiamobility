import { registry } from "@web/core/registry";
import {
    Many2ManyTagsField,
    many2ManyTagsField,
} from "@web/views/fields/many2many_tags/many2many_tags_field";
import { useOpenMany2XRecord } from "@web/views/fields/relational_utils";

// Lot/serial tags that open their record.
//
// The transfer Operations tab shows lot_ids as tags. A tag click used to be
// inert there: the form-only `edit_tags` option (form.many2many_tags) is not
// applied to fields parsed inside an embedded <list> (the list arch parser
// resolves widgets with viewType "list"), and the plain tags widget has no
// click handler. This widget adds one: clicking a tag opens the lot form in a
// dialog, where the Description can be filled in without leaving the transfer.
export class LotTagsOpenField extends Many2ManyTagsField {
    setup() {
        super.setup();
        this.openLotRecord = useOpenMany2XRecord({
            resModel: this.relation,
            fieldString: this.string,
            activeActions: { create: false, write: true },
            onRecordSaved: async (record) => {
                const tagRecord = this.props.record.data[
                    this.props.name
                ].records.find((r) => r.resId === record.resId);
                if (tagRecord) {
                    await tagRecord.load();
                }
            },
        });
    }

    getTagProps(record) {
        const props = super.getTagProps(record);
        // Only the pointer cursor is driven by canEdit in TagsList.
        props.canEdit = true;
        props.onClick = () => {
            this.openLotRecord(
                { resId: record.resId, context: this.props.context },
                true
            );
        };
        return props;
    }
}

registry.category("fields").add("lot_tags_open", {
    ...many2ManyTagsField,
    component: LotTagsOpenField,
});
