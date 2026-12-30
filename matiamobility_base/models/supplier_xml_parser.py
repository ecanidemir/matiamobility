# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Parser for the supplier party of a UBL TR 1.2 invoice XML.

The parser is deliberately namespace-agnostic: it matches elements by
their local name, so it works with the standard UBL namespaces as well
as with documents that omit them. Only the
``cac:AccountingSupplierParty`` subtree is read.
"""

import re

from lxml import etree

_CODE_CLEAN_RE = re.compile(r"[\s-]+")


def _local(tag):
    """Return the local part of an XML tag name.

    @param tag: Full tag name, possibly namespaced.
    @return str: Tag name without namespace.
    """
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _children(element, name):
    """Return direct children of ``element`` with the given local name.

    @param element: Parent XML element (may be None).
    @param name: Local element name to match.
    @return list: Matching child elements, in document order.
    """
    if element is None:
        return []
    return [child for child in element if _local(child.tag) == name]


def _child(element, name):
    """Return the first direct child with the given local name.

    @param element: Parent XML element (may be None).
    @param name: Local element name to match.
    @return: The first matching child element, or None.
    """
    matches = _children(element, name)
    return matches[0] if matches else None


def _path(element, *names):
    """Follow a chain of local names from ``element``.

    @param element: Starting XML element (may be None).
    @param names: Sequence of local element names to descend.
    @return: The element at the end of the chain, or None.
    """
    current = element
    for name in names:
        current = _child(current, name)
        if current is None:
            return None
    return current


def _text(element):
    """Return the stripped text content of an element.

    @param element: XML element (may be None).
    @return str: Stripped text, or an empty string.
    """
    if element is None or element.text is None:
        return ""
    return element.text.strip()


def _attr(element, wanted):
    """Return an attribute value matched case-insensitively by name.

    @param element: XML element (may be None).
    @param wanted: Attribute local name, e.g. ``schemeID``.
    @return str: Attribute value, or an empty string.
    """
    if element is None:
        return ""
    for key, value in element.attrib.items():
        if _local(key).lower() == wanted.lower():
            return (value or "").strip()
    return ""


def clean_code(value):
    """Remove spaces and hyphens from an identification code.

    @param value: Raw identification code text.
    @return str: Code without whitespace or hyphens.
    """
    return _CODE_CLEAN_RE.sub("", value or "")


def _find_supplier_party(root):
    """Find the ``AccountingSupplierParty`` element anywhere in the tree.

    @param root: Root element of the parsed document.
    @return: The supplier party element, or None when absent.
    """
    for element in root.iter():
        if _local(element.tag) == "AccountingSupplierParty":
            return element
    return None


def parse_supplier_party(xml_bytes):
    """Parse supplier data from UBL invoice XML bytes.

    Name resolution order: ``PartyName/Name``, then
    ``RegistrationName``, then ``Person`` first + family name. The tax
    identification number prefers scheme ``VKN``, then ``TCKN``, then
    ``VKN_TCKN``.

    @param xml_bytes: Raw XML document bytes.
    @return dict: Supplier values with keys ``name``, ``vat``,
        ``vat_scheme``, ``identifications``, ``email``, ``phone``,
        ``street``, ``city``, ``zip``, ``country_name``,
        ``country_code``, ``tax_office_name``, ``mersis_no``,
        ``ticaret_sicil_no`` and ``is_person``. Empty values are
        empty strings; ``is_person`` is True only when a ``Person``
        element carries a first or family name (a TCKN scheme alone
        does not make the party a person).
    @raises ValueError: When the XML cannot be parsed or contains no
        ``AccountingSupplierParty`` element.
    """
    try:
        parser = etree.XMLParser(
            resolve_entities=False, no_network=True, recover=False,
        )
        root = etree.fromstring(xml_bytes, parser=parser)
    except (etree.XMLSyntaxError, TypeError, ValueError) as exc:
        raise ValueError("Unparseable XML document") from exc

    supplier = _find_supplier_party(root)
    if supplier is None:
        raise ValueError("No AccountingSupplierParty element found")
    party = _child(supplier, "Party")
    if party is None:
        raise ValueError("No Party element inside AccountingSupplierParty")

    identifications = {}
    for identification in _children(party, "PartyIdentification"):
        # UBL puts schemeID on the ID child element, not the wrapper.
        id_element = _child(identification, "ID")
        scheme = _attr(id_element, "schemeID").upper()
        value = clean_code(_text(id_element))
        if scheme and value:
            identifications.setdefault(scheme, value)

    vat = ""
    vat_scheme = ""
    for scheme in ("VKN", "TCKN", "VKN_TCKN"):
        if identifications.get(scheme):
            vat = identifications[scheme]
            vat_scheme = scheme
            break

    person = _child(party, "Person")
    person_first = _text(_child(person, "FirstName"))
    person_family = _text(_child(person, "FamilyName"))
    is_person = bool(person_first or person_family)
    name = _text(_path(party, "PartyName", "Name"))
    if not name:
        name = _text(_path(party, "PartyName")) or _text(
            _child(party, "RegistrationName"))
    if not name and person is not None:
        name = " ".join(filter(None, [person_first, person_family]))

    address = _child(party, "PostalAddress")
    street = " ".join(filter(None, [
        _text(_child(address, "StreetName")),
        _text(_child(address, "AdditionalStreetName")),
    ]))
    country = _child(address, "Country")

    contact = _child(party, "Contact")
    tax_office_name = _text(
        _path(party, "PartyTaxScheme", "TaxScheme", "Name"))

    return {
        "name": name,
        "vat": vat,
        "vat_scheme": vat_scheme,
        "identifications": identifications,
        "email": _text(_child(contact, "ElectronicMail")),
        "phone": _text(_child(contact, "Telephone")),
        "street": street,
        "city": _text(_child(address, "CityName")),
        "zip": _text(_child(address, "PostalZone")),
        "country_name": _text(_child(country, "Name")),
        "country_code": _attr(country, "identificationCode").upper(),
        "tax_office_name": tax_office_name,
        "mersis_no": identifications.get("MERSISNO", ""),
        "ticaret_sicil_no": identifications.get("TICARETSICILNO", ""),
        "is_person": is_person,
    }
