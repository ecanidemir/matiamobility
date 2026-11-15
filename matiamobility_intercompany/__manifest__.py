{
    "name": "Matia Intercompany Transfer",
    "version": "19.0.1.2.1",
    "summary": "Start company transfers from Inventory and carry quantities "
    "and lot/serial numbers to the matching purchase receipt",
    "category": "Inventory/Inventory",
    "license": "AGPL-3",
    "author": "Matia Robotics",
    "depends": [
        "purchase",
        "purchase_sale_inter_company",
        "sale_stock",
        "purchase_stock",
        "stock",
    ],
    "data": [
        "security/ir.model.access.csv",
        "views/purchase_order_views.xml",
        "views/sale_order_views.xml",
        "views/stock_picking_views.xml",
        "views/intercompany_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
}
