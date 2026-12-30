---
id: pp-14-p1-intercompany
title: P1 paket 3 — sirketler-arasi + baz duzeltmeleri (D3)
kind: implementation
status: done
priority: 1
scope: matiamobility_intercompany + matiamobility_base (res_currency)
---

## Objective
pp-11 D3 bulgularindan kod duzeltmeleri (urun karari gereken #5 haric):
1. lot-identity karsilastirmasi (dest lot / name+product ile karsilastir);
2. held satirda tum vals price-sync-skip ile yazilir;
3. cross-company sale-line okumalari sudo ile;
4. backfill `errors` sayaci (transport/parse vs 404 ayirimi);
6. urun degisiminde UoM tasinir;
7. lokasyon bossa super()'e dus;
8. backfill kur aramasi gun-dongusu disina;
9. olu `_` importlar + TR log metinleri (EN);
10. backfill rate islemleri sudo ile.
#5 (satici lotunun sessiz paylasimi) URUN KARARI bekliyor — bu bilette YOK.

## Acceptance
- Her madde tetikte dogru davranir, normal akis etkilenmez.
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-14-p1-intercompany (main@d974db3'ten).
- Delivery commit: 894797b (5 dosya) + follow-up 27456ec (log polish, davranis yok).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari (tum commitlerde).
- Review: code-reviewer session ses_d8b550c1effeHXDLV9AHrsBnOi — blocking YOK.
  Dogrulanan: tek cagrici + guard semantigi, write-split (cift-yazim yok), sudo
  sadece-okuma, tuple unpack tum cagricilarda, UoM/lokasyon/import/i18n temiz.
  2 polish oneriden biri alindi (bos-link logu), digeri (redundant sudo) bilerek
  birakildi (denetim netligi).
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` d974db3..27456ec.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
- Not: staging repro (D2 uretim kapilari) pp-15'e kaldi.
