{
    "name": "Matia Manufacturing",
    "version": "19.0.1.0.0",
    "category": "Matia",
    "summary": "Controlled MO produce: time + lot/serial + QC gate.",
    "description": """
Matia Manufacturing
===================

Manufacturing Order kapatma tek kapidan gecer (Produce / Produce All):

* Is emri bazinda gerceklesen sure (dk, Odoo native timeline'a isler).
* Mamul + tuketilen lot/seri zorunlulugu (TEKRMD `26J16B01`, diger `YYWWNN`).
* Stok yetersizse sert durus (urun/konum/elde/ihtiyac detayli).
* QC plani varsa `done+pass` check olmadan kapanis engellenir.
* Fason uretimler (subcontractor) kapsam disi: standard akisa birakilir.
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
