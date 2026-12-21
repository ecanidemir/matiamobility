{
    "name": "Matia Mobility Base",
    "version": "19.0.2.2.7",
    "category": "Matia",
    "summary": "Shared TR-specific base extensions (TCMB rates).",
    "description": """
Matia Mobility Base
===================

Shared infrastructure customizations kept as code (infra-as-code,
noupdate="0" records only):

* Vendor bills: preview/confirmed creation or update of the supplier
  partner from the bill's UBL XML attachment (tax office matched to
  the Nilvera registry, MERSISNO/TICARETSICILNO tags added).
* ``res.currency``: daily TCMB rate import (cron) + manual refresh and
  30-day backfill buttons; URLs come from ``ir.config_parameter``
  (no hardcoded endpoints). Backfill covers every TRY-based company,
  like the cron; days without TCMB data (weekends/holidays) count as
  skipped, not errors.
    """,
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": [
        "base",
        "l10n_tr_nilvera_einvoice",
        "l10n_tr_nilvera_einvoice_extended",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/res_currency_views.xml",
        "views/account_move_views.xml",
        "views/account_move_supplier_xml_wizard_views.xml",
        "data/cron_jobs.xml",
        "data/module_update.xml",
        "data/menu_access.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "matiamobility_base/static/src/scss/mobile_pwa_fix.scss",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
