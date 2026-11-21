---
id: qc-deep-10-closeverdict
title: QC close-gate is-verdict mutabakati + N2/N3/N4 kalintilari
kind: implementation
status: done
priority: 11
scope: matiamobility_qc (ncr.py close gate + mirror fallback, ncr_line.py closing-docs, ncr_stock.py memo, docstring'ler)
---

## Execution
- worker: general, sessionID: ses_dffdd0e9dffexGXtmlRsH50ZIw (completed)
- delivery SHA: fd315af2866e666527932322e5490797c50205ad (pushed to origin/qc-deep-10-closeverdict, CI expected via qc-* trigger)
- reviewer: code-reviewer, sessionID: ses_dffd75fc4ffea1e13iJi1Q5kI5 (tur-5 completed: 1 BLOCKING round-trip test eksik + 2 cila → helper-extract KABUL, lot-tightening REDDEDİLDİ/deferred staging-kanıtı-ister)
- CI: 7fad9f9 run'ı FAILURE (test-yolu) → kapatıldı; 1a5ac16 run'ı SUCCESS.
- Reviewer tur-6: "no blocking findings — accepted" (round-trip all-rounds regresyonunu yakalar; helper eşdeğer; polish #2 dokunulmamış).
- Reviewer tur-7: "no blocking findings — accepted" (gerçek finish-wizard aynası, bulgu varlığı asserted, tautoloji yok).
- CI: run 44957277188 FAILURE → açık-iş fixture'ı iade-transfer dalına takıldı; düzeltme `272ecbe` (stock-free fixture).
- Reviewer tur-8: "no blocking findings — accepted" (gate sırası doğrulandı: tracked-rework'ta open-jobs ulaşılamaz; stock-free fixture üretim `action_close` ile aynı yolu izler).
- Dış model teyidi (gate sırası): rescue no-op rework'te → `_check_close_execution` (no-transfer) → write gate; stock-free execution bloğunu atlar. Not: open-jobs testi ikincil dalı iğneler (verdict elle doldurulur); asıl koruma mirror verdict aggregation + N1 close-gate invariant.
- CI: run 44958017778 SUCCESS 3m20s (SHA 272ecbe) — YEŞİL.
- MERGE (kullanıcı onayı 2026-11-22 "ok"): fast-forward push `1a5ac16..272ecbe` → `origin/main` = `272ecbec1bbd257f57e01b97223388556856a5dc`. Taban hareket etmemişti, senkron gerekmedi, force yok.
- Main CI: run 44963279712 SUCCESS 3m6s (main = 272ecbe) — YEŞİL.
- Workspace: worker + reviewer oturumları main checkout'a taşındı (session_move OK); worktree içeriği boşaltıldı, kayıt silindi; boş dizin Windows handle'ı yüzünden kilitli (kayıp yok, dal + tüm commit'ler `origin/main`de) — retained-empty, sonraki oturumda tekrar silinecek. 01-09 artık boş/kayıtsız dizinler temizlendi. `origin/qc-deep-10-closeverdict` kanıt olarak korunuyor.
- Orchestrator kararı (worker sorusu): current-round kapsamı BİLİNÇLİ — round-2 pass round-1 fail sonrası kapanmalı (ayna zaten current-round gösterir; redecide resetler). Any-round-ever kalıcı bloklardı.
- Kaynak: dış denetim tur-2 (verify N1–N4). Kullanıcı onayı 2026-11-22: 4 bulgu tek bilet.

## Items (hepsi testli)
- N1 (Orta): close gate invariant — HERHANGİ done tur işi fail ise pass/conditional kapanamaz (write-fallback + round-exemption yollarını tek noktada kapatır). Test: failed-done iş + forged pass mirror → Close blok; honest pass → kapanır.
- N2 (Düşük): round muafiyeti yalnız tam reset şekli + `round==current+1` (guard muafiyetin içine taşınır, anahtar-dalına değil). Test: anahtarsız partial verdict write → UserError.
- N3 (Düşük): lot'suz batch'te de lineage şartı (`origin_returned_move_id == segregate_move` veya origin==NCR adı); scrap'a sahiplik bağı; docstring kodla eşitlenir. Test: lot'suz yabancı move/scrap → UserError; gerçek re-stamp temiz.
- N4 (Düşük): "Draft execution docs" docstring → confirmed dili; exists() cache-key sonrasına.

## Test gaps (dış tur listesinden, bu bilette kapanır)
- Write-fallback açık-iş / iş-dışı-operatör / failed-iş-üstü-forged-pass senaryoları.
- Anahtarsız partial round write.
- Lot'suz batch + lot'suz yabancı belge.
- Soy-toplamı kenarları (lot'suz check, UoM uyuşmazlığı — ucuz olanlar).

## Acceptance
- Her madde + testi; `py_compile` + `lint_i18n --strict` 0/0 + bump (models/ değişir) + XML + node --check + legacy 12/12; TransactionCase runner yoksa skip (iddia yok); CI yeşili; review bloklayıcısız.
- No-go: JS değişikliği yok; manifest sırası korunur; prod/staging teması yok (staging teyidi merge sonrası kullanıcıda).

## Dependencies
- 00–09 kapalı (base 1a5ac16).
