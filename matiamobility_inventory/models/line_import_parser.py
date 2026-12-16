# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Shared Excel parser: part code + quantity lists for order/transfer wizards.

The parser is pure Python (only dependency: ``openpyxl``). It reads a
two-column ``.xlsx`` sheet — column A holds the product's internal reference
(``product.product.default_code``), column B the quantity — and returns clean
``(code, qty)`` pairs plus structured row errors. Product lookup and record
creation stay in the wizard, so this module never touches the ORM.
"""

import base64
import io
import math

from openpyxl import load_workbook


def _normalize_header(value):
    """Normalize a header cell for keyword comparison.

    @param value: raw cell value (any type).
    @return: compact lowercase key without spaces or underscores.
    """
    text = "" if value is None else str(value)
    return text.casefold().strip().replace(" ", "").replace("_", "")


CODE_KEYS = frozenset({
    "kod", "code", "defaultcode", "internalreference", "internalref",
    "partcode", "productcode", "itemcode", "stockcode",
    "urunkodu", "parcakodu", "stokkodu", "malzemekodu",
    "urun", "parca", "malzeme", "product", "part", "item",
})

QTY_KEYS = frozenset({
    "miktar", "adet", "qty", "quantity", "quantities", "amount", "count",
})


def _parse_quantity(value):
    """Parse an Excel quantity cell to a positive float.

    Comma decimals (Turkish Excel) are accepted.

    @param value: raw cell value (number or text).
    @return: quantity as float.
    @raise ValueError: when the value is not a positive finite number.
    """
    if isinstance(value, bool):
        raise ValueError("boolean is not a quantity")
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = "" if value is None else str(value).strip().replace(",", ".")
        number = float(text)
    if not math.isfinite(number) or number <= 0:
        raise ValueError("quantity must be positive")
    return number


def _looks_like_header(first_cell, second_cell):
    """Decide whether the first non-empty row is a header row.

    Both conditions must hold: the first cell matches a known header
    keyword AND the second cell is not a valid quantity. This keeps
    fail-fast intact — a broken first data row (bad quantity, empty code)
    is reported as an error, never silently skipped — while a product code
    that happens to equal a keyword (e.g. "PART") still imports when its
    quantity is numeric.

    @param first_cell: raw value of column A.
    @param second_cell: raw value of column B.
    @return: True when the row should be skipped as a header.
    """
    key = _normalize_header(first_cell)
    if key not in CODE_KEYS and key not in QTY_KEYS:
        return False
    try:
        _parse_quantity(second_cell)
    except (TypeError, ValueError):
        return True
    return False


def parse_code_qty_file(data_b64):
    """Parse a two-column (code, quantity) .xlsx payload.

    Extra columns are ignored. Fully empty rows are skipped. Nothing is
    written anywhere; the caller validates the returned errors first
    (fail-fast: no partial imports).

    @param data_b64: base64-encoded .xlsx content.
    @return: (rows, errors, header_skipped) where rows is a list of
        (code, qty) tuples in file order, errors a list of
        (excel_row_number, reason, raw_value) with reason ``"empty_code"``
        or ``"bad_qty"``, and header_skipped tells whether the first row
        was treated as a header.
    @raise ValueError: when the payload cannot be read as .xlsx.
    """
    raw = base64.b64decode(data_b64)
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    sheet = book.active
    rows = []
    errors = []
    header_skipped = False
    first_seen = False
    for lineno, record in enumerate(sheet.iter_rows(values_only=True), start=1):
        code_cell = record[0] if len(record) > 0 else None
        qty_cell = record[1] if len(record) > 1 else None
        if (code_cell is None or str(code_cell).strip() == "") and (
            qty_cell is None or str(qty_cell).strip() == ""
        ):
            continue
        if not first_seen:
            first_seen = True
            if _looks_like_header(code_cell, qty_cell):
                header_skipped = True
                continue
        code = "" if code_cell is None else str(code_cell).strip()
        if not code:
            errors.append((lineno, "empty_code", qty_cell))
            continue
        try:
            qty = _parse_quantity(qty_cell)
        except (TypeError, ValueError):
            errors.append((lineno, "bad_qty", qty_cell))
            continue
        rows.append((code, qty))
    return rows, errors, header_skipped
