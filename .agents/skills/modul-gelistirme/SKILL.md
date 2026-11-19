---
name: modul-gelistirme
description: Kullanici yeni bir modul, yeni ozellik, alan/view/wizard eklemek, mevcut matiamobility modulunu genisletmek veya Odoo davranisini degistirmek istediginde kullan. "yeni modul", "ozellik ekle", "modulumuze ekle", "alan ekle", "wizard ekle", "NCR/QC/uretim/satin alma akisini degistir" gibi istekleri kapsar. Iskelet kurma, alan dogrulama, i18n ve test adimlarini otomatik uygular.
---

# Modul Gelistirme Akisi (matiamobility, Odoo 19 CE)

Kullanici komut adi vermez. Istegi okundugunda **hangi yola girilecegine sen karar verirsin**:

## Yol secimi

| Istek | Yol |
| --- | --- |
| "Yeni modul ile yapalim", "yeni bir modul acalim" | **Yeni modul** (asagida A) |
| "Varolan modulumuze ekleyelim", "X modulune ekle" | **Mevcut modul** (asagida B) |
| Belirsiz | En kucuk degisikligi oneren yolu sec ve tek cumleyle gerekce ver (yeni modul = yeni is alani, mevcut modul = ayni is alanina ekleme) |

## A) Yeni modul

1. `matiamobility_<ad>` iskeletini `.opencode/commands/new-module.md` kurallariyla ac
   (manifest 19.0.1.0.0, data sirasi security -> views -> data).
2. `plans/` altina tek dosyalik plan yaz (amac, kapsam, etkilenen moduller, kabul kriteri).
3. Model/view yazarken: `models.Constraint` (asla `_sql_constraints`), `<list>` (asla `<tree>`),
   `attrs`/`states` yok, her metot/docstring dolu.
4. `i18n/tr.po` iskeletini `#. module:` + `#:` satirlariyla olustur.
5. `tests/test_<ad>.py` icinde en az bir `TransactionCase` smoke test.
6. Kapi: `python scripts/lint_i18n.py --strict` -> 0 hata.

## B) Mevcut modul

1. Etkilenen modulu belirle, `plans/` altina kisa plan yaz.
2. Kod yazmadan ONCE her supheli alan/API icin `odoo_19` MCP `fields_get` (veya kucuk
   `search_read`) ile dogrula; sonucu plana ekle. `aggregate_records` kullanma.
3. Degisikligi ilgili modulun `models/`, `views/`, `wizards/`, `data/` altinda yap;
   `__init__.py` ve `__manifest__.py` `data` listesini guncelle.
4. **Schema degisikligi varsa** (yeni/silinen stored alan, data migration):
   `__manifest__.py` `version` artir (ornek `19.0.1.3.121` -> `19.0.1.3.122`).
   Sadece Python/view/asset ise bump gerekmez.
5. Kullaniciya gorunen her yeni metin: kaynak Ingilizce + `i18n/tr.po` Turkce.
6. Etkilenen akis icin test ekle veya guncelle (`tests/`).
7. Kapi: `python scripts/lint_i18n.py --strict` ve `python scripts/check_manifest_bump.py` -> 0 hata.

## Her iki yol icin

- Degisiklikten sonra `docs/discovery.md` sonuna kalici bulgu ekle (overwrite yok).
- Commit'ten once: i18n 0 hata, manifest bump (gerekiyorsa), testler yesil.
- Deploy: `git push main` -> CloudPepper webhook staging+prod'a otomatik pull yapar. Staging'de
  "Auto upgrade module(s) on update" ACIK: manifest `version` bump'i olan modul otomatik upgrade edilir.
  Prod'da auto-upgrade KAPALI: kod gelir, modul upgrade'i manuel (Apps -> Upgrade). Panelde
  "Update now" tetiklemek gerekmez; bump yoksa staging `-u` calismaz.
  gerektigini hatirlat; canli write/servis restart icin onay iste.
- Kullaniciya komut adi sorma veya "su komutu calistir" deme; adimlari sen yurut.

## Kacinilacaklar

- Odoo 15 kaliplari: `tree`, `attrs`, `states`.
- Odoo 20 kaliplari: `ir.access.csv` (19'da `ir.model.access.csv`), `_sql_constraints`.
- Kaynak koda Turkce metin gommek.
- `fields_get` dogrulamasi olmadan yeni alan adi kullanmak.
