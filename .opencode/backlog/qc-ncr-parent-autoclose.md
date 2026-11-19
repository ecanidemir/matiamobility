---
issue: 16
id: qc-ncr-parent-autoclose
title: Son cocuk kapaninca ebeveyn otomatik kapansin (manuel kapatma yok)
kind: implementation
status: queued
---

## Objective
Kullanici karari (16.11.2026, "tavsiye edildigi gibi" + "manuel butonla kapanmaz"): split ebeveyn, tum cocuklar kapaninca OTOMATIK kapanir; manuel Kapat butonu split ebeveynde calismaz (cocuklara bagli).

## Tasarim (onayli)
- Tetik: cocuk `action_close` icinde (kendi kapanisi commitlenmeden ONCE mi SONRA mi — atomicity parent'ta kararlastirilir): tum kardesler closed + miktar mutabakati tutuyorsa ebeveyn `_close_split` ile OTOMATIK kapatilir.
- Manuel kilit: split ebeveynde `action_close` cagrisi UserError ile durur ("cocuklara bagli, otomatik kapanir" mesaji, EN+TR). Mutabakatsizlikta ebeveyn acik kalir + somut mesaj (kimin neyi duzeltmesi gerektigi).
- Mevcut `_close_split` + `_check_split_quantities` aynen (yeniden kullanilir).

## Accept
- Son cocuk kapaninca ebeveyn otomatik decided->closed gecer (mutabakatliysa); degilse acik + mesaj.
- Manuel Kapat split ebeveynde her zaman durur (mesajli).
- Kapilar: lint strict 0/0 + py + XML; rollback'li prova mumkunse (sequence yakmadan); review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: (merge 1.3.95 push'laninca acilacak — ncr.py close akisi; SERI ZORUNLU)
- base: (1.3.95 commit'i) -> hedef 1.3.96
- reviewer: (sonuc gelince)
