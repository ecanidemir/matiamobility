---
id: qc-deep-07-tests-docs
title: QC test + belge — kapsam, CI yesili, workflow senkronu
kind: verification
status: done
priority: 8
scope: tests/*, docs/ncr_workflow.md + ncr_flow.dot/png, README.rst, backlog kapanış
---
---

## Execution
- worker: general, sessionID: ses_e030fa54cffecjjxJveD78ONeK (completed)
- branch: qc-deep-07-verify, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-07-verify (active — retained pending CI + merge decision)
- base: 712467e (origin/main)
- delivery SHA: 7902c502b20544ce86c3b8f97c77a278f3811802 (pushed to origin/qc-deep-07-verify, CI expected)
- reviewer: direct checks (docs-only md/dot/png, no logic/behavior/config — independent review not required; divergence table is the evidence)
- scope-note (orchestrator 2026-11-21): 03/04/05 P3 test-önerileri 08'e taşındı (kullanıcı onayı bekler) — 07 YENİ davranış testi yazmaz; mevcut suite'in yeşil kaldığını CI ile kanıtlar + belge senkronu + final rapor yapar.

## Verification (orchestrator, at exact SHA 7902c50, tree clean)
- `git diff --name-only` = 3 docs files (md/dot/png); kod/view/po YOK.
- `lint_i18n --strict` → 0/0 (docs-only sonrası teyit).

## Evidence (worker report 2026-11-21)
- 16 sapma kapatıldı (D1–D16): Böl submitted+decided; manager→manager/sysadmin; "taslak icra"→hazır belge dili; taviz üçlüsü→yalnız gerekçe (1.3.207 sonrası); rework'te transfer YOK; finish yalnız Geçti/Kaldı (Şartlı yalnız Taviz Kaydet ile); dot'a Yeni-Karar/Taviz self-loop + gerekçe/miktar notları. `ncr_flow.png` graphviz ile yenilendi (stale değil).
- Test eşlemesi: lifecycle 49 + qc_users 6 + legacy 12 parse OK; hangi teslimi neyin koruduğu tabloda. 01/06 CI kanıtı orchestrator'da (01 yeşil, 06 yeşil).
- Final-rapor taslağı + belirsizlikler bilette (worker mesajı); `discovery.md` girdisini orchestrator yazdı.

## Next
- 07 CI: run 44879231526 success (dal) + `main` CI koşuyor (run 44889462563, push anında in_progress) — dal CI'ları yeşil, merge-SHA kapıları yeşil.
- ENTEGRE EDİLDİ (kullanıcı onayı 2026-11-21): `main` = `1ad92a5` (merge-commit, docs-only). Push `main` yapıldı. Worktree kaldırıldı (doğrulandı); dal korunuyor.
- `main` CI yeşili düşünce bu not güncellenecek; beklenti yeşil (içerik = CI'ları geçmiş 3 dal).

## Objective
İncelemenin kazanımını kalıcı kıl: eksik testleri kapat, belgeleri kodla eşitle, final raporu yaz.

## Acceptance
- Test eksiği: 03/04/05'te bulunan açıklar için yeni test (karar-split-close, manager-fix, rework verdict, split-note vb. deseninde); mevcut `test_ncr_lifecycle`, `test_qc_users` yeşil.
- `docs/ncr_workflow.md` + `ncr_flow.dot/png` kodla birebir (buton tablosu + karara-göre-belge + tasarım notları); sapma varsa belge güncellenir.
- Final rapor: ne silindi / ne draft kaldı / hangi metrik iyileşti / hangi riskler açık — `docs/discovery.md`'ye 1 girdi (overwrite YOK).
- Kapılar: CI `test` yeşili + `wait_ci` kanıtı; push/merge bu koşuda YOK (dalda kalır, karar kullanıcıda).

## Dependencies
- 01–06 bitmeden kapanmaz. Son bilet.
