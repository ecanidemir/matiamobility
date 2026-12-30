---
id: qc-ci-12-errors
title: CI test job 12 QC hatasi (fixture borcu)
kind: implementation
status: done
---

## Objective
`odoo19-tests/test` job'ı main'de kırmızı: `matiamobility_qc` 0 failures, 12 errors / 143 test. Hepsi fixture/ortam kaynaklı, üretim davranışı değişmeyecek.

## Result (2026-12-04)
- Tur-1 (`13ce621`, test-only): 12 → 4. Tur-2 (`7185bcc`, test-only): 4 → 2 + escalasyon. Tur-3/4: üretim açığı (yabancı-submit claim) + submit-başı doğrulama + dar bypass.
- KANIT — run 47350272205: status completed, conclusion SUCCESS; test/planning/lint-report hepsi success. Main YEŞİL. Bilet KAPANDI.
- Kalıcı kural işlendi: push ile AYNI turda `wait_ci` koşmadan kapanış yazmak YASAK (learnings).

## Result (2026-12-04)
- Tur-1 (`13ce621`, test-only): 12 → 4.
- Tur-2 (`7185bcc`, test-only): quarantine unlink, rework top-up, inventory move-name → 4 → 2 + escalasyon.
- Tur-3 (`f831a3a`, minimal üretim): `_segregate_stock` sistem damgaları sudo + `_check_segregate_link` doğrulaması + forged-link testi. Review approve (yetki-escalation yok). Kapılar temiz (lint 0/0, bump OK — orkestratör koştu).
- Entegre: `main 13ce621 → f831a3a` fast-forward + push OK. CI kanıtı bekleniyor (run başladı mı kontrol edilecek).

## Scope (12 error, 3 grup — run 47308604046 kanıtlı)
1. `test_ncr_quarantine_submit` 2 error: karantina stoğu yok ("Only 0 available for Quarantine Part in WH/Stock").
2. `test_ncr_reporter_pool` 3 error: test kullanıcısında stok yetkisi yok (`stock.move` AccessError → "Inventory access is required...").
3. `test_ncr_rework_lot_close` 7 error: CI deposunda iç operasyon tipi yok ("No internal operation type in warehouse My Company").

## Acceptance
- 12 error'ın tamamı yeşile dönüyor, yeni failure çıkmıyor.
- SADECE test/fixture değişikliği (üretim kodu değişikliği YOK — davranış değişikliği yok).
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (bump gerekmez — test-only).
- Kanıt: GitHub CI `test` job'ı yeşil (kredi sorunu çözüldü, CI koşuyor). Stok hareketi test-amaçlı (CI DB'si), 15'e yazma yok, prod'a dokunulmadı. Push yok.

## Execution
- Worker: general (ses_dbf8a6322ffeS4GwoNDz3lhFBp)
- Branch/worktree: fix/qc-ci-12-errors @ C:/work/20-projects/odoo/wt-qc-ci-12-errors (tur-2: 7185bcc, test-only)
- Starting revision: 3bd998d
- Escalasyon (2026-12-04, tur-2): reporter_pool 2 testin 2. yarıları test-only ile kapatılamaz — yabancının submit-claim'i üretimde hiçbir kurulumla çalışmıyor (`_segregate_stock` iç yazımı `target=None` ile guard'a takılıyor). ORKESTRATÖR KARARI: minimal üretim düzeltmesi onaylandı — `_segregate_stock` içindeki SİSTEM yazımı (`segregated=True` + damga) sudo ile yazılacak (`_record_decision_history` emsali); kullanıcı-girdi guard'ları aynen; `_check_segregate_link` doğrulaması atlanmayacak. Test zayıflatma YASAK aynen.
