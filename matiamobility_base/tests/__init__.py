# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Base module test package (Odoo 19 TransactionCase).

Calistirma (staging, --test-tags ile sinirli):
    odoo-bin -d <db> -i matiamobility_base --test-tags matiamobility_base --stop-after-init
"""
from . import test_sanity
from . import test_conventions
from . import test_supplier_xml_wizard
