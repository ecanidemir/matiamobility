# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Wizard that creates/updates a supplier partner from invoice XML.

The wizard is opened from a vendor bill that carries an XML
attachment. It shows the current partner values (or blanks for a new
partner) next to the values parsed from the XML. Nothing is written
until the user confirms with ``action_confirm``.
"""

import re
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import UserError

from .supplier_xml_parser import clean_code


def _fold(value):
    """Fold a text to a comparable lowercase ASCII form.

    @param value: Original text (may be empty).
    @return str: Folded text without Turkish diacritics.
    """
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    replacements = {"\u0131": "i", "\u015f": "s", "\u011f": "g"}
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return " ".join(text.lower().split())


def _tax_office_key(value):
    """Return the comparable core of a tax office name.

    Strips the common suffixes (tax office directorate / tax office)
    so that e.g. ``Mesir`` matches ``Mesir Tax Office Directorate`` in
    Turkish registry wording.

    @param value: Tax office name, from XML or from the registry.
    @return str: Folded core name without the generic suffix words.
    """
    suffixes = (
        "vergi dairesi mudurlugu",
        "vergi dairesi mud.",
        "vergi dairesi",
        "vergi mudurlugu",
    )
    folded = _fold(value)
    for suffix in suffixes:
        if folded.endswith(suffix):
            folded = folded[: -len(suffix)].strip()
            break
    return folded.strip(" .")


class AccountMoveSupplierXmlWizard(models.TransientModel):
    """Preview and confirm supplier creation/update from invoice XML."""

    _name = "account.move.supplier.xml.wizard"
    _description = "Create/Update Supplier from XML"

    move_id = fields.Many2one(
        "account.move", string="Vendor Bill", required=True, ondelete="cascade",
    )
    partner_id = fields.Many2one(
        "res.partner", string="Supplier Partner", ondelete="set null",
        help="Existing partner that will be updated. Empty means a new "
             "partner will be created on confirm.",
    )
    parsed_is_person = fields.Boolean()
    mersis_no = fields.Char()
    ticaret_sicil_no = fields.Char()
    is_company = fields.Boolean(
        string="Is a Company", compute="_compute_is_company",
    )
    old_is_company = fields.Boolean(string="Current Is a Company", readonly=True)
    note = fields.Text(string="Notes", readonly=True)
    tags_display = fields.Char(string="Tags to Add", readonly=True)

    old_name = fields.Char(string="Current Name", readonly=True)
    old_vat = fields.Char(string="Current Tax ID", readonly=True)
    old_email = fields.Char(string="Current Email", readonly=True)
    old_phone = fields.Char(string="Current Phone", readonly=True)
    old_street = fields.Char(string="Current Street", readonly=True)
    old_city = fields.Char(string="Current City", readonly=True)
    old_zip = fields.Char(string="Current ZIP", readonly=True)
    old_country_id = fields.Many2one(
        "res.country", string="Current Country", readonly=True)
    old_state_id = fields.Many2one(
        "res.country.state", string="Current State", readonly=True)
    old_tax_office_id = fields.Many2one(
        "l10n_tr_nilvera_einvoice_extended.tax.office",
        string="Current Tax Office", readonly=True)

    new_name = fields.Char(string="New Name")
    new_vat = fields.Char(string="New Tax ID")
    new_email = fields.Char(string="New Email")
    new_phone = fields.Char(string="New Phone")
    new_street = fields.Char(string="New Street")
    new_city = fields.Char(string="New City")
    new_zip = fields.Char(string="New ZIP")
    new_country_id = fields.Many2one("res.country", string="New Country")
    new_state_id = fields.Many2one("res.country.state", string="New State")
    new_tax_office_id = fields.Many2one(
        "l10n_tr_nilvera_einvoice_extended.tax.office",
        string="New Tax Office")

    @api.depends("parsed_is_person")
    def _compute_is_company(self):
        """Derive the company/person flag from the parsed party kind.

        @param self: Wizard recordset.
        @return: None (sets ``is_company`` in place).
        """
        for wizard in self:
            wizard.is_company = not wizard.parsed_is_person

    def _resolve_country(self, parsed):
        """Resolve the XML country to a ``res.country`` record.

        @param self: Wizard recordset (used for ``env`` access).
        @param parsed: Dict returned by ``parse_supplier_party``.
        @return tuple: (country record or empty recordset, note
            string or empty string).
        """
        Country = self.env["res.country"]
        code = (parsed.get("country_code") or "").strip().upper()
        if code:
            country = Country.search([("code", "=", code)], limit=1)
            if country:
                return country, ""
        name = (parsed.get("country_name") or "").strip()
        if not name:
            return Country, ""
        if _fold(name) in ("turkiye", "turkey"):
            country = Country.search([("code", "=", "TR")], limit=1)
            if country:
                return country, ""
        country = Country.search([("name", "ilike", name)], limit=1)
        if country:
            return country, ""
        note = self.env._(
            "Country '%s' from the XML was not matched to a country "
            "record; the country field was left empty.") % name
        return Country, note

    def _resolve_state(self, country, city_name):
        """Resolve the XML city name to a ``res.country.state`` record.

        @param self: Wizard recordset (used for ``env`` access).
        @param country: ``res.country`` recordset (may be empty).
        @param city_name: City name from the XML postal address.
        @return: State record, or an empty recordset when unmatched.
        """
        if not country or not city_name:
            return self.env["res.country.state"]
        wanted = _fold(city_name)
        states = self.env["res.country.state"].search(
            [("country_id", "=", country.id)])
        for state in states:
            if _fold(state.name) == wanted:
                return state
        return self.env["res.country.state"]

    def _resolve_tax_office(self, tax_office_name):
        """Match an XML tax office name to the Nilvera tax office registry.

        The XML carries a short office name (e.g. ``Mesir``); the
        registry holds full names (e.g. ``Mesir Vergi Dairesi
        Mudurlugu``). Names are compared after folding and suffix
        stripping. No record is ever created here.

        @param self: Wizard recordset (used for ``env`` access).
        @param tax_office_name: Tax office name from the XML.
        @return tuple: (tax office record or empty recordset, note
            string or empty string).
        """
        Office = self.env["l10n_tr_nilvera_einvoice_extended.tax.office"]
        name = (tax_office_name or "").strip()
        if not name:
            return Office, ""
        wanted = _tax_office_key(name)
        for office in Office.search([]):
            if _tax_office_key(office.name) == wanted:
                return office, ""
        note = self.env._(
            "Tax office '%s' from the XML was not matched to an "
            "existing tax office record; the tax office field was "
            "left empty.") % name
        return Office, note

    def _get_or_create_supplier_tag(self, parent_name, code):
        """Find or create a child partner tag under a named parent.

        @param self: Wizard recordset (used for ``env`` access).
        @param parent_name: Parent category name, e.g. ``MERSISNO``.
        @param code: Identification code from the XML (cleaned here).
        @return: The ``res.partner.category`` child record.
        """
        Category = self.env["res.partner.category"]
        parent = Category.search(
            [("name", "=", parent_name), ("parent_id", "=", False)],
            limit=1)
        if not parent:
            parent = Category.create({"name": parent_name})
        cleaned = clean_code(code)
        child = Category.search(
            [("name", "=", cleaned), ("parent_id", "=", parent.id)],
            limit=1)
        if not child:
            child = Category.create(
                {"name": cleaned, "parent_id": parent.id})
        return child

    def action_confirm(self):
        """Create or update the supplier partner with the previewed values.

        Only fields listed in the preview (with a non-empty new value)
        are written; tags from MERSISNO / TICARETSICILNO are added and
        the vendor bill is pointed at the resulting partner.

        @param self: Wizard recordset (single record).
        @return dict: ``ir.actions.client`` success notification.
        """
        self.ensure_one()
        if self.move_id.state != "draft":
            raise UserError(self.env._(
                "Only draft vendor bills can use the supplier-from-XML "
                "wizard."))
        created = not self.partner_id
        if created and not (self.new_name or "").strip():
            raise UserError(self.env._(
                "Supplier name is empty. A new partner cannot be "
                "created without a name."))

        values = {}
        for field_name in ("new_name", "new_vat", "new_email", "new_phone",
                           "new_street", "new_city", "new_zip"):
            value = (getattr(self, field_name) or "").strip()
            if value:
                target = field_name[4:]
                values[target] = clean_code(value) if target == "vat" else value
        if self.new_country_id:
            values["country_id"] = self.new_country_id.id
        if self.new_state_id:
            values["state_id"] = self.new_state_id.id
        if self.new_tax_office_id:
            values["l10n_tr_tax_office_id"] = self.new_tax_office_id.id
        # The company/person flag is only set on creation; an existing
        # partner is never converted between person and company.
        if created:
            values["is_company"] = bool(self.is_company)

        tag_commands = []
        for parent_name, code in (
            ("MERSISNO", self.mersis_no),
            ("TICARETSICILNO", self.ticaret_sicil_no),
        ):
            cleaned = clean_code(code or "")
            if cleaned:
                tag = self._get_or_create_supplier_tag(parent_name, cleaned)
                tag_commands.append((4, tag.id))
        if tag_commands:
            # res.partner tags live in category_id (res.partner.category);
            # there is no tag_ids field on the model.
            values["category_id"] = tag_commands

        Partner = self.env["res.partner"]
        if created:
            partner = Partner.create(values)
            message = self.env._(
                "Supplier '%s' created from XML.") % partner.name
        else:
            partner = self.partner_id
            partner.write(values)
            message = self.env._(
                "Supplier '%s' updated from XML.") % partner.name

        if self.move_id.partner_id != partner:
            self.move_id.write({"partner_id": partner.id})

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Supplier from XML"),
                "message": message,
                "type": "success",
                "sticky": False,
            },
        }
