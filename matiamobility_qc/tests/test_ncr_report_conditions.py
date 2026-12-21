# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""NCR report Yes/No conditions (pure unit test, no database needed).

The five Impact flags are Yes/No selections: a bare ``t-if`` truthiness
check treats ``"no"`` as true and prints the wrong row. Every report
condition on these flags must compare against ``'yes'`` explicitly.
Run locally without Odoo::

    python -m unittest matiamobility_qc.tests.test_ncr_report_conditions
"""

import pathlib
import re
import unittest

_REPORT = (
    pathlib.Path(__file__).resolve().parent.parent
    / "reports"
    / "ncr_report.xml"
)

_IMPACT_FLAGS = (
    "distributed_affected",
    "customer_notification_required",
    "advisory_required",
    "supplier_notified",
    "capa_required",
)

_CONDITION = re.compile(
    r"doc\.(%s)\b(\s*[!=]=\s*'yes')?" % "|".join(_IMPACT_FLAGS)
)
_IF_ATTR = re.compile(r't-if="([^"]+)"')


class TestNcrReportConditions(unittest.TestCase):
    """Impact flags are only ever compared to ``'yes'`` in the report."""

    def test_impact_flags_compare_to_yes(self):
        """No bare truthiness check remains on a Yes/No flag.

        Only ``t-if`` conditions count: plain ``t-field`` displays
        of the flag value itself are fine.
        """
        text = _REPORT.read_text(encoding="utf-8")
        bare = []
        for attr in _IF_ATTR.findall(text):
            bare.extend(
                match.group(0)
                for match in _CONDITION.finditer(attr)
                if not match.group(2)
            )
        self.assertEqual(
            bare,
            [],
            "Report compares these flags to 'yes', never bare: %s"
            % bare,
        )

    def test_yes_no_blank_render_expected_rows(self):
        """The ``== 'yes'`` form renders the intended rows only."""
        row = "doc.capa_required == 'yes'"
        no_reason_row = (
            "doc.advisory_required != 'yes' and doc.advisory_no_reason"
        )

        def render(condition, **values):
            return bool(
                eval(condition, {}, {"doc": _Fake(values)})  # noqa: S307
            )

        self.assertTrue(render(row, capa_required="yes"))
        self.assertFalse(render(row, capa_required="no"))
        self.assertFalse(render(row, capa_required=None))
        self.assertTrue(
            render(
                no_reason_row,
                advisory_required="no",
                advisory_no_reason="Rationale.",
            )
        )
        self.assertTrue(
            render(
                no_reason_row,
                advisory_required=None,
                advisory_no_reason="Rationale.",
            )
        )
        self.assertFalse(
            render(
                no_reason_row,
                advisory_required="yes",
                advisory_no_reason="Rationale.",
            )
        )
        self.assertFalse(
            render(
                no_reason_row,
                advisory_required="no",
                advisory_no_reason=False,
            )
        )

    def test_zero_qty_consumption_rows_hidden(self):
        """Zero-quantity consumed rows never render; empty shows a note."""
        text = _REPORT.read_text(encoding="utf-8")
        self.assertIn('t-if="cline.product_uom_qty"', text)
        self.assertIn(
            "sum(doc.rework_job_ids.mapped("
            "'consumption_ids.product_uom_qty'))",
            text,
        )
        self.assertIn("No parts were consumed from stock.", text)

    def test_report_shows_source_docs_and_impact_answers(self):
        """Source documents, Yes/No answers and supplementary docs print."""
        text = _REPORT.read_text(encoding="utf-8")
        for field in (
            "doc.picking_id",
            "doc.production_id",
            "doc.qc_check_id",
            "doc.x_purchase_order_id",
            "doc.distributed_affected",
            "doc.customer_notification_required",
            "doc.advisory_required",
            "doc.supplier_notified",
            "doc.capa_required",
            "supp_pickings",
            "supp_scraps",
            "job.labor_hours",
            "job.verify_verdict",
        ):
            self.assertIn(field, text)


class _Fake:
    """Attribute access over a dict (stands in for a record)."""

    def __init__(self, values):
        self._values = values

    def __getattr__(self, name):
        return self._values[name]


if __name__ == "__main__":
    unittest.main()
