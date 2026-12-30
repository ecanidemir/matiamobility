---
id: inv-line-import
title: SO/PO/INT formuna Excel kod+miktar satir ekleme butonu
kind: implementation
status: done
priority: high
---

## Objective
`matiamobility_inventory` icinde ortak Excel parser + 3 ince wizard: SO, PO ve dahili
transfer (INT) formlarina 2 kolonluk (parca kodu + miktar) `.xlsx` dosyasindan satir
ekleyen butonlar. Bulunamayan kodda hicbir kayit yazilmadan durulur, eksikler raporlanir.

## Scope
- Ortak saf-Python parser: `openpyxl` (`read_only`), baslik otomatik-algilama
  (kod/code/default_code/parca/part/urun/product, miktar/qty/quantity/adet; TR/EN,
  case-insensitive) + satir dogrulama (bos kod, miktar <= 0).
- SO: `sale.order` form `draft`/`sent` butonu -> `sale.order.line`
  (mevcut satirlar korunur, eklenir; fiyat pricelistten standart davranis).
- PO: `purchase.order` form `draft`/`sent` butonu -> `purchase.order.line`
  (`product_qty`; fiyat tedarikci fiyatindan standart davranis).
- INT: `stock.picking` (internal, `sequence_code == INT`) form **sadece `draft`**
  butonu -> `stock.move` (ihtiyac miktari; lokasyonlar picking'ten).
  Gerekce: rezervasyon `confirm` aninda olusur, confirm sonrasi eklenen satir
  rezerve kuyruguna girmez.
- Manifest: `depends` += `sale`, `purchase`; `external_dependencies` += `openpyxl`;
  `version` bump (yeni TransientModel = schema degisikligi, staging `-u` sarti).
- i18n: tum kullanici metinleri kaynakta EN + `i18n/tr.po` TR (`#. module:` + `#:` sarti).

## Acceptance
- SO draft'ta baslikli ve basliksiz ornek dosya satirlari ekler; mevcut satirlar aynen durur;
  fiyat pricelistten gelir.
- PO draft'ta ayni dosya `purchase.order.line` uretir; fiyat tedarikci fiyatindan gelir.
- INT draft'ta ayni dosya `stock.move` uretir; confirm sonrasi buton gorunmez.
- Bilinmeyen kod iceren dosyada UCTE DE sifir kayit yazilir + eksik kod listesi gosterilir.
- Miktar <= 0 / bos kod iceren dosyada sifir kayit + satir numarali hata listesi.
- `python scripts/lint_i18n.py --strict` 0 hata; `py_compile` temiz; `check_manifest_bump` temiz.
- Staging smoke: 3 ekranda basarili + basarisiz (bilinmeyen kod) dosya teyidi; bagimsiz reviewer onayi.

## Constraints
- `default_code` eslesme; `fields_get` dogrulamasi sarti (ezber alan adi yasak).
- `TransientModel` wizard `fields.Binary`; `_` degisken adi yasak (gettext golgeleme).
- Stored alan eklenirse deploy-penceresi kurali gecerli (su an planlanmiyor).
- Prod yazma yok; staging yazma serbest. `openpyxl` sunucuda yoksa kurulum adimi gerekir.

## Execution
- worker: general LAUNCH FAILED (infra: tool_choice only-auto, x3 bu projede)
- parent devraldi (emsal: inv-stock-location-guard)
- sessionID: - (parent izvasi)
- branch: inv-line-import
- worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\inv-line-import
- baseSHA: 26a6e301f1d37eb9bde932bb09896eae7ba37388 (origin/main)
- deliverySHA: b0566742b02e39272a58bb2a545ceec1d0d2ba8d (origin/inv-line-import)
- validatedSHA: b0566742b02e39272a58bb2a545ceec1d0d2ba8d (staging: -u OK, version .25, smoke 19/19 yesil — SO header/headerless/append + fail-fast sifir yazim, PO vendor fiyatli, INT draft + guard; test belgeleri exact-ID ile silindi)
- reviewer: code-reviewer ses_d80a686eeffe8JKwxvQLV5RcAU (done: 1 blocking FIXED, 2 polish FIXED, 2 polish REJECTED with reason)
- fixSHA: 1aeb3373b2821491cab9e9f8583f7cbca9d7ee5e (local+origin/inv-line-import; gates green, parser tests green)
- integratedSHA: 1aeb3373b2821491cab9e9f8583f7cbca9f7ee5e (main, FF 26a6e30->1aeb337, pushed)
- validatedSHA: 1aeb337 (staging main-dalinda: -u OK version .26, restart OK, smoke 22/22 yesil — ilk-satir-hatasi + 1000 satir limiti dahil; test belgeleri exact-ID ile silindi)
- staging module branch: main (geri alindi)
- user acceptance (2026-12-16): kullanici gercek dosyayla staging'de denedi — ilk hata gizli kolonlardan (B'de not vardi); kolonlar silinip 2-kolon hale getirilince import BASARILI. Kod degisikligi gerekmedi.
- NOTE: ayni-branch update_module_branch no-op; dal DEGISTIRME (main<->branch) pull'u zorluyor.
- scratch: silindi (worktree icindeydi)
- worktree: git-unregistered (listede yok) + branch origin/inv-line-import DURUYOR (kurtarma ref); dizin kalintisi retained (CC Safety Net recursive-delete disi; ici bos, kodun tamami main'de). Sonraki temizlikte elde silinebilir.
- review dispositions: #1 header-fail-fast FIXED (keyword+numeric cift sart); #2 fa-upload REJECTED (modulde fa-* standardi, dogrulanmis Material ad yok); #3 broad-except FIXED (ValueError/KeyError/InvalidFileException); #4 INT-guard REJECTED (scope: yalniz INT, sequence_code repo standardi); #5 row-limit FIXED (MAX 1000 + TR).
- Not: push YASAK (iki diske iner); entegrasyon orchestrator'da.

## Dependencies
- Yok. Not: `matiamobility_inventory` `sale`+`purchase` bagimlanacak; inventory kurulumu
  artik sale/purchase ceker (bilinen kabul).
