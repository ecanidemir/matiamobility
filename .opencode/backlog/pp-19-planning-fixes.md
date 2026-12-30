---
id: pp-19-planning-fixes
title: Planlama duzeltme paketi (P1 6 madde)
kind: implementation
status: done
priority: 2
scope: matiamobility_planning (explode, tree, rfq, release, net costs)
---

## Objective
pp-15 P1 bulgularindan kod duzeltmeleri:
(1) subcontract satir subtotal almiyor -> 'buy'+'subcontract';
(2) varyant BOM cache sizintisi -> (tmpl,pid) anahtari;
(3) RFQ diger sirket gruplarini sessiz dusuruyor -> tum sirketler veya hata;
(4) coverage alinan mali cift sayiyor -> kalan miktar (floor 0);
(5) agac bayat snapshot -> en azindan tutarli taban (incelemede karar);
(6) draft_rfq_count yanlis sayiyor -> state=='draft'.

## Acceptance
- Her madde tetikte dogru davranir, normal akis etkilenmez.
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-19-planning-fixes (main@1fc7107'den).
- Delivery commit: 954a8ed (5 py + tr.po) + follow-up 8e485b5
  (reviewer simplification candidates: dead route guards + redundant BOM search; davranis yok).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari (tum commitlerde).
- Review: code-reviewer session ses_d8b2ce7c5ffe6GImWLsdhVzA2h completed, no blocking issues.
  Dogrulanan 6 madde + i18n; 2 sadelestirme onerisi aynen uygulandi (8e485b5).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` 1fc7107..8e485b5.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
