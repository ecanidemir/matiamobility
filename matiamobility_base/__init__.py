# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Matia Mobility base module: shared TR-specific extensions.

Currently provides the daily TCMB exchange-rate import. The former
``l10n.tr.tax.office`` registry and ``x_vergi_dairesi_id`` partner
field were removed after migrating partner tax offices to the core
Nilvera field (``l10n_tr_tax_office_id``).
"""

from . import models
