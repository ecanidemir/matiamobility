# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia Mobility base module: shared TR-specific extensions.

Currently provides the ``l10n.tr.tax.office`` registry plus a
``res.partner`` Many2one selection to it, since Odoo 19 CE joins no
tax-office field and the OCA l10n-turkey 19.0 branch is empty.
"""

from . import models
