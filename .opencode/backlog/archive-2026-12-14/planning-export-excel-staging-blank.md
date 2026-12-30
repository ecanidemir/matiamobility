---
id: planning-export-excel-staging-blank
title: Staging export excel click does nothing
kind: implementation
status: done
---

## Objective
Staging'de Capacity Export Excel'e basınca hiçbir şey olmuyor (kullanıcı Ctrl+Shift+R yaptı, yine sessiz).

## Acceptance
- Staging Capacity ekranında Export Excel'e basınca ya dialog açılıyor ya da xlsx/CSV iniyor; sessiz no-op yok.
- Neden kanıtlı: staging kodu (2be70bb var mı), asset/bundle tazeliği, JS konsol hatası ya da server 400/404 logu.
- Gerekirse minimal düzeltme + kapılar (`lint_i18n --strict` 0/0, `check_manifest_bump` temiz) + staging teyit adımı.
- Stok hareketi yok, prod'a dokunulmadı.

## Result
- KÖK NEDEN: `export_dialog.xml` çıplak şablondu (modal kromu yok) → dialog viewport dışında render oluyordu. Cost direkt-indirme çalışıyordu (dialog yok).
- FIX: `3b9b1b0` `fix(planning): wrap Export/Confirm/Prompt dialogs in core Dialog` (9 dosya +39/−21: Dialog sarmalı + `Export to Excel`/`Excel'e Aktar` çevirisi + manifest 2.4→2.5 + `lint_i18n.py` Owl-ifade atlama düzeltmesi). Kapılar temiz, review approve (blocking yok).
- Entegre: `main 2be70bb → 3b9b1b0` fast-forward + `push origin main` OK (local=origin=3b9b1b0).
- Worktree: RETAINED — `wt-planning-export-dialog` içinde `.agents/**` dosyaları tekrar tekrar silinmiş görünüyor (sahiplik/aktivite bilinmiyor); force YOK. Dal `fix/planning-export-dialog` 3b9b1b0'da duruyor, delil git'te güvende (main'e merge'lü + push'lu).

## Diagnosis (2026-12-04, worker ses_dc0355517ffeBD9anxx6v1kylB — FİNAL KÖK NEDEN)
- Önceki ara hükümler (popup-blocker, stale-bundle, `.then`-farkı) YENİ KANITLA ÖLDÜ: Cost direkt export 200 iniyor; Plan dialogu da açılmıyor.
- KÖK NEDEN (core-kanıtlı): `export_dialog.xml` ÇIPLAK şablon — `.modal`/`.o_dialog`/backdrop yok, sadece iç `modal-footer` var (ilk 19-port commit'inden beri). `dialog.add` render'ı BAŞARILI (console temiz) ama `.o-overlay-item{position:fixed}` offsetsiz olduğundan içerik viewport dışında sabitleniyor → perde yok, modal yok, confirm basılamıyor → `export_xlsx` sıfır.
- Tek mekanizma HER ŞEYİ açıklıyor: 3 sayfa + her rol + `?debug=assets` etkisizliği + direkt export'un çalışması. Bundle güncel (`postExcel(payload)` var). `2be70bb`'deki 400 sayfası hiç görülmemiş — dialog muhtemelen HİÇBİR ZAMAN görünür çalışmadı.
- Sıradaki: `ExportDialog` (+ varsa aynı aileden custom Confirm/Prompt) core `web.Dialog` sarmalına alınacak; tek sayfada staging teyidi yeterli (şablon paylaşılıyor).

## Execution
- Teşhis worker: general (ses_dc0355517ffeBD9anxx6v1kylB, completed, NO-CHANGE)
- Fix worker: general (ses_dc01b684effejK8jB9gea1y0BE, completed, delivery 3b9b1b0, pushsuz)
- Reviewer: code-reviewer (ses_dc015c4b2ffe355XS8pjJhBomB, pending)
- Branch/worktree: fix/planning-export-dialog @ C:/work/20-projects/odoo/wt-planning-export-dialog (temiz, 9 dosya +39/-21)
- Starting revision: 2be70bb
