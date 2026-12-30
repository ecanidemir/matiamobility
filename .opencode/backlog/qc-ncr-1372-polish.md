---
issue: 7
id: qc-ncr-1372-polish
title: 1.3.72 review polish P1-P4 (takip)
kind: implementation
status: done
---

## Objective
1.3.72 review (ses_e206142cbffejTlGCUpO7bSXNE) BLOKLAYICI bulmadi; 4 POLISH takip isi birakti. Hepsi davranis-degisikligi gerektirmez, ayri kucuk commit(ler) olur.

## Accept
- P1: migration inactive kapsami — `post-migrate.py:64-65` `active_test` varsayilani inactive (205 arsiv) disi birakir ama docstring "227 kayit" diyor. Ya `.with_context(active_test=False)` ekle ya da docstring'i "yalniz aktif" diye duzelt. (Staging `-u` migration'i bir kez kosturur; karar `-u` ONCESI verilmeli, yoksa 1.3.73 takip migration gerekir.)
- P2: JS/server parity — JS'e `&nbsp;` karsiligi veya "post-migration plain varsayimi" yorumu.
- P3: `isBlank` vs `isTextBlank` olu ikiz — tek helper'a indir veya yorumla belgele.
- P4: ic liste `string="Batches"` (`ncr_views.xml:111`, tr.po "Partiler") vs separator/rapor "Affected Products" tutarsizligi — liste string'ini de cevir veya "satir = batch" ayrimi yorumla belgele.
- Kapilar: lint strict 0/0 + py + XML + node.

## Execution
- next: staging 1.3.72 `-u` sonrasi (migration kostu, donus yok) P1'in anlami kalmazsa sadece docstring duzeltmesi; aktif-kayitlarda ham `<p>` kaldiysa 1.3.73 takip migration.
- GUNCELLEME (2026-12-11, orchestrator): staging 1.3.250'de (migration coktan kostu) -> P1 = SADECE docstring duzeltmesi; P2 = parity yorumu (kodda &nbsp; iki tarafta da var); P3/P4 arastirmali mini-is.
- worker: general, sessionID ses_d9a946b16ffeUckqs9eoNx1PuI ("general - qc-ncr-1372-polish #7"), 2026-12-11 — tool_choice hatasiyla dustu
- PARENT-DIRECT (2026-12-11, orchestrator): 3 dosya, +13/-0 yorum-only (P1 docstring active-only notu; P2/P3 helper parity/kullanim yorumlari — birlestirme REDDEDILDI: tag-icerikli girdide davranis degisir; P4 "Batches" KORUNDU cunku tr.po msgid x_batch_count ile paylasiliyor — rename msgid bolerdi, ayrim yorumla belgelendi)
- commit: d14ece1 (SKIP_MANIFEST_BUMP=1, gerekce: yorum-only, schema YOK)
- kapilar: py 0, node --check 0, XML OK, lint_i18n --strict 0/0
- reviewer: code-reviewer, sessionID ses_d9a92e3f1ffejsU0tAbBehweeZ — MERGEABLE, bloklayici YOK
- branch CI: run 48798856043 success @ d14ece1; entegrasyon: FF merge -> main push -> main CI run 48799489627 success @ d14ece1
- DONE (2026-12-11): issue #7 kapatildi.
- worktree: git-deregistered; DIZIN KALINTISI retained: `worktree remove` Permission denied (onceki wt-qc-gate-execdoc ile ayni kilit deseni) — force YOK; sonraki turda retry. Kanit korunuyor (branch + d14ece1 ticket'ta).
