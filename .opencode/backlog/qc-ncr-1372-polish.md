---
issue: 7
id: qc-ncr-1372-polish
title: 1.3.72 review polish P1-P4 (takip)
kind: implementation
status: queued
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
