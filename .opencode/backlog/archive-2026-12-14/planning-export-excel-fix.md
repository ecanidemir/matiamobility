---
id: planning-export-excel-fix
title: Planning export excel button fix
kind: implementation
status: done
---

## Objective
Planning modülündeki Export Excel butonu çalışmıyor; alt ajan ile kontrol ettirip düzelttir.

## Acceptance
- Capacity ekranındaki Export Excel butonu tıklanınca Excel/CSV indiriyor (xlsxwriter varsa xlsx, yoksa CSV fallback).
- Plan/Cost birleşik export (`/matiamobility_planning/export_xlsx`) modları (capacity_only, cost_only, cost_slots dahil) 400 vermeden çalışıyor.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, yeni/güncellenen testler yeşil.
- Stok hareketi yok, prod'a dokunulmadı.

## Execution
- Worker: general
- Session: ses_dc03c8012ffe4EWffaR0kt4Jjr (general - planning-export-excel-fix, completed)
- Branch/worktree: fix/planning-export-excel @ C:/work/20-projects/odoo/wt-planning-export-fix
- Starting revision: 6184418 (main)
- Delivery SHA: 2be70bb (`fix(planning): post raw capacity payload to dedicated export route`, 1 file 1 line `capacity.js:821`)
- Reviewer session: ses_dc03a1904ffeRTEP12VxTBy15d (reviewer - planning-export-excel-fix, completed)
- Review: no blocking issues; optional explicit-route polish deferred (minimal diff korundu, davranış aynı)
- Checks @2be70bb (clean WT): node --check OK, py_compile OK, lint_i18n --strict 0/0, check_manifest_bump temiz (saf-JS, bump yok)
- Integrated: 2026-12-04, main 6184418 -> 2be70bb fast-forward + `git push origin main` OK
- Workspace: RETAINED — `git worktree remove` Permission denied; dal `fix/planning-export-excel` 2be70bb'de korunuyor, delil worktree'de duruyor; sonraki denemede tekrar kaldırılacak
