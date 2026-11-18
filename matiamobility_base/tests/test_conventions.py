# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html)
"""Convention gate: Odoo 15 / Odoo 20 patterns are forbidden in this repo.

Runs without a database, so it also works outside Odoo:

    python -m unittest matiamobility_base.tests.test_conventions

The same checks run in CI through ``--test-tags /matiamobility_base``.
"""

import ast
import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
MODULES = sorted(REPO_ROOT.glob("matiamobility_*"))

XML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
XML_BANNED = (
    (re.compile(r"<tree[\s>]"), "<tree> view (Odoo 15); use <list>"),
    (re.compile(r"\battrs\s*="), "attrs= (Odoo 15); use invisible/readonly/required expressions"),
    (re.compile(r"\bstates\s*="), "states= (Odoo 15); use invisible/readonly expressions"),
)


def _source_files(module, suffix):
    return sorted(module.rglob(f"*{suffix}"))


def _has_sql_constraints(path):
    """True only for a real ``_sql_constraints`` assignment, not a comment."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "_sql_constraints":
                    return True
    return False


class TestConventions(unittest.TestCase):
    """Static checks over the module sources."""

    def test_xml_uses_odoo19_patterns(self):
        problems = []
        for module in MODULES:
            for path in _source_files(module, ".xml"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                text = XML_COMMENT.sub("", text)
                for pattern, message in XML_BANNED:
                    if pattern.search(text):
                        problems.append(f"{path.relative_to(REPO_ROOT)}: {message}")
        self.assertEqual([], problems, "\n".join(problems))

    def test_python_avoids_removed_orm_helpers(self):
        problems = [
            f"{path.relative_to(REPO_ROOT)}: _sql_constraints (removed in Odoo 19); use models.Constraint"
            for module in MODULES
            for path in _source_files(module, ".py")
            if path.name != "__init__.py" and _has_sql_constraints(path)
        ]
        self.assertEqual([], problems, "\n".join(problems))

    def test_every_module_has_tr_translation(self):
        missing = [
            module.name
            for module in MODULES
            if module.name != "matiamobility_archive" and not (module / "i18n" / "tr.po").exists()
        ]
        self.assertEqual([], missing, f"i18n/tr.po yok: {missing}")


if __name__ == "__main__":
    unittest.main()
