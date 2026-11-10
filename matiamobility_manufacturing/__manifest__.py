{
    "name": "Matia Manufacturing",
    "version": "19.0.1.0.1",
    "category": "Matia",
    "summary": "Controlled MO produce: time + lot/serial + QC gate.",
    "description": """
Matia Manufacturing
===================

Closing a manufacturing order goes through a single gate (Produce / Produce All):

* Actual time per work order (minutes, written to the native Odoo timeline).
* Mandatory finished product + consumed lot/serial (TEKRMD ``26J16B01``,
  others ``YYWWNN``).
* Hard stop when stock is insufficient (product/location/on-hand/demand detail).
* If a QC plan exists, closing is blocked until a ``done+pass`` check exists.
* Subcontract manufacturing is out of scope and follows the standard flow.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["mrp", "stock"],
    "data": [
        "security/ir.model.access.csv",
        "views/produce_wizard_views.xml",
        "views/mrp_production_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
