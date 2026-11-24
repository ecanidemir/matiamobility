{
    "name": "Matia Manufacturing",
    "version": "19.0.1.2.72",
    "category": "Matia",
    "summary": "Slim MO produce: time gate with auto confirm/start.",
    "description": """
Matia Manufacturing
===================

Closing a manufacturing order goes through a single gate (Produce / Produce All):

* Draft orders are confirmed automatically (Plan/Start hidden).
* Sequential pre-checks (stock availability, finished lots) run before
  the duration window opens.
* Actual time per work order (minutes, above one minute) is entered in
  the slim window; orders are started, finished, then stamped.
* Components are picked on the order form; Check availability fills
  only the empty lines, Unreserve clears the selection too.
* Subcontract manufacturing is out of scope and follows the standard flow.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["mrp", "stock", "matiamobility_inventory"],
    "data": [
        "security/ir.model.access.csv",
        "views/produce_wizard_views.xml",
        "views/mrp_production_views.xml",
        "reports/mrp_production_report.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "matiamobility_manufacturing/static/src/**/*.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
