---
id: qc-deep-02-structure
title: QC yapi sadelestirme — ncr.py monoliti analizi + kucuk adimlar
kind: analysis
status: done
priority: 3
scope: models/ncr.py (~5640 satır), models/ncr_rework.py (~1707), wizards
---

## Execution
- worker: general, sessionID: ses_e031ec31effeQ4rSH9cj7gyUY4 (completed, pure analysis — no commit)
- branch: qc-deep-02-structure, worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\wt-qc-deep-02-structure (removed after verified removal — HEAD 712467e clean, report preserved below)
- base: 712467e (origin/main)
- reviewer: n/a (analysis report, no code)

## Evidence (worker report 2026-11-21)
- Küme haritası: C0 scaffold(38-784/2121-2247) → C1 display/UX(840-1703) → C2 create/copy(1766-2247) → C3 write+phase-lock HUB(2248-2966) → C4 state-gate(2967-3377) → C5 split(3378-3617) → C6 lifecycle(3618-4454) → C7 stok-icra leaf ~1100 satır(4455-5546) → C8 notify/mirror → C9 saf helper'lar. Yön tek-yönlü (C7 geri çağırmaz, write hariç).
- Mikro-adım: YOK (bilerek) — JS alias `isTextBlank→isBlank` reddedildi (Html-aware uzantı noktası korunmalı; Python `_is_empty_text` tag-strip yapar, JS yapmaz — `<p><br></p>` JS'i geçer server'ı geçemez; doğru yön D5: isTextBlank Html-aware olur).
- Draft'lar: D1 stok C7 → NcrStockMixin; D2 split C5; D3 sunum C1; D4 notify ayrı kalsın; D5 JS Html-aware; D6 `capa_rationale`/`bom_qty` uyuyan alanlar (şema kararı ister).
- Kapılar: py_compile 0, lint 0/0, bump temiz, XML 28/28, node --check OK; Odoo suite koşulmadı (canlı DB yasak — iddia edilmedi).
- Açık sorular orchestratore: D1 stok-mixin gelecek bilet mi; D5 gate-parity bug mı sayılsın; uyuyan alanlar kalsın mı.

## Objective
Monolitin parçalanma planını çıkar ve SADECE risksiz küçük adımları uygula. Büyük split'ler raporda draft kalır.

## Acceptance
- Analiz: ncr.py'nin sorumluluk kümeleri (state machine, phase lock, stock, decision/close, split, concession, notify, mirror) + satır aralıkları + bağımlılık yönü.
- Uygulanabilir küçük adımlar: saf-helper çıkarma, `_check_*` birleştirme, tekrarlanan domain/msgid sabitleri — her biri davranış-korumalı, testli.
- Büyük adımlar (model bölme, mixin çıkarma, wizard birleştirme) KODLANMAZ; `draft:` öneri olarak yazılır.
- YAGNI/KISS: yeni soyutlama katmanı YOK; mevcut Odoo deseni korunur.
- Kapılar: py_compile + XML + lint_i18n 0/0 + CI yeşili.

## Non-goals
- 500+ satırlık taşıma yok. API/alan adı değişikliği yok.

## Dependencies
- 00 ve 01 sonrası. 03 (correctness) ile koordineli: gate mantığı taşınmaz, sadece yeri netleşir.
