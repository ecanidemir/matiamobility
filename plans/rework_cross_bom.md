# Rework cross-company BOM read (US job, TR-only BOM)

## Problem
US sirketteyken urunu yalniz TR BOM'lu NCR'da tamir karari verilince:
`Administrator (id=2) doesn't have read access: mrp.bom.line`.
Kok: `mrp_bom_line multi-company` GLOBAL rule
`[('company_id','in',company_ids+[False])]` (canli: ir.rule 104).
`resolve_job_bom` BOM'u sudo ile bulur ama devamindaki tum
`mrp.bom.line` okumalari user-env ile yapilir:
- `ncr.py::_prepare_rework_jobs` -> `consume_line.create(bom_line_id=TR)`
- `ncr_rework.py::create/write/_fill_from_bom_line/assert_job_bom_line`
  `browse()` + `bom_line.bom_id/product_id` user-read -> AccessError
- `bom_qty` related `bom_line_id.product_qty` user-read
- Form/liste `bom_line_id` + `bom_line_ids` M2M render user-read
  (column_invisible da fetch eder) -> karar gecse bile form acilista patlar
- Tuket sihirbazi `bom_line_id` dropdown `search_read` user ile bos/duser

## Karar
BOM yapi-metadata'dir (stock job sirketinden cikar, degismez).
Tum `mrp.bom(.line)` okumalari sudo; UI user-read gerektiren
cizgileri urun (company-rulesuz) uzerinden secer.

## Degisiklik
- `models/ncr_rework.py`
  - `bom_allowed_products`: `bom.bom_line_ids.sudo().product_id`
  - `assert_job_bom_line`: giren `bom_line` sudo'lanir, `bom_id` karsilastirmasi sudo
  - `_fill_from_bom_line`: `sudo().browse`, `exists()` + alanlar sudo
  - `create`/`write`/`_check_complete`: browse'lar sudo
  - `bom_qty`: related -> `compute=_compute_bom_qty`, `compute_sudo=True`
  - `_compute_rework_bom`: `bom_product_ids` + `bom_line_ids`'e `compute_sudo=True`
  - YENI `_bom_line_for_product(bom, product)`: sudo ile tek satir cozer
- `models/ncr.py::_prepare_rework_jobs`: satir olusturma sudo dogrulamali
  yoldan gecer (degisiklik cogu rework tarafinda; burada ek sudo browse yok,
  cunku `bom` zaten sudo; create sudo'lu metoda duser)
- `wizards/ncr_rework_consume_wizard.py`
  - `_compute_wizard_bom`: sudo atamali + `compute_sudo=True` iki M2M'e
  - Secim urun bazina iner: `product_id` secilir
    (`domain=[('id','in',bom_product_ids)]`), `bom_line_id` forma
    gostermeden sudo ile turetilir (mevcut `bom_line_id` alani korunur,
    view'da gizli tasinir; RPC geriye uyumlu)
  - `_onchange` + `action_confirm`: urunden sudo satir cozumu
- `views/ncr_rework_views.xml`: tuketim listesinde `bom_line_id`
  `column_invisible` -> kayit view'dan kaldirilir (modelde durur);
  `bom_line_ids` tasiyici formdan kaldirilir (`bom_product_ids` domain
  icin kalir, urunler rulesuz)
- `wizards/ncr_rework_consume_wizard_views.xml`: `bom_line_id` gorunur
  secimden kaldirilir, yerine `product_id` secici
  (`domain=[('id','in',bom_product_ids)]`); `bom_line_id` invisible
  tasiyici olarak kalir (suno ile dolar)
- `i18n/tr.po`: yeni/degisen help/label EN+TR
- `tests/test_ncr_lifecycle.py` + yeni `test_rework_cross_company_bom.py`:
  TR BOM'lu urunde US sirketli job'da karar + tuketim + form-read provasi
- Manifest `19.0.1.3.237 -> 19.0.1.3.240` (view/kod/registry)

## Ek (2026-11-24): bitirme hareketinde `reference` yoktu (staging crash)

- Ariza (kullanici, staging): tamir `Finish` -> `line._execute()` ->
  `move._action_done()` -> `stock_account` `_get_account_move_line_vals`:
  `TypeError: unsupported operand(s) for +: 'bool' and 'str'`
  (`self.reference + ' - ' + ...`, reference False).
- Kok: bagimsiz hareketlerde (picking/scrap/envanter yok) cekirdek
  `_compute_reference` yalniz bunlardan turetiyor; `origin` dikkate
  alinmiyor -> `reference=False`. Degerlemeli urunde hesap hareketi
  acilirken patliyor.
- Duzeltme (3 nokta, ayni dal): `_execute` (tuketim) +
  `_rotate_finished_lot` (lot donusu) + `_make_internal_move`
  (ayirma/geri-tasima) create-sonrasi `write` ile `"reference"`
  pinliyor (job/NCR adi). Create vals compute tarafindan ezildigi
  icin (test ile kanitli) write kullaniliyor; bagimliliklar
  degismediginden deger kalici.
- Test: `test_execute_pins_move_reference` (pozitif satir `_execute`
  -> `move.reference == job.name`).

## Kapsam disi
- BOM `company_id=False` paylasimlastirma yok (uretim muhasebesi etkilenir)
- Core `mrp_bom_line multi-company` kuralinda degisiklik yok
- Stok cikisi job sirketinden aynen (Stock/Spare scope)

## Kapilar
- `py_compile` + XML parse + `lint_i18n --strict` 0/0 + `check_manifest_bump`
- CI `qc-*` dalinda yesil; staging `-u` sonrasi US sirkette TR BOM'lu
  urunde karar + tuketim teyidi (TR/EN)
