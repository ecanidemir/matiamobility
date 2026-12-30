---
issue: 16
id: qc-ncr-parent-autoclose
title: Son cocuk kapaninca ebeveyn otomatik kapansin (manuel kapatma yok)
kind: implementation
status: done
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
- worker: SUBAGENT ARIZASI (tool_choice) -> PARENT-DIRECT implementasyon (2026-12-11, orchestrator)
- branch: qc-ncr-parent-autoclose, worktree: C:\work\20-projects\odoo\wt-qc-parent-autoclose (base d14ece1 = origin/main, parent kurdu)
- commit: ef3fdaf (+183/-1) -> review BLOKLAYICI (1 coverage gap: mismatch dali testsiz + 1 simplification: write'taki olu flag)
- duzeltme: mismatch testi eklendi (mock._check_close_split raise) + olu flag kaldirildi + yorumlar duzeltildi; amend -> 7139c42 (+209/-1, manifest 252); kapilar: py 0, lint 0/0, bump OK
- reviewer follow-up: code-reviewer, sessionID ses_d9a891df8ffePPujBt4k2ubB2D — MERGEABLE (mock kapsami guvenli, olu flag temizligi tutarli)
- branch CI: run 48801018016 success @ 7139c42; entegrasyon: FF merge -> main push -> main CI run 48801807485 success @ 7139c42
- DONE (2026-12-11): review x2 + test x4 + branch CI + main CI hepsi yesil; issue #16 kapatildi.
- worktree: released (git-deregistered + dizin kaldirildi, dogrulandi).
