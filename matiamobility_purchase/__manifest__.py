{
    "name": "Matia Purchase Subcontract",
    "version": "19.0.1.0.0",
    "category": "Matia",
    "summary": "Fason resupply eksik takip: PO + BOM vs net RES + tek tusla tamamlama.",
    "description": """
Matia Purchase Subcontract
==========================

PO onayinca Odoo otomatik RES acar (Stock -> Subcontracting).
Iade sonrasi Odoo otomatik yeni giden acmaz; eksik havada kalir.

Bu modul PO formunda eksigi gosterir (ihtiyac - net - bekleyen)
ve tek butonla tamamlar: Taslak RES varsa ustune ekler,
yoksa yeni taslak acar. Hazir (assigned) fislere dokunmaz.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["purchase", "stock", "mrp"],
    "data": [
        "views/purchase_order_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
