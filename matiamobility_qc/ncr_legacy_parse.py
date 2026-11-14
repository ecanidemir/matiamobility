# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Extract the plain definition text from a migrated Odoo 15 NCR note table.

Background: the Odoo 15 migration copied the whole legacy HTML note table
(``1) ...`` header row, definition + reporter signature row, ``2) Decision``
row, ...) verbatim into ``defect_description``, so the form shows the header
and signature rows as table cells. This helper returns only the section-1
definition text with the reporter signature stripped. Inputs that do not
match the known legacy shape return ``None`` so the caller leaves them
untouched.

No Odoo import here on purpose: the function is pure stdlib so it can be
unit-tested without a database.
"""

import html as _html
import re

# Accent folding (1:1 per character, so regex match spans stay valid on the
# original text). Applied after lowercasing: ``MAYIS`` lowercases to
# ``mayıs`` first, then the dotless i folds to ``i``.
_FOLD_MAP = str.maketrans(
    {
        "ğ": "g",
        "Ğ": "g",
        "ü": "u",
        "Ü": "u",
        "ş": "s",
        "Ş": "s",
        "ı": "i",
        "İ": "i",
        "ö": "o",
        "Ö": "o",
        "ç": "c",
        "Ç": "c",
    }
)


def _fold(text):
    """Lowercase and fold accents to ASCII (span-safe).

    The dotted capital ``İ`` must become ``i`` *before* lowercasing:
    ``"İ".lower()`` yields two characters (``i`` + combining dot), which
    would break both matching and span arithmetic.
    """
    text = text.replace("İ", "i").replace("I", "ı")
    return text.lower().translate(_FOLD_MAP)


_TR_MONTHS = (
    "ocak|subat|mart|nisan|mayis|haziran|temmuz|agustos|eylul|ekim|kasim|aralik"
)
# Reporter names seen in the migrated corpus (folded): the leading ``saban``
# also covers the ``Sabann`` typo; the bare ``saban`` covers ``Saban`` alone.
_TR_NAMES = r"sabann?\s+dim|aydin\s+yilmaz|saban"
_TR_DATE = (
    r"(?:\d{1,2}\s*\.?\s*(?:" + _TR_MONTHS + r")\s*\d{4}|\d{1,2}\.\d{1,2}\.\d{4})"
)
RE_TR_SIGNATURE = re.compile(r"\s*(?:" + _TR_NAMES + r")\s*\.?\s*" + _TR_DATE)
RE_TR_BARE_DATE_AT_END = re.compile(
    r"\s*\d{1,2}\s*\.?\s*(?:" + _TR_MONTHS + r")\s*\d{4}\s*$"
)
RE_EN_SIGNATURE = re.compile(
    r"\s*(?:kenneth\s+jacobs|ken\s+jacobs|sydnee\s+warner)"
    r"\s*\.?\s*\d{1,2}/\d{1,2}/\d{4}"
)

RE_TABLE_ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
RE_TABLE_CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
RE_LINE_BREAK = re.compile(r"<br\s*/?>", re.I)
RE_TAG = re.compile(r"<[^>]+>")
RE_BLANK = re.compile(r"[ \t]+")


def _cell_text(cell_html):
    """Inner cell HTML to plain text (line breaks kept as newlines)."""
    text = RE_LINE_BREAK.sub("\n", cell_html)
    text = RE_TAG.sub("", text)
    text = _html.unescape(text).replace("\xa0", " ")
    return text


def _clean_section_text(raw):
    """Strip reporter signatures; ``None`` when nothing remains."""
    folded = _fold(raw)
    spans = [m.span() for m in RE_TR_SIGNATURE.finditer(folded)]
    spans += [m.span() for m in RE_EN_SIGNATURE.finditer(folded)]
    text = raw
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    # A trailing bare date (day + month name + year, no reporter name) is the
    # signature date in this corpus; strip it only at the very end.
    tail = RE_TR_BARE_DATE_AT_END.search(_fold(text))
    if tail:
        text = text[: tail.start()]
    lines = [RE_BLANK.sub(" ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line]
    if not lines:
        return None
    # A leading signature leaves its separator behind (" - definition").
    lines[0] = lines[0].lstrip("-–—:; ")
    lines = [line for line in lines if line]
    if not lines:
        return None
    return "<br/>".join(lines)


def extract_definition(note_html):
    """Return the section-1 definition text of a legacy NCR note table.

    :param note_html: ``defect_description`` value as stored.
    :return: plain definition text (``<br/>``-joined when multi-line), or
        ``None`` when the value is not a recognized legacy table or the
        section-1 cell is empty.
    """
    if not note_html or "<table" not in note_html.lower():
        return None
    rows = RE_TABLE_ROW.findall(note_html)
    if len(rows) < 2:
        return None
    header = _fold(_cell_text(rows[0]))
    if "uygunsuzlugun tanimi" not in header and "nc description" not in header:
        return None
    cells = RE_TABLE_CELL.findall(rows[1])
    if not cells:
        return None
    return _clean_section_text(_cell_text(cells[0]))
