---
id: pp-12-p1-sec-acct
title: P1 paket 1 — guvenlik + muhasebe duzeltmeleri
kind: implementation
status: done
priority: 1
scope: matiamobility_inventory (stock_quant guard) + matiamobility_purchase (pp-04 R3 8'li)
---

## Objective
pp-09/pp-11 P1 listesinden once guvenlik + muhasebe etkililer:
(a) D1-1: `action_cleanup_empty_lines` grup kontrolu (security);
(b) R3-1: fiyat karsilastirma para-birimi precision (3 site);
(c) R3-7: iade bacagi `abs()`;
(d) R3-4: dovizli PO satir-bazli kur tarihi;
(e) R3-3: PO-write LC-raise'den once;
(f) R3-5: bos picking ile LC olusmaz;
(g) R3-6: orphan taramasi cross-PO sizintisi;
(h) R3-8: alinmamis satirlar mesajda listelenir.

## Acceptance
- Her madde icin tetik senaryosu kapanir, normal akis etkilenmez (fail-closed yon korunur).
- `python -m py_compile` + `python scripts/lint_i18n.py` temiz; bagimsiz review onaysiz entegrasyon yok.
- Sema/manifest degisikligi yok.

## Execution
- Coordinator inline implementation (subagent infra `tool_choice` hatasi; pp-07/08/10'da kanitli).
- Branch: fix/pp-12-p1-sec-acct (main@3979258'dan).
- Delivery commit: 5d5e174 (4 dosya: 2 py + 2 tr.po) + follow-up 50ed7b2
  (helper `new_price` passthrough) + f84c3a0 (bayat 2 yorum tazelemesi, davranis yok).
- Checks: `py_compile` OK, `lint_i18n --strict` 0 hata/0 uyari (tum commitlerde).
- Review: code-reviewer session ses_d8b753ee5ffeuZUrT2IFJa8rX5 — blocking KAPANDI
  (karar-tarihi == yazma-tarihi; pp-05 yolu degismedi; olu kod yok). Kalan: polish yok.
- Integrated: 2026-12-14, kullanici onayi ("push et") ile `git push origin main` 3979258..f84c3a0.
  Checks at SHA: `git diff HEAD --` (moduller) bos, `py_compile` OK, `lint_i18n --strict` 0 hata.
  Saf kod + tr.po degisikligi (manifest bump yok); prod'da modul upgrade gerekmez.
- ctx_reduce notu: bu asamada toplu isaretleme yapilmadi (buyuk aralik kurali); eski cikti isaretleri sonraki adimda kucuk gruplarla.
