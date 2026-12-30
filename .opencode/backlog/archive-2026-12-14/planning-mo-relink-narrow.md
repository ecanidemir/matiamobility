---
id: planning-mo-relink-narrow
title: MO relink aramasini planin kendi MO'larina daralt
kind: implementation
status: done
---

## Objective
Kullanıcı kararı (2026-12-04): MO tarafı DARALTILSIN. Relink araması (`origin+ürün+şirket+cancel-dışı`) yerine yalnız planın kendi üretim emirleri (`plan.mo_ids` kümesi) içinde arama; bitmiş/manuel/yabancı MO eşleşmesin, revive döngüsü (unrelease→rebuild→release) korunsun.

## Scope
- `action_create_mos` araması (`procurement_fulfill.py:990-995`): global search → `plan.mo_ids` filtreli lookup (picking_type filtresi ucuzsa eklenir; tarih filtresi YOK — gerekçeli).
- `_mo_covers_line` imzası değişmez; başarılı-relink için eksik olan testi ekle (bugün güvencesiz).
- `test_02e` (unresolvable UoM → skip) aynen geçmeli.
- PO/RFQ tarafına DOKUNULMAYACAK (ayrı karar bekliyor).

## Acceptance
- Bitmiş MO relink'e aday olamaz; yabancı/manuel MO eşleşmez; revive döngüsünde eski MO yeniden bağlanır (sıfır yeni MO).
- Başarılı-relink testi yeşil + mevcut `test_02*` yeşil.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stok hareketi yok, 15'e yazma yok, prod'a DOKUNULMADI. Push yok.

## Execution
- Worker: general (ses_dbe6e726bffe7833B7JERzZSMN)
- Branch/worktree: TBD by worker (taban a8985a0, main kirli korunacak)
- Starting revision: a8985a0
