{
    "name": "Matia Purchase",
    "version": "19.0.1.2.0",
    "category": "Matia",
    "summary": "Matia satinalma eklentileri.",
    "description": """
Matia Purchase
==============

PO onayinca Odoo otomatik RES acar (Stock -> Subcontracting).
Iade sonrasi Odoo otomatik yeni giden acmaz; eksik havada kalir.

Bu modul PO formunda eksigi gosterir (ihtiyac - net - bekleyen)
ve tek butonla tamamlar: Taslak RES varsa ustune ekler,
yoksa yeni taslak acar. Hazir (assigned) fislere dokunmaz.

Ayrica cift yonlu donusum: PO satirinda "Iceride Uret" (fason -> taslak UE),
UE formunda "Fasona Ver" (normal UE -> taslak PO). Yalnizca dokunulmamis
zincirler donusur (done teslimat/uretim varsa buton engeller).
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["purchase", "stock", "mrp", "mrp_subcontracting"],
    "data": [
        "security/ir.model.access.csv",
        "views/purchase_order_views.xml",
        "views/mrp_production_views.xml",
        "views/purchase_convert_wizard_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
