---
id: planning-plan-level-colors
title: Plan satirlarinda Capacity tipi seviye renklendirmesi
kind: implementation
status: done
---

## Objective
Plan ihtiyaç-ağacında alt-BOM satırları (L1, L2...) renksiz; Capacity ekranındaki seviye rozeti/renkleri Plan'da da kullanılsın. Ortak format (`planning.scss` içindeki seviye stilleri) yeniden kullanılacak — yeni stil icat edilmeyecek.

## Acceptance
- Plan ağacında seviyeli satırlarda Capacity ile aynı rozet/renk görülüyor (L1, L2... derinliğe göre).
- Ortak SCSS sınıfı yeniden kullanılıyor; kopya stil yok.
- `lint_i18n --strict` 0/0 (yeni metin varsa EN + TR), `check_manifest_bump` temiz. Stok/prod etkisi yok. Push yok.

## Execution
- Worker: general (ses_dbfc1f488ffesgOnYVjxxGF92F — batch-2 oturumuna eklendi, aynı worktree; yazar çakışması yok)
- Branch/worktree: feat/planning-improve-batch-2 (taban bb154d3; NOT: sütun düzeltmesi 3d1c70c main'e alındı, dal main'in gerisinde kalabilir — worker senkronu kendisi yönetecek, ana oturumdan teyitli)
- Starting revision: bb154d3
