# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Vendor bill extension: open the supplier-from-XML wizard.

The button is visible on vendor bills (``in_invoice``) that carry an
XML attachment. The XML source is the bill's main attachment first,
then any other XML attachment bound to the bill.
"""

import base64

from odoo import fields, models
from odoo.exceptions import UserError

from .supplier_xml_parser import parse_supplier_party

_MAX_SUPPLIER_XML_BYTES = 5 * 1024 * 1024


def _is_xml_attachment(attachment):
    """Tell whether an attachment looks like an XML file.

    @param attachment: ``ir.attachment`` recordset.
    @return bool: True when the name ends with ``.xml`` or the
        mimetype contains ``xml``.
    """
    if not attachment:
        return False
    name = (attachment.name or "").lower()
    mimetype = (attachment.mimetype or "").lower()
    return name.endswith(".xml") or "xml" in mimetype


class AccountMove(models.Model):
    """Add the supplier-from-XML entry point to vendor bills."""

    _inherit = "account.move"

    has_supplier_xml_attachment = fields.Boolean(
        string="Has Supplier XML Attachment",
        compute="_compute_has_supplier_xml_attachment",
    )

    def _compute_has_supplier_xml_attachment(self):
        """Flag bills that carry an XML attachment (button visibility).

        @param self: ``account.move`` recordset.
        @return: None (sets the flag in place).
        """
        Attachment = self.env["ir.attachment"]
        for move in self:
            if _is_xml_attachment(move.message_main_attachment_id):
                move.has_supplier_xml_attachment = True
                continue
            others = Attachment.search([
                ("res_model", "=", "account.move"),
                ("res_id", "=", move.id),
            ], limit=20)
            move.has_supplier_xml_attachment = any(
                _is_xml_attachment(item) for item in others)

    def _get_supplier_xml_attachment(self):
        """Return the XML attachment to read supplier data from.

        Preference order: the main attachment when it is XML, then the
        first XML attachment bound to the bill, then the main
        attachment as a last resort (parsing will fail cleanly).

        @param self: Single ``account.move`` record.
        @return: ``ir.attachment`` record, or an empty recordset.
        """
        self.ensure_one()
        main = self.message_main_attachment_id
        if _is_xml_attachment(main):
            return main
        others = self.env["ir.attachment"].search([
            ("res_model", "=", "account.move"),
            ("res_id", "=", self.id),
        ], limit=50)
        for item in others:
            if _is_xml_attachment(item):
                return item
        return main

    def action_open_supplier_xml_wizard(self):
        """Open the supplier-from-XML preview wizard for this bill.

        Partner resolution order: the partner already selected on the
        bill, then a partner matching the XML tax identification
        number, otherwise a new partner is previewed.

        @param self: Single vendor bill record.
        @return dict: ``ir.actions.act_window`` for the wizard.
        @raises UserError: When the bill has no XML attachment or the
            XML cannot be parsed.
        """
        self.ensure_one()
        if self.state != "draft":
            raise UserError(self.env._(
                "Only draft vendor bills can use the supplier-from-XML "
                "wizard."))
        attachment = self._get_supplier_xml_attachment()
        if not attachment:
            raise UserError(self.env._(
                "No XML attachment found on this bill. Attach the "
                "supplier XML file first."))
        if not attachment.datas:
            raise UserError(self.env._(
                "Could not read a supplier party from the attached "
                "XML file."))
        try:
            xml_bytes = base64.b64decode(attachment.datas)
        except (ValueError, TypeError) as exc:
            raise UserError(self.env._(
                "Could not read a supplier party from the attached "
                "XML file.")) from exc
        if len(xml_bytes) > _MAX_SUPPLIER_XML_BYTES:
            raise UserError(self.env._(
                "The XML attachment is too large (maximum 5 MB)."))
        try:
            parsed = parse_supplier_party(xml_bytes)
        except ValueError as exc:
            raise UserError(self.env._(
                "Could not read a supplier party from the attached "
                "XML file.")) from exc

        partner = self.partner_id
        if not partner and parsed.get("vat"):
            partner = self.env["res.partner"].search(
                [("vat", "=", parsed["vat"])], limit=1)

        wizard = self.env["account.move.supplier.xml.wizard"]
        country, country_note = wizard._resolve_country(parsed)
        state = wizard._resolve_state(country, parsed.get("city"))
        tax_office, tax_note = wizard._resolve_tax_office(
            parsed.get("tax_office_name"))
        notes = "\n".join(filter(None, [country_note, tax_note]))

        tag_labels = []
        if parsed.get("mersis_no"):
            tag_labels.append("MERSISNO: " + parsed["mersis_no"])
        if parsed.get("ticaret_sicil_no"):
            tag_labels.append("TICARETSICILNO: " + parsed["ticaret_sicil_no"])

        values = {
            "move_id": self.id,
            "partner_id": partner.id if partner else False,
            "parsed_is_person": bool(parsed.get("is_person")),
            "mersis_no": parsed.get("mersis_no") or False,
            "ticaret_sicil_no": parsed.get("ticaret_sicil_no") or False,
            "note": notes or False,
            "tags_display": ", ".join(tag_labels) or False,
            "old_name": partner.name if partner else False,
            "old_vat": partner.vat if partner else False,
            "old_email": partner.email if partner else False,
            "old_phone": partner.phone if partner else False,
            "old_street": partner.street if partner else False,
            "old_city": partner.city if partner else False,
            "old_zip": partner.zip if partner else False,
            "old_country_id": partner.country_id.id if partner else False,
            "old_state_id": partner.state_id.id if partner else False,
            "old_tax_office_id": (
                partner.l10n_tr_tax_office_id.id if partner else False),
            "old_is_company": partner.is_company if partner else False,
            "new_name": parsed.get("name") or False,
            "new_vat": parsed.get("vat") or False,
            "new_email": parsed.get("email") or False,
            "new_phone": parsed.get("phone") or False,
            "new_street": parsed.get("street") or False,
            "new_city": parsed.get("city") or False,
            "new_zip": parsed.get("zip") or False,
            "new_country_id": country.id if country else False,
            "new_state_id": state.id if state else False,
            "new_tax_office_id": tax_office.id if tax_office else False,
        }
        wizard_record = wizard.create(values)
        action = self.env.ref(
            "matiamobility_base.action_account_move_supplier_xml_wizard"
        ).read()[0]
        action["res_id"] = wizard_record.id
        action["target"] = "new"
        return action
