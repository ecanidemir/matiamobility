---
id: pp-20-product-decisions
title: Urun kararlari paketi (lot paylasimi, havuz, plan yasam, agac UI)
kind: implementation
status: done
priority: 2
scope: intercompany + qc + planning (karar gerektiren 4 madde)
---

## Objective
Denetimlerden kalan urun karari maddeleri kapatilir:
(1) D3-5 satici lotunun sessiz paylasimi -> chatter notu ile acik paylasim (davranis ayni);
(2) havuz stoku zincir-ayrimsiz sayim -> fail-open tasarim olarak KALIR (kod degisikligi yok, gerekce asagida);
(3) Q2-6 inaktif plan yasam dongusu -> inaktif = dondurulmus revizyon; icerik kilidi html'e genisletilir;
(4) P5 agac onbellek UI etiketi -> backend bayragi pp-19'da eklendi; frontend etiketi ayri is (bu bilette YOK).

## Acceptance
- (1) paylasimda alici irsaliyede tek chatter notu; tekrarlayan satirlar spam uretmez.
- (3) inaktif planda icerik yazimi bloklanir, active toggle serbest.
- `python -m py_compile` + `python scripts/lint_i18n.py --strict` temiz; bagimsiz review onaysiz entegrasyon yok.

## Execution
- Coordinator inline implementation.
- Branch: fix/pp-20-product-decisions (main@8e485b5'ten).
- Delivery commit: acf3c01 (4 dosya: 2 py + 2 tr.po).
  (1) paylasimda alici irsaliyede tek chatter notu; (3) inaktif revizyonda icerik kilidi.
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari.
- Review: code-reviewer session ses_d8b1a0cbcffexvKYVo7ZecLJKW completed, no blocking issues.
  Dogrulanan: owner paylasimdan once alinir; erken-donusler not uretmez (spam yok);
  guard approval-clear ile uyumlu; create yolu etkilenmez; i18n tamam.
  Not: sudo yuzunden not sistem-kullanicisindan gorunur — denetim notu olarak makul, birakildi.
  Disposition: bulgu yok, duzeltme aynen kabul.
- Integrated: 2026-12-14, kullanici onayi ("ok") ile `git push origin main` 8e485b5..acf3c01.
  Checks at SHA: modul diff bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
