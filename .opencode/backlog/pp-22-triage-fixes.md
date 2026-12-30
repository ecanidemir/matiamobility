---
id: pp-22-triage-fixes
title: Triyaj duzeltmeleri (scrap kaybi + tedarikci sirket kapsami)
kind: implementation
status: done
priority: 2
scope: matiamobility_purchase (deep_cost scrap, common supplierinfo + 4 cagri)
---

## Objective
pp-21 Faz A'da CONFIRMED olan 2 bulgu duzeltilir:
(a) scrap+MO yuruyusu B girisi isliyordu (envanter kaybi olmali, giris yok);
    A seviyede katmani dusurur, B seviyede atlar;
(b) find_supplierinfo sirket kapsamiyordu (kozmetik ama yanlis varsayilan fiyat);
    ayni sirket once, paylasilan sonra, diger sirketler en son.

## Acceptance
- Scrap'li MO tuketimi B/C girisi uretmez, katman dogru tukenir.
- Tedarikci fiyati ayni sirketten gelir (yoksa eski davranis).
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-22-triage-fixes (main@acf3c01'den).
- Delivery commit: 2ce8f35 (3 dosya) + follow-up f187358
  (reviewer onerisi: kalan 2 cagri da sirket-kapsamli; ayni desen).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari (tum commitlerde).
- Review: code-reviewer session ses_d8b0ebb5bffemBKOkzpyJYHY1A completed, no blocking issues.
  Dogrulanan: scrap key mevcut, yerlesim dogru, supply/COGS dokunulmadi,
  oncelik sirasi + eski davranis korunumu, 4 cagri dogru sirket.
  3 not: 2 cagri kapsama alindi (f187358); template-fallback sirket-kor + scrap+open/MO
  siralamasi aksiyon gerektirmez (kayitli, gozlem).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` acf3c01..f187358.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
