# RES Over-Supply Multi-Component (purchase 19.0.1.9.1)

## Istek (kullanici, onayli)
`WHTR/RES/26-00385` ornegi: `M3E2BN03 + M3E2LN06` ayni BOM'da, ikisi de `39->41` (+2) gonderilmis. v1 yalniz tek-bilesenli BOM ceviriyordu, 6 satir `no single-component...` blok yedi. Kural: dengeli fazlada cok-bilesenli de otomatik buyusun.

Onayli kararlar (question):
- Sadece dengeli fazla: tum bilesenler ayni mamul adedine yetecek kadar fazla gonderilmisse buyut (min degil, esit delta sarti). Dengesizse eski blok mesaji + yeni dengesiz-mesaj.
- Miktar: esit delta (orn. 520'de `847 +1 / 851 +2`, BOM `1x/2x` -> delta `1/1` -> `+1` mamul).
- Uygulama: plana basla, `matiamobility_purchase` mevcut modul yolu.

## Olcum (prod, salt-okunur, 2026-11-24)
- Picking `94 WHTR/RES/26-00385`, `PO/26-00154` (state purchase, company 1), MO'lar `2125/2126/2127` (origin `WHTR/IN/26-00209`).
- PO satirlari: `1585 [M2E2WN02] 39`, `1587 [M2E2WN03] 39`, `1589 [M2L1WN01] 27`.
- Fason BOM'lar: `518 (452): 451x1 + 495x1`, `519 (454): 453x1 + 495x1`, `520 (848): 847x1 + 851x2`. Hepsi `type=subcontract, active, company 1`.
- Fazlalar: `51206/51207 (2095): +2/+2 -> delta 2/2`, `51212/51213 (2096): +2/+2 -> delta 2/2`, `51218/51219 (2097): +1/+2, BOM 1x/2x -> delta 1/1`. Ucu de dengeli.

## Tasarim
- `_resolve_line`: `len==1` sarti kalkti, yerine `bilesen BOM satirlarinda mi` kontrolu. Tek-bilesenli davranis aynen (grup teki ayni yoldan gecer).
- `_collect_oversupply` iki asamali:
  1. Fazla hareketler icin aday `(line, bom, bline)` topla (precise -> tarama, cok-bilesenli dahil).
  2. `(order, po_line, production_group)` gruplarinda BOM kapsama kontrolu:
     - BOM'daki HER urun icin grupta fazla hareket sart, yoksa blok (eski `no matching...` mesaji).
     - Birim-disi grup -> allowance (mevcut tekil allowance korunur, buyume yok).
     - `conversion_block_reason` mamul bazinda aynen.
     - Delta: her bilesen `floor(extra / per_unit)`, esitlik sart (`min<1` -> sessiz gec, esitsiz -> yeni `unbalanced` blok).
     - Esit delta `>=1` ise gruptaki HER bilesen icin ayni `delta_finished` ile aday uret (wizard gorunumde 2 satir, buyume tek).
- `stock_picking.button_validate`: degisiklik yok (aday varsa wizard acar, blok varsa UserError).
- `ResOversupplyWizard.action_confirm`: ayni `po_line` ikinci kez yazilmaz (`grown` seti, ikinci satir ayni hedefi dogrular, cift `write`/`change.production.qty`/chatter yok). Diger guard'lar aynen.
- Mesajlar (EN + TR):
  - `no single-component...` -> `no matching subcontract BOM found; over-supply cannot be converted.` (TR guncellendi).
  - Yeni: `unbalanced over-supply for %s on %s; send all components proportionally.` (TR: `... tum bilesenleri oranli gonderin.`).

## Kapsam-disi
- Kismi/tamamsiz grupta kismi buyutme yok (blok).
- Allowance + multi karisimi: birim-disi grupta buyume yok.
- Rapor/view degisikligi yok (wizard listesi ayni kolonlar).

## Test
- Yeni `tests/test_res_oversupply_multi.py` (TransactionCase, rollback, is verisi yok):
  - `delta` esitlik helper'i: `+2/+2 -> 2`, `+1/+2 (1x/2x) -> 1`, `+2/+1 -> esitsiz blok`, `+2/+0 -> eksik blok`.
  - `action_confirm` dedup: ayni PO satirli 2 wizard satiri tek `write` yapar (mock/ tombala yok, saf hesap + set mantigi uzerinden).
- Mevcut test yok (purchase'ta tests/ yeni aciliyor).

## Kapilar
- `py_compile` + `lint_i18n --strict` 0 + `check_manifest_bump` temiz.
- Bump: `19.0.1.9.0 -> 19.0.1.9.1` (kod + i18n, staging otomatik `-u` tetiklesin).
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Sira
1. Kod + i18n + test + manifest.
2. `wait_ci` yesili -> `main` merge+push -> staging otomatik `-u` sonrasi `WHTR/RES/26-00385` benzeri dengeli RES'te wizard + onay + PO/MO buyume teyidi (TR/EN).
