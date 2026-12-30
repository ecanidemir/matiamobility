# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Tests for the supplier-from-XML parser and wizard.

All fixtures are fictional minimal UBL documents; no real personal
or company data is embedded. Tax numbers are generated from fictional
9-digit bases with the standard TR checksums so they are structurally
valid but belong to nobody.

Run on a server (TransactionCase needs the Odoo test runner):

    odoo-bin -d <db> -i matiamobility_base \
        --test-tags matiamobility_base --stop-after-init
"""

import base64

from odoo.tests.common import TransactionCase, tagged

from odoo.addons.matiamobility_base.models.supplier_xml_parser import (
    parse_supplier_party,
)


def _make_tckn(base9):
    """Append the standard TCKN checksums to a fictional 9-digit base.

    10th digit = ((odd-position sum) * 7 - even-position sum) mod 10;
    11th digit = (sum of the first 10 digits) mod 10.

    @param base9: Fictional 9-digit string (first digit nonzero).
    @return str: 11-digit checksum-valid fictional TCKN.
    """
    digits = [int(ch) for ch in base9]
    odd_sum = digits[0] + digits[2] + digits[4] + digits[6] + digits[8]
    even_sum = digits[1] + digits[3] + digits[5] + digits[7]
    tenth = (odd_sum * 7 - even_sum) % 10
    eleventh = (sum(digits) + tenth) % 10
    return base9 + str(tenth) + str(eleventh)


def _make_vkn(base9):
    """Append the standard VKN checksum digit to a fictional 9-digit base.

    For positions 1..9: temp = (digit + (10 - position)) mod 10; when
    nonzero, temp = (temp * 2 ** (10 - position)) mod 9. The check
    digit is (10 - (total mod 10)) mod 10.

    @param base9: Fictional 9-digit string.
    @return str: 10-digit checksum-valid fictional VKN.
    """
    total = 0
    for position, ch in enumerate(base9, start=1):
        temp = (int(ch) + (10 - position)) % 10
        if temp:
            temp = (temp * (2 ** (10 - position))) % 9
        total += temp
    check = (10 - (total % 10)) % 10
    return base9 + str(check)


TEST_VKN = _make_vkn("123456789")
TEST_TCKN = _make_tckn("123456789")


def _ubl(party_inner):
    """Wrap party XML in a minimal UBL invoice skeleton.

    @param party_inner: XML content of the ``cac:Party`` element.
    @return bytes: Complete fictional UBL document.
    """
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
        ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">'
        "<cac:AccountingSupplierParty><cac:Party>"
        + party_inner
        + "</cac:Party></cac:AccountingSupplierParty></Invoice>"
    )
    return xml.encode("utf-8")


COMPANY_PARTY = (
    "<cac:PartyName><cac:Name>ACME TEST SUPPLIER LTD</cac:Name></cac:PartyName>"
    f'<cac:PartyIdentification><cac:ID schemeID="VKN">{TEST_VKN}</cac:ID>'
    "</cac:PartyIdentification>"
    '<cac:PartyIdentification><cac:ID schemeID="MERSISNO">1111 2222-3333 4444</cac:ID>'
    "</cac:PartyIdentification>"
    '<cac:PartyIdentification><cac:ID schemeID="TICARETSICILNO">12345</cac:ID>'
    "</cac:PartyIdentification>"
    '<cac:PartyIdentification><cac:ID schemeID="SUBENO">7</cac:ID>'
    "</cac:PartyIdentification>"
    "<cac:PostalAddress>"
    "<cac:StreetName>1 Test Street</cac:StreetName>"
    "<cac:AdditionalStreetName>Block B</cac:AdditionalStreetName>"
    "<cac:CityName>Test City</cac:CityName>"
    "<cac:PostalZone>34000</cac:PostalZone>"
    '<cac:Country><cac:Name>Turkiye</cac:Name></cac:Country>'
    "</cac:PostalAddress>"
    "<cac:PartyTaxScheme><cac:TaxScheme>"
    "<cac:Name>Testville</cac:Name>"
    "</cac:TaxScheme></cac:PartyTaxScheme>"
    "<cac:Contact>"
    "<cac:Telephone>05000000000</cac:Telephone>"
    "<cac:ElectronicMail>test@example.invalid</cac:ElectronicMail>"
    "</cac:Contact>"
)

PERSON_PARTY = (
    "<cac:PartyName><cac:Name/></cac:PartyName>"
    "<cac:Person>"
    "<cac:FirstName>Test</cac:FirstName>"
    "<cac:FamilyName>Person</cac:FamilyName>"
    "</cac:Person>"
    f'<cac:PartyIdentification><cac:ID schemeID="TCKN">{TEST_TCKN}</cac:ID>'
    "</cac:PartyIdentification>"
    "<cac:PartyTaxScheme><cac:TaxScheme>"
    "<cac:Name>Testville</cac:Name>"
    "</cac:TaxScheme></cac:PartyTaxScheme>"
)

REGISTRATION_PARTY = (
    "<cac:PartyName><cac:Name/></cac:PartyName>"
    "<cac:RegistrationName>REGISTERED TEST SUPPLIER</cac:RegistrationName>"
    f'<cac:PartyIdentification><cac:ID schemeID="VKN">{TEST_VKN}</cac:ID>'
    "</cac:PartyIdentification>"
    "<cac:PartyTaxScheme><cac:TaxScheme>"
    "<cac:Name>Testville</cac:Name>"
    "</cac:TaxScheme></cac:PartyTaxScheme>"
)


@tagged("matiamobility_base")
class TestSupplierXmlParser(TransactionCase):
    """Parser unit tests over fictional UBL fixtures."""

    def test_checksum_helpers_produce_valid_numbers(self):
        """Generated fictional numbers pass their own TR checksums."""
        digits = [int(ch) for ch in TEST_TCKN]
        odd_sum = digits[0] + digits[2] + digits[4] + digits[6] + digits[8]
        even_sum = digits[1] + digits[3] + digits[5] + digits[7]
        self.assertEqual(digits[9], (odd_sum * 7 - even_sum) % 10)
        self.assertEqual(digits[10], sum(digits[:10]) % 10)
        self.assertEqual(len(TEST_VKN), 10)
        self.assertEqual(len(TEST_TCKN), 11)

    def test_scheme_map_company(self):
        """Company fixture: complete scheme map, VKN is the tax ID."""
        parsed = parse_supplier_party(_ubl(COMPANY_PARTY))
        self.assertEqual(parsed["identifications"]["VKN"], TEST_VKN)
        self.assertNotIn("TCKN", parsed["identifications"])
        self.assertEqual(parsed["identifications"]["SUBENO"], "7")
        # Codes are cleaned of spaces/hyphens.
        self.assertEqual(parsed["mersis_no"], "1111222233334444")
        self.assertEqual(parsed["ticaret_sicil_no"], "12345")
        self.assertEqual(parsed["vat"], TEST_VKN)
        self.assertEqual(parsed["vat_scheme"], "VKN")
        self.assertFalse(parsed["is_person"])

    def test_party_name_and_tax_scheme_name(self):
        """PartyName is used and the tax scheme (office) name is read."""
        parsed = parse_supplier_party(_ubl(COMPANY_PARTY))
        self.assertEqual(parsed["name"], "ACME TEST SUPPLIER LTD")
        self.assertEqual(parsed["tax_office_name"], "Testville")
        self.assertEqual(parsed["email"], "test@example.invalid")
        self.assertEqual(parsed["phone"], "05000000000")
        self.assertEqual(parsed["street"], "1 Test Street Block B")
        self.assertEqual(parsed["city"], "Test City")
        self.assertEqual(parsed["zip"], "34000")

    def test_person_name_fallback_and_is_person(self):
        """Empty PartyName falls back to Person; Person+TCKN is a person."""
        parsed = parse_supplier_party(_ubl(PERSON_PARTY))
        self.assertEqual(parsed["name"], "Test Person")
        self.assertEqual(parsed["vat"], TEST_TCKN)
        self.assertEqual(parsed["vat_scheme"], "TCKN")
        self.assertTrue(parsed["is_person"])

    def test_registration_name_fallback(self):
        """Empty PartyName falls back to RegistrationName (not a person)."""
        parsed = parse_supplier_party(_ubl(REGISTRATION_PARTY))
        self.assertEqual(parsed["name"], "REGISTERED TEST SUPPLIER")
        self.assertEqual(parsed["vat"], TEST_VKN)
        self.assertFalse(parsed["is_person"])

    def test_missing_supplier_party_raises(self):
        """XML without AccountingSupplierParty raises ValueError."""
        with self.assertRaises(ValueError):
            parse_supplier_party(b"<Invoice><cac:Other/></Invoice>")


@tagged("matiamobility_base")
class TestSupplierXmlWizard(TransactionCase):
    """Wizard flows: open-from-bill preview and confirm create/update."""

    def setUp(self):
        """Create a throwaway tax office and a draft vendor bill.

        @return: None.
        """
        super().setUp()
        self.office = self.env[
            "l10n_tr_nilvera_einvoice_extended.tax.office"
        ].create({"name": "Testville Vergi Dairesi Mudurlugu", "code": 990001})
        # Fresh demo-less DBs have no purchase journal; create one here
        # (same find-or-create pattern as the purchase module tests).
        journal = self.env["account.journal"].search(
            [("company_id", "=", self.env.company.id),
             ("type", "=", "purchase")], limit=1)
        if not journal:
            journal = self.env["account.journal"].create({
                "name": "TEST Supplier XML Bills",
                "code": "SUPX",
                "type": "purchase",
                "company_id": self.env.company.id,
            })
        self.move = self.env["account.move"].create({
            "move_type": "in_invoice",
            "journal_id": journal.id,
        })

    def _make_wizard(self, parsed, partner=False):
        """Build a wizard prefilled from parsed XML values.

        @param parsed: Dict from ``parse_supplier_party``.
        @param partner: Existing partner to update, or False.
        @return: The created wizard record.
        """
        Wizard = self.env["account.move.supplier.xml.wizard"]
        office, _note = Wizard._resolve_tax_office(parsed["tax_office_name"])
        country, _note = Wizard._resolve_country(parsed)
        return Wizard.create({
            "move_id": self.move.id,
            "partner_id": partner.id if partner else False,
            "parsed_is_person": parsed["is_person"],
            "mersis_no": parsed["mersis_no"] or False,
            "ticaret_sicil_no": parsed["ticaret_sicil_no"] or False,
            "new_name": parsed["name"] or False,
            "new_vat": parsed["vat"] or False,
            "new_email": parsed["email"] or False,
            "new_phone": parsed["phone"] or False,
            "new_street": parsed["street"] or False,
            "new_city": parsed["city"] or False,
            "new_zip": parsed["zip"] or False,
            "new_country_id": country.id if country else False,
            "new_tax_office_id": office.id if office else False,
        })

    def test_resolve_tax_office_matches_short_name(self):
        """Short XML office name matches the full registry entry."""
        Wizard = self.env["account.move.supplier.xml.wizard"]
        office, note = Wizard._resolve_tax_office("Testville")
        self.assertEqual(office, self.office)
        self.assertFalse(note)

    def test_open_wizard_from_bill_attachment_preview_only(self):
        """Opening the wizard fills the preview without writing anything."""
        self.env["ir.attachment"].create({
            "name": "test-supplier.xml",
            "res_model": "account.move",
            "res_id": self.move.id,
            "mimetype": "text/xml",
            "datas": base64.b64encode(_ubl(COMPANY_PARTY)).decode("ascii"),
        })
        action = self.move.action_open_supplier_xml_wizard()
        wizard = self.env["account.move.supplier.xml.wizard"].browse(
            action["res_id"])
        self.assertEqual(wizard.move_id, self.move)
        self.assertFalse(wizard.partner_id)
        self.assertEqual(wizard.new_name, "ACME TEST SUPPLIER LTD")
        self.assertEqual(wizard.new_vat, TEST_VKN)
        self.assertEqual(wizard.new_email, "test@example.invalid")
        self.assertEqual(wizard.new_tax_office_id, self.office)
        self.assertTrue(wizard.new_country_id)
        # Cancel semantics: confirm was never called, nothing is written.
        self.assertFalse(self.move.partner_id)
        self.assertFalse(self.env["res.partner"].search(
            [("vat", "=", TEST_VKN)], limit=1))

    def test_confirm_creates_partner_with_tags(self):
        """Confirm without a partner creates it, with MERSIS/TICARET tags."""
        parsed = parse_supplier_party(_ubl(COMPANY_PARTY))
        wizard = self._make_wizard(parsed)
        wizard.action_confirm()
        partner = self.move.partner_id
        self.assertTrue(partner, "Bill must point at the created partner")
        self.assertEqual(partner.name, "ACME TEST SUPPLIER LTD")
        self.assertEqual(partner.vat, TEST_VKN)
        self.assertTrue(partner.is_company)
        self.assertEqual(partner.l10n_tr_tax_office_id, self.office)
        tag_names = {(tag.parent_id.name, tag.name)
                     for tag in partner.category_id}
        self.assertIn(("MERSISNO", "1111222233334444"), tag_names)
        self.assertIn(("TICARETSICILNO", "12345"), tag_names)

    def test_confirm_overwrites_preselected_partner(self):
        """Confirm overwrites filled fields of the preselected partner."""
        partner = self.env["res.partner"].create({
            "name": "Old Test Name",
            "email": "old@example.invalid",
            "phone": "03120000000",
            "is_company": True,
        })
        self.move.write({"partner_id": partner.id})
        parsed = parse_supplier_party(_ubl(COMPANY_PARTY))
        wizard = self._make_wizard(parsed, partner=partner)
        wizard.action_confirm()
        partner.invalidate_recordset()
        self.assertEqual(partner.name, "ACME TEST SUPPLIER LTD")
        self.assertEqual(partner.email, "test@example.invalid")
        self.assertEqual(partner.phone, "05000000000")
        self.assertEqual(partner.vat, TEST_VKN)
        self.assertEqual(partner.l10n_tr_tax_office_id, self.office)
        self.assertTrue(partner.is_company)
