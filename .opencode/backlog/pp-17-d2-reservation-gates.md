---
id: pp-17-d2-reservation-gates
title: D2 uretim kapilari — rezervasyon-bilincli stok kontrolu
kind: implementation
status: done
priority: 1
scope: matiamobility_manufacturing (produce_wizard 4 kapi + serial autofill + byproduct picked; stock_move consume gate)
---

## Objective
pp-11 D2 bulgulari (pp-16 BLOCKS ile dogrulandi): uretim kapilari `quantity`
bakip `reserved_quantity` gormuyor; ayni lotu ayirtmis baska MO varken sihirbaz
gecer. `quantity - reserved + own share` desenine gecilir (dosyadaki dogru
ornekler: `_available_lot_quantities`, `_compute_components_availability`).

## Acceptance
- Repro senaryosu bloklanir: baska MO'ya ayirtilmis lot, ikinci MO'da yetersiz
  bakiye verirse kapilar gecerli hatayi verir.
- Kendi rezervasyonu olan MO bloklanmaz (own share katilir).
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-17-d2-reservation-gates (main@d974db3'ten).
- Delivery commit: 04c5007 (2 dosya).
  (1) _check_availability free+own; (2)(3) lot kapilari lot-free+own, untracked dustu;
  (4) serial ayni; (5) consume gate free+own; (6) autofill UoM; (7) byproduct picked reset.
  Helper `lot` filtresi opsiyonel (eski cagricilar ayni).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari.
- Review: code-reviewer session ses_d8b440c4fffe4TTyZaSYR65qdi completed, no blocking issues.
  Dogrulanan: (1) urun kapi birim yonu + tuple guvenli; (2) lot kapilari lot-free+own,
  untracked dususu `_check_availability` + `lot_missing` ile kapaniyor;
  (3) serial ayni desen; (4) consume gate tek sorgu, msgid ayni;
  (5) helper default geriye uyumlu, 6 cagri yeri tekil, baska cagrici yok;
  (6) autofill iki taraf urun-UoM; (7) else-False yalniz sifirda ateslenir.
  Gozlem (aksiyon yok): ayni lotun iki satiri havuzu bagimsiz kontrol eder,
  toplami confirm yakalar.
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` 27456ec..04c5007.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
