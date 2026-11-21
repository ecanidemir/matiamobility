---
id: qc-deep-03-correctness
title: QC dogruluk — state machine, faz kilitleri, stok kapilari
kind: analysis
status: done
priority: 4
scope: NCR lifecycle (submit/decide/split/close/re-decide/cancel), rework consume/finish, segregation
---

## Execution
- worker: general, sessionID: ses_e031bb595ffeQjMzQELtfZ6Qwf (completed, pure analysis — no commit)
- branch: qc-deep-03-correctness, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-03-correct (removed after verified removal — HEAD 712467e clean, report preserved below)
- base: 712467e (origin/main)
- reviewer: n/a (analysis report, no code)

## Evidence (worker report 2026-11-21)
- Geçiş×gate matrisi: draft→submitted (segregate+stamps+submit-gereklilikleri, raportör-kendi/manager) → submitted→decided (ncr_stock+decide-gereklilikleri+ready-belgeler, manager) → decided→closed (kurtarma-varsayoksa-dogrula, normalde YARATMAZ) → cancel (ayrılmışsa done-iade, ayrılmamışsa SIFIR hareket/anti-ghost) → re-decide (sadece rework, round-reset+belge-yeniden) → split-çocuklar (doğumda SIFIR hareket, bayrak parent'tan; kapanış `_check_close_split` tam-kapsama).
- Stok haritası: submit done-ayırma; karar confirmed-sıfır-miktar transfer (rezerve eder, validate etmez) + fis-iadede done NCR→origin; kapanış doğrulama-only (kurtarma ready-yaratır, aynı txn'de doğrulamaz); iptal done-geri; tamir done-tüketim+lot-rotasyon. Kapanış ASLA stok oynatmaz — doğrulandı.
- Forged-ctx: 8 muafiyetin TAMAMI write-içi re-check'li → güvenli. 2 P3 not: `ncr_part` soy-bağı (draft fazla-miktar submit'e kadar durabilir) + `ncr_finish` ayna actor-check yok (teknisyen-dışı raportör geçerli içerikle erken hüküm yazabilir; stok etkisi yok).
- D5 JS/Python parity: KANITLI fark (`<p><br></p>` JS'i geçer, server reddeder) — yön fail-open-to-server (server otoriter, bypass yok, UX-only) → P3 UX-parity önerisi.
- P1/P2 boşluk YOK. Cross-company picking notu ihmal edilebilir (manager+exact-match).
- Check: py_compile 0, lint 0/0 (salt-okunur); Odoo suite koşulmadı (iddia edilmedi, mevcut 49 test referans gösterildi).
- Orchestrator kararı: 3 P3 tek `qc-deep-08-followups` biletinde toplandı (aşağı); cross-company notu bırakıldı; D5 analiz olarak kapandı, fix 08'e yazıldı.

## Objective
Karar/kapanış/stok zincirinin doğruluğunu kanıtla: yanlış geçiş, kilit delme, hayalet stok, faz dışı yazım kalmasın.

## Acceptance
- `_TRANSITIONS` + `_check_state_requirements` + `_check_phase_lock` + `_check_close_*` tam matris olarak bilette tablo halinde.
- Stok haritası doğrulanır: submit-segregate, karar transferleri (miktarsız+lotsuz açılış), kapanış kurtarma, iptal geri-taşıma, tamir tüketim/lot-rotasyonu — her biri için "ne yaratır / ne doğrulamaz" cümlesi.
- RPC-bypass denemeleri (yetkisiz state/alan yazımı) testle kapalı olduğu gösterilir veya eksik test açığı yazılır.
- Davranış değişikliği YOK; bulunan açıklar yeni bilet önerisi olur, bu bilette kodlanmaz (analiz bileti).

## Dependencies
- 00 sonrası. 04 (security) ile aynı guard'ları okur, çakışırsa 03 önce.
