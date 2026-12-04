# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Plan need-tree column alignment (arch-assertion, no Odoo env needed).

Header renders 6 columns (Part | TR | US | Needed | Planned | Est. USD).
Every item-row template must render the same number of <td> cells, so the
cells sit under the right header. Covers conditional branches (level-0
input vs child text still yields exactly one Need cell) and the
colspan rows (group header + no-match).
"""

import pathlib
import xml.etree.ElementTree as ET


def _parse_plan_xml():
    """Parse plan.xml and return its root element."""
    xml_path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "static"
        / "src"
        / "xml"
        / "plan.xml"
    )
    return ET.parse(str(xml_path)).getroot()


def _need_tree_header_count(root):
    """Count <th> cells of the need-tree thead (Part/TR/US/...)."""
    for thead in root.iter("thead"):
        ths = thead.findall("tr/th")
        texts = ["".join(th.itertext()) for th in ths]
        if any("Part" in t for t in texts) and any(
            t.strip().startswith("TR") for t in texts
        ):
            return len(ths), texts
    raise AssertionError("need-tree thead (Part/TR/US/...) not found")


def _plan_rows_td_count(root):
    """Count direct <td> children of the PlanRows item-row <tr>."""
    for elem in root.iter("t"):
        if elem.get("t-name") == "matiamobility_planning.PlanRows":
            for tr in elem.iter("tr"):
                if "item-row" in (tr.get("class") or "") or (
                    "item-row" in (tr.get("t-attf-class") or "")
                ):
                    return len(tr.findall("td")), tr
    raise AssertionError("PlanRows item-row <tr> not found")


def test_01_need_tree_header_has_six_columns():
    """Header contract: 6 columns (Part | TR | US | Needed | Planned | Est)."""
    root = _parse_plan_xml()
    count, texts = _need_tree_header_count(root)
    assert count == 6, (
        "need-tree header must have 6 <th> cells, got %d: %r"
        % (count, texts)
    )


def test_02_item_row_cells_match_header():
    """Every item row renders one <td> per header <th> (TR and US split)."""
    root = _parse_plan_xml()
    header_count, _ = _need_tree_header_count(root)
    td_count, _tr = _plan_rows_td_count(root)
    assert td_count == header_count, (
        "item-row has %d <td> cells but header has %d <th> columns; "
        "TR/US must be two cells, not one combined cell"
        % (td_count, header_count)
    )


def test_03_need_cell_single_in_both_level_branches():
    """Need column stays exactly one cell for level-0 input and child text."""
    root = _parse_plan_xml()
    _, tr = _plan_rows_td_count(root)
    tds = tr.findall("td")
    header_count, _ = _need_tree_header_count(root)
    assert len(tds) == header_count, (
        "item-row has %d <td> cells but header has %d <th> columns"
        % (len(tds), header_count)
    )
    # Need cell is the 3rd data cell (after Part, TR, US).
    need_td = tds[3]
    branches = [
        c
        for c in list(need_td)
        if c.tag == "t" and (c.get("t-if") or c.get("t-else") is not None)
    ]
    assert len(branches) == 2, (
        "Need <td> must hold exactly the level-0 input branch and the "
        "child-text branch, got %d conditional children" % len(branches)
    )


def test_04_colspan_rows_cover_full_header_width():
    """Group header and no-match rows span the full header width."""
    root = _parse_plan_xml()
    header_count, _ = _need_tree_header_count(root)
    colspans = []
    for td in root.iter("td"):
        span = td.get("colspan")
        if span is not None:
            # Only the need-tree table rows (group + no-match carry colspan).
            colspans.append(int(span))
    assert colspans, "no colspan rows found in plan.xml"
    for span in colspans:
        assert span == header_count, (
            "colspan=%d does not cover the %d-column header"
            % (span, header_count)
        )
