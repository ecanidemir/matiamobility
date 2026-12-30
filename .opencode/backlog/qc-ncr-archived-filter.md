---
issue: 8
id: qc-ncr-archived-filter
title: Arsivlenmis NCR filtresi
kind: implementation
status: done
---

## Objective
Kullanici bulgusu (16.11.2026): 15'ten gelen arsivli NCR'lar listede gorunmuyor; Filtreler'de "Arsivlenmis" secenegi YOK (foto-kanitli). Arsiv = `active=False` → varsayilan arama disi.

## Tasarim (onayli)
- NCR search view'a `<filter name="inactive" string="Archived" domain="[('active','=',False)]"/>` (TR: "Arsivlenmis") — standart Odoo deseni.
- Baska degisiklik YOK (liste/form/mantik aynen).

## Accept
- Filtreler'de "Arsivlenmis" gorunur; tiklayinca yalniz arsivliler listelenir (TR/EN).
- Kapilar: lint strict 0/0 + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (archived filter), sessionID ses_e1e7bd9a4ffeZ3drP0JAcsSJjv
- base: 31c2401 (remote main) -> hedef 1.3.93
- reviewer: ses_e1e7a269effe66m5lu4kzMdXiD (BLOKLAYICI YOK; OR-bilgi notu + name tercihi aynen)
- 16.11 gece: is tamam (commit `926f0e7`, 3 dosya: views+manifest+tr.po, push YOK). Parent teyidi: diff 3 dosya + lint qc/full 0/0 + XML OK. Review sonrasi push + staging `-u` + ekran teyidi (Filtreler → Arsivlenmis).
- 16.11 gece: review BLOKLAYICI YOK. Parent: `git show --name-only` 3 dosya + kapilar yesil -> push `31c2401..926f0e7` done (remote `926f0e7`). Siradaki: staging `-u` + restart + ekran teyidi.
- 16.11 gece: vendor-gap isi baslatildi (ses_e1e79a683ffeLFtzMJDga0sl4f, base local `926f0e7` -> hedef 1.3.94): wizard tedarikci sorusu + parent write (split-context) + cocuk mirasi.
- 16.11 gece: 1.3.92 push'laninca yol acildi -> is baslatildi.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
