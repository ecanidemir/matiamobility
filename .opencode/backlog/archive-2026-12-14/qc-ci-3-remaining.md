---
id: qc-ci-3-remaining
title: CI kirmizi — kalan 3 QC hatasi (forged-link FAIL + 2 reporter ERROR)
kind: implementation
status: done
---

## Objective
Run 47317790851 (`f831a3a` üstünde): `test` job hâlâ kırmızı — 1 failure + 2 errors. Kırmızı main kuralı gereği fix-forward.

## Result (2026-12-04)
- Tur-4 (`a8985a0`, minimal üretim): submit-başı damga doğrulama döngüsü + `write()` dar bypass. Review approve.
- Entegre: `main f831a3a → a8985a0` fast-forward + push OK.
- KANIT — run 47350272205: status completed, conclusion SUCCESS; test/planning/lint-report hepsi success. Main YEŞİL. Bilet KAPANDI.

## Result (2026-12-04)
- Tur-4 (`a8985a0`, minimal üretim): submit-başı damga doğrulama döngüsü + `write()` dar bypass (`env.su` ilk + tam-eşitlik). Review approve (bypass güvenli; P1 polish — bypass'ı `True`'ya kilitleme — ertelendi, davranış değişikliği yok).
- Entegre: `main f831a3a → a8985a0` fast-forward + push OK (run 47350272205 başladı). CI kanıtı bekleniyor.
- KANIT — run 47350272205: status completed, conclusion SUCCESS; jobs test/planning/lint-report hepsi success (0 failures, 0 errors — job fail verirdi). Bilet KAPANDI.

## Scope (run 47317790851 kanıtlı)
1. `TestQcDeep09Harden.test_submit_cannot_skip_segregation_with_forged_link` FAIL (`test_ncr_lifecycle.py:3266`, `assertRaisesRegex(UserError, "automatically on submit")` tutmadı) — YENİ testimiz CI'da farklı davranıyor; ya mesaj farklı ya submit red vermiyor. Önce CI logundaki gerçek davranışı bul.
2-3. `TestNcrReporterPool.test_claimed_draft_rejects_strangers` + `test_plain_reassign_is_blocked_for_reporters` ERROR (`action_submit` satırları 124/136) — sudo düzeltmesine rağmen hâlâ error; GÜNCEL hata mesajını logdan al, kök nedeni bul (tahminle değil).

## Acceptance
- `test` job yeşil (0 failures, 0 errors) — run ID bilete işlenecek.
- Değişiklik minimal: test mi üretim mi, bulguya göre; üretimse bağımsız review ŞART (sudo/guard alanına dokunulursa).
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Push yok (review sonrası parent birleştirir).

## Execution
- Worker: general (ses_dbea649d5ffeW8xd0qCkOuruU7)
- Branch/worktree: TBD by worker (taban f831a3a, main kirli korunacak)
- Starting revision: f831a3a
