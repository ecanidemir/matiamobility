---
description: Yeni matiamobility_* modulu iskeletini kurallara uygun ac (Odoo 19 CE)
agent: build
---

Yeni bir Odoo 19 CE modulu iskeleti olustur. Modul adi: **$ARGUMENTS**

Kurallar (`.agents/rules.md` ve `AGENTS.md` gecerli):

1. Klasor adi `matiamobility_<ad>`; kok `C:\work\20-projects\odoo\matiamobility\`.
2. Dosya yapisi:
   ```
   matiamobility_<ad>/
     __init__.py
     __manifest__.py
     models/__init__.py
     models/<ad>.py
     views/<ad>_views.xml
     security/ir.model.access.csv
     i18n/tr.po
     tests/__init__.py
     tests/test_<ad>.py
   ```
3. `__manifest__.py`: `name`, `version` = `19.0.1.0.0`, `category` = `Matia`, `license` = `AGPL-3`,
   `author` = `Matia Robotics`, `depends` = yalnizca gercekten gereken moduller,
   `data` sirasi: `security/ir.model.access.csv` -> `security/*.xml` -> `views/*.xml` -> `data/*.xml`.
4. Model dosyasi: `models.Model`, `_name`, `_description`, her model/metot icin docstring.
   KISITLAR: `_sql_constraints` YASAK -> `models.Constraint("UNIQUE(...)", _("..."))`.
   `tree`/`attrs`/`states` YASAK.
5. View: `<list>` kullan (`<tree>` degil), `invisible`/`readonly` python-expr ile.
6. Tum kullanici metinleri kaynak kodda **Ingilizce**; `i18n/tr.po` icinde Turkce karsiliklari
   (`#. module:` ve `#:` satirlariyla).
7. `tests/test_<ad>.py`: `TransactionCase`, en az bir smoke test (model create + alan okuma),
   `@tagged("post_install", "-at_install")` gerekmiyorsa sade tut.
8. Iskeleti kurduktan sonra `python scripts/lint_i18n.py` calistir; hata varsa duzelt.
9. Dosyalari olusturduktan sonra olusturulan yol listesini ve sonraki adimi (`plans/` dosyasi,
   `fields_get` dogrulamasi) tek paragrafta raporla.

Mevcut modullerden kopyalama yapma; sifirdan ve yukaridaki kurallarla yaz.
