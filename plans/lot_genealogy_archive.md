# Lot Genealogy Archive (15 → 19, salt-okunur soy agaci)

Tarih: 2026-11-19. Durum: onayli (kullanici "evet"). Hedef: 19'da eski tarihli
her lot/seri kartina tiklayinca alt bilesenlerin lot/seri bilgisi gorunecek.

## 1. Olcu (15 yedegi `matia.odoobulut.com.zip`, `dump.sql` streaming parse)

- Lot 3951 (TR ~1292, US ~2659). 19'da 3948 kart var (`m2_lot_staging.log`), harita %99.9.
- MO 3358 (done 1455, cancel 1630). Bitmis lot ureten done MO: 602, uretilen lot: 595.
- Tuketim satiri (done MO, mamul-haric): 25476 (lotlu 13813 + lotsuz 11663).
  Farkli bilesen lotu: 1457. TEKRMD alt kumesi: 152 done MO, 18600 satir.
- Giris satiri (uretim-disi lot, uretim-bagsiz): 3458 satir / 1860 farkli lot
  (tedarikci bilgisi icin, lot basina en son giris alinir).
- Toplam import: ~25.5k uretim + ~1.9k giris = ~27.4k satir, tek seferlik.

## 2. Neden hareket olarak degil, arsiv modeli olarak

- Acilis kuantlari yazildi; tarihi hareket replay stoku ikiye katlar, mali kilit
  + degerleme patlar, `15-arsiv` MO kabuklariyla cakisir. Yol kapali.
- 15'te bitmis seri `stock.move.line.lot_id`'de DEGIL, `mrp.production.lot_producing_id`'de
  durur; tuketim `production_id` + bilesen `lot_id` ile bagli. 19'daki built-in
  Traceability butonu (`stock.view_production_lot_form`, `action 203`) eski lotlarda
  bos kalir — bu model o boslugu doldurur, 19'da uretilenlerde cekirdek iz zaten var
  (ornek: `WHUS/MO/26-00071` seri `26J23B01`, 11/11 tuketim satiri lotlu).

## 3. Tasarim (`matiamobility_inventory`, bump 19.0.1.2.5 -> 19.0.1.2.6)

- YENI model `matiamobility.lot.genealogy` (tablo, salt-arsiv):
  `finished_lot_id` (M2O stock.lot, required, index),
  `kind` (Selection manufactured/receipt, required),
  `component_product_id` (M2O product.product, uretimde zorunlu),
  `component_lot_id` (M2O stock.lot, nullable — lotsuz sarf),
  `quantity` Float, `product_uom_id` (M2O uom.uom, nullable),
  `source_ref_15` Char required (`15:WHUS/MO/23-00023` / `15:WHUS/IN/24-00112`),
  `source_date_15` Date nullable, `partner_id` (M2O res.partner, giris tedarikcisi),
  `company_id` (M2O res.company, required — bitmis lotun sirketi).
  Kapi: `@api.constrains` uretimde urun sarti; `_description` + docstring sart.
- `_inherit = 'stock.lot'` (ayni dosya degil, `models/stock_lot.py`): `genealogy_line_ids`
  One2many (store yok, kolon yok — pencere riski yok).
- View `views/stock_lot_views.xml`: `stock.view_production_lot_form` inherit,
  `//group[@name='main_group']` sonrasina `<notebook>` + "15 Genealogy" sayfasi
  (icinde `genealogy_line_ids` `<list>` salt-okunur). Menu/action YOK (erisim lot uzerinden).
- Security: csv'ye 2 satir (user read; manager r/w/c, unlink yok) + `security/inventory_security.xml`
  ir.rule: user `['|', ('company_id','=',False), ('company_id','in',company_ids)]`... company
  required oldugu icin pratikte `[('company_id','in',company_ids)]`; manager `(1,=,1)`.
- i18n: kaynak EN + `i18n/tr.po` TR (`#. module:` + `#:` occurrence sart).
- Test `tests/test_lot_genealogy.py` (`@tagged('post_install','-at_install')`):
  uretim satiri gorunumu, uretim-urunsuz ValidationError, giris satiri bilesensiz OK.
  Kosu: staging `--test-enable --test-tags /matiamobility_inventory` (manuel, `-u` kosturmaz).

## 4. Canli sema kaniti (staging degil prod MCP salt-okunur — metadata, veri yok)

- `stock.lot` fields_get: `name` char, `product_id` M2O, `company_id` M2O, `ref` char,
  `product_qty` float, `location_id` M2O, `note` html; `active` YOK (domain'siz yaz).
- `stock.view_production_lot_form` (id 687) arch: `<sheet>` > `button_box` (Traceability
  action 203 dahil) + `group name="main_group"` (Information + Inventory) — anchor gecerli.
  Miras: sale_stock/purchase_stock/stock_account form inheritleri aynen calisir.
- Test deseni: `product.product.create({"name","tracking":"lot","is_storable":True})` +
  `stock.lot.create(...)` (manufacturing `test_produce_wizard.py` kanitli).

## 5. Import `scripts/migrate_from_15/m6_genealogy.py` (dry-run varsayilan)

- Header-driven COPY parser (kolon sirasi ezberlenmez), streaming zip okuma.
- Haritalar: `m2_lot_staging.log` (15 lot -> 19), `m2_import_staging.log` + varyant
  cozumu (m3 deseni), `uom` ad-eslesmesi, partner `m4_import_staging.log`, `s2p_*` prod icin.
- Uretim: done MO + lot_producing -> bitmis lot19; tuketim satirlari birebir
  (lotsuzlar TEK satir, ezilmez). Giris: uretim-disi lot basina en son giris
  (tedarikci maplenemezse `partner_id` bos + log).
- `TARGET` staging varsayilan, `--prod` ile prod; `--write` olmadan yazma yok;
  resume `scratch/m6_genealogy_<target>.log` (15ml-id -> 19id); ilerleme her 500 satirda.
- Hacim 27k create: tek seferlik, saat-mertebesi surer; staging once, prod ayri onayli.

## 6. Kapilar + sira

1. Kod: model + view + security + i18n + test + manifest bump + plan (bu dosya).
2. `py -3 -m py_compile` + XML parse + `lint_i18n --strict` 0/0 + `check_manifest_bump` + `lint_error_log.ps1`.
3. Dal push + `wait_ci` yesili -> main merge+push -> staging otomatik `-u` -> MCP ile
   model/view teyidi (TR/EN sekme gorunumu kullaniciya kalir).
4. Staging import `--write` (AYRI onay) -> sayim + ornek lot caprazi (TEKRMD 152 MO).
5. Prod `-u` + prod import (AYRI onay). 15'e yazma YOK.
