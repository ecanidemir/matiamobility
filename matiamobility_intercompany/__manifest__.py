{
    "name": "Matia Intercompany Transfer",
    "version": "19.0.1.0.0",
    "summary": "Carry quantities and lot/serial numbers from an intercompany "
    "delivery to the matching purchase receipt",
    "category": "Inventory/Inventory",
    "license": "AGPL-3",
    "author": "Matia Robotics",
    "depends": [
        "purchase_sale_inter_company",
        "sale_stock",
        "purchase_stock",
    ],
    "data": [
        "views/stock_picking_views.xml",
    ],
    "installable": True,
    "application": False,
}
