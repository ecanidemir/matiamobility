---
id: ic-fixes
title: Intercompany fixes from review (MUST-1 + MUST-2)
kind: implementation
status: done
---

## Objective
Reviewer bulgularını uygulamak (staging-only, TDD). Kapsam NET (reviewer 2026-11-14): MUST-1 dış-savepoint all-or-nothing düzeltmesi + MUST-2 sudo'lu-location desudo. NOTE-1 wizard ACL reçeteli doğrulama (fix yönü karar ister, bu bilette sadece doğrulama).

## Acceptance
- MUST-1: errors varken en az 1 satır senkronlandıysa raise YOK (başarılar korunur + aktivite), raise yalnız hiçbir satır yazılamadığında
- MUST-2: _get_location_final dönüşü desudo (browse ile)
- i18n çift-dil kapısı: python scripts/lint_i18n.py --strict 0 hata
- Bağımsız review sonrası entegrasyon (bu oturumda prod Upgrade yok)

## Scope
- matiamobility_intercompany only. İade otomasyonu yok. OCA koduna dokunulmaz.
- İzole branch/worktree, tek writer.

## Execution
- worker: general (fixes)
- sessionID: ses_e25eb53effferG4zJoiuyhSZbX (general - ic must1 must2 fixes, DONE 2026-11-14)
- depends: ic-verify-staging (DONE 17/17), ic-code-review (DONE)
- base SHA: 09e06a0, branch fix/ic-must1-must2, test SHA 66e39f5 (yerel commit, push YOK)
- Review (fresh session ses_e25e7bfc7ffe0cr4IuXt1GbAvw, DONE 2026-11-14): MERGEABLE. 2a/2b/2c + log + lint yeterli. Staging kapısı: push → Update now + -u + NOTE-1 koşumu; prod'a staging yeşili olmadan taşınmaz.
- Entegrasyon DONE (2026-11-14): main 09e06a0→66e39f5 FF merge + push (rebase yok, checkler sonuç SHA'da temiz). DB'ye dokunulmadı.
- Staging kapısı DONE (2026-11-14, verify): -u temiz (exit 0, ERROR/Traceback 0), MUST-1 canlı PASS (39 korunur + 1 aktivite), MUST-2 canlı PASS (su False), NOTE-1 PASS (crash yok, düzeltme gerekmedi), S1/S8/W1 spot PASS. LEAK 0, prod'a dokunulmadı.
- next: prod Upgrade (AYRI ONAYLI — ic-prod-upgrade)
