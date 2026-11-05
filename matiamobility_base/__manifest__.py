{
    "name": "Matia Mobility Base",
    "version": "19.0.1.1.0",
    "category": "Matia",
    "summary": "Shared TR-specific base extensions (tax office registry).",
    "description": """
Matia Mobility Base
===================

Shared infrastructure customizations kept as code (infra-as-code,
noupdate="0" records only):

* ``l10n.tr.tax.office``: Turkish tax office registry (vergi dairesi,
  1053 GIB-coded records seeded from Odoo 15). Odoo 19 CE ships no
  such field and OCA/l10n-turkey 19.0 is empty, so the registry lives
  here. Codes are the stable Nilvera phase-2 join key.
* ``res.partner``: ``x_vergi_dairesi_id`` selection to the registry
  (prevents typos vs free text).
    """,
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["base"],
    "data": [
        "security/ir.model.access.csv",
        "views/res_partner_views.xml",
        "data/l10n.tr.tax.office.csv",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
