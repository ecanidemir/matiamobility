{
    "name": "Matia Inventory Negative Block",
    "version": "19.0.1.0.0",
    "category": "Matia",
    "summary": "Negatif stoga dusen cikis/MO/hurda hareketini sert engeller.",
    "description": """
Matia Inventory Negative Block
===============================

Kaynak lokasyonu ``internal`` olan her cikis (teslimat, internal transfer,
MO tuketim, hurda, NCR cikisi) ``stock.move._action_done`` oncesinde kontrol
edilir. Eldeki miktar talebi karsilamiyorsa ``ValidationError`` ile durur.

* Sayim duzeltmeleri (``is_inventory``) muaf — sayilan adet zaten >= 0.
* Stok tutulmayan urunler (``is_storable=False``) muaf.
* Girisler (kaynak internal degil) muaf.
* Hata mesaji urun + konum + miktari acik yazar.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["stock"],
    "data": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
