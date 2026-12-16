{
    "name": "Matia Inventory",
    "version": "19.0.1.2.26",
    "category": "Matia",
    "summary": "Matia inventory extensions (negative stock block, clear quantities, putaway check).",
    "description": """
Matia Inventory
===============

Every outgoing move whose source location is ``internal`` (delivery, internal
transfer, MO consumption, scrap, NCR exit) is checked before
``stock.move._action_done``. If on-hand quantity does not cover demand,
validation stops with ``ValidationError``.

* Inventory adjustments (``is_inventory``) are exempt — counted qty is >= 0.
* Non-storable products (``is_storable=False``) are exempt.
* Incoming moves (source not internal) are exempt.
* Subcontractor stock locations are exempt (vendor stock is not counted;
  linked MO completion supplies the receipt in the same transaction).
* Error messages report product, location, and exact shortage.
* Header button on transfers to clear done quantities on open lines.
* Validation clears Picked flags left on cancelled lines: core flags every
  move when it validates without a picked open line, cancelled moves keep
  that flag and the next validation would otherwise move nothing.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["stock", "sale", "purchase"],
    "external_dependencies": {"python": ["openpyxl"]},
    "data": [
        "security/ir.model.access.csv",
        "security/inventory_security.xml",
        "views/stock_picking_views.xml",
        "views/stock_pdf_views.xml",
        "views/product_pdf_preview_views.xml",
        "views/stock_quant_views.xml",
        "views/stock_lot_views.xml",
        "views/product_template_views.xml",
        "views/putaway_check_wizard_views.xml",
        "views/putaway_missing_wizard_views.xml",
        "views/line_import_wizard_views.xml",
        "reports/stock_picking_compact.xml",
        "data/stock_quant_cleanup.xml",
        "data/putaway_check.xml",
        "data/putaway_missing.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "matiamobility_inventory/static/src/js/**/*",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
