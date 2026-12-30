---
issue: 15
id: qc-ncr-mixed-lang-gate
title: Kapı mesajlarindaki karisik-dil duzeltmesi (Affected Batches)
kind: implementation
status: done
---

## Objective
"İncelemede öncesi doldurun: Affected Batches." mesajinda kalan "Affected Batches" Turkce olmali ("Etkilenen Partiler"); ayrica Gonder/Karar/Kapat kapilarindaki tum alan-adi mesajlari ayni sinif hata icin taranacak.

## Accept
- Kok neden dosya:satir kanitli (alan string'i mi, sabit liste mi, eksik msgstr mi).
- tr.po dogru kayit (mevcut line_ids cevirisiyle TUTARLI; dup msgid ACILMAZ).
- Tum kapilar taranir; bulunan her karisik-dil ayni commit'te duzelir.
- Gate/faz kilidi/alan davranisi DEGISMEZ.
- Kapilar: lint strict 0/0 + py_compile/node/XML (degisene gore).

## Execution
- oturum-1: ses_e2080b9dcffeQpM3n4okd9Mbzx — kullanim limitine takildi (yarim kaldıysa uncommitted iz olabilir).
- oturum-2 (retry): general, ses_e207cb337ffe92wYdWM7TRm735 — baslik 1c3291e bekleniyor; yarim isi ustune devam ediyor.
- reviewer: odoo-reviewer ses_e20779c86ffeyV6wOmY6n2GTIw — BLOKLAYICI YOK (11/11 occurrence gercek _() ile eslesiyor)
- push: 1c3291e..57601e7 done (diff-stat 2 dosya +23/-1, lint strict 0/0)
- NOT: bu surumde etiket henuz "Affected Batches/Etkilenen Partiler"; "Affected Products/Etkilenen Urunler" rename 1.3.72'de
- next: staging panel Update now + `-u matiamobility_qc` + TR mesaj teyidi (kullanicida); sonra done

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
