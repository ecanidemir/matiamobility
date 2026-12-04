# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Plan need-tree level colors reuse the Capacity format (arch-assertion).

Capacity (`capacity.xml`) marks sub-BOM rows with
`sub-bom-row sub-level-N` on the <tr> and `msp-level-badge msp-lvl-N`
on the badge (styles live once in `planning.scss`, scoped to the shared
`.o_matia_procurement_plan` root). The Plan tree must use the SAME
class names — no copied/duplicated style.
"""

import pathlib
import xml.etree.ElementTree as ET


def _parse(filename):
    """Parse one static XML file under this module."""
    path = (
        pathlib.Path(__file__).resolve().parents[1]
        / "static"
        / "src"
        / "xml"
        / filename
    )
    return ET.parse(str(path)).getroot()


def _plan_rows_tr(root):
    """The PlanRows item-row <tr> element."""
    for elem in root.iter("t"):
        if elem.get("t-name") == "matiamobility_planning.PlanRows":
            for tr in elem.iter("tr"):
                if "item-row" in (tr.get("class") or "") or (
                    "item-row" in (tr.get("t-attf-class") or "")
                ):
                    return tr
    raise AssertionError("PlanRows item-row <tr> not found")


def _capacity_rows_tr(root):
    """The CapacityRows item-row <tr> element (reference format)."""
    for elem in root.iter("t"):
        if elem.get("t-name") == "matiamobility_planning.CapacityRows":
            for tr in elem.iter("tr"):
                if "item-row" in (tr.get("t-attf-class") or ""):
                    return tr
    raise AssertionError("CapacityRows item-row <tr> not found")


def test_01_plan_row_reuses_capacity_level_classes():
    """Plan sub-rows carry the exact Capacity row-tone classes."""
    plan_tr = _plan_rows_tr(_parse("plan.xml"))
    dyn = plan_tr.get("t-attf-class") or ""
    for token in ("sub-bom-row", "sub-level-"):
        assert token in dyn, (
            "PlanRows <tr> must reuse Capacity class %r, got t-attf-class=%r "
            "(copy the capacity.xml expression, invent no new style)"
            % (token, dyn)
        )
    assert "r._level > 8 ? 8 : r._level" in dyn.replace(" ", "").replace(
        "(", ""
    ) or "r._level>8?8:r._level" in dyn.replace(" ", ""), (
        "PlanRows <tr> must clamp the level at 8 like Capacity, got %r" % dyn
    )


def test_02_plan_row_expression_matches_capacity():
    """Same conditional shape as Capacity: level-0 keeps plain item-row."""
    plan_tr = _plan_rows_tr(_parse("plan.xml"))
    cap_tr = _capacity_rows_tr(_parse("capacity.xml"))
    normalize = lambda s: (s or "").replace("item.", "").replace("r.", "")
    assert normalize(plan_tr.get("t-attf-class")) == normalize(
        cap_tr.get("t-attf-class")
    ), (
        "PlanRows row expression diverged from CapacityRows: %r vs %r"
        % (plan_tr.get("t-attf-class"), cap_tr.get("t-attf-class"))
    )


def test_03_level_badge_present_with_capacity_classes():
    """Level badge keeps the shared msp-level-badge msp-lvl-N classes."""
    root = _parse("plan.xml")
    plan_tr = _plan_rows_tr(root)
    badges = [
        el
        for el in plan_tr.iter("span")
        if "msp-level-badge" in (el.get("t-attf-class") or "")
    ]
    assert badges, "PlanRows item-row lost its level badge span"
    assert any("msp-lvl-" in (b.get("t-attf-class") or "") for b in badges), (
        "level badge must carry the shared msp-lvl-N class"
    )
