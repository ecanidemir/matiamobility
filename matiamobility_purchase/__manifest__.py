{
    "name": "Matia Purchase",
    "version": "19.0.1.9.38",
    "category": "Matia",
    "summary": "Matia purchase and subcontracting extensions.",
    "description": """
Matia Purchase
==============

When a purchase order is confirmed, Odoo automatically creates a Resupply
(Stock -> Subcontracting) transfer. After a return, Odoo does not create a
new outgoing transfer automatically, so the shortage stays in the air.

This module shows the shortage on the purchase order form
(required - net - pending) and completes it with a single button: it appends
to a draft Resupply transfer if one exists, otherwise to the assigned
transfer already carrying most of the need, otherwise it creates a new draft.
Existing reservations are never amended.

It also adds two-way conversion: "Produce In-House" on a PO line
(subcontract -> draft MO) and "Convert to Subcontract" on an MO form
(normal MO -> draft subcontract PO). Only untouched chains are converted;
if a delivery or production is done, the button is blocked.

A subcontract receipt cannot be validated before its components were sent
(RES): the received quantity must stay covered by the sent net.

An over-receipt (done beyond demand) opens a confirmation wizard instead:
it grows the PO line and the subcontract MO together, then waits for the
scaled RES to be validated before the receipt.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": [
        "purchase",
        "stock",
        "mrp",
        "mrp_subcontracting",
        "mrp_landed_costs",
        "stock_landed_costs",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/purchase_order_views.xml",
        "views/mrp_production_views.xml",
        "views/purchase_convert_wizard_views.xml",
        "views/purchase_move_wizard_views.xml",
        "views/res_oversupply_wizard_views.xml",
        "views/in_overreceipt_wizard_views.xml",
        "views/stock_picking_docs_views.xml",
        "views/subcontract_audit_wizard_views.xml",
        "data/purchase_ppv_data.xml",
        "data/subcontract_audit_cron.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
