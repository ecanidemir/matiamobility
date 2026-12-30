---
issue: 21
id: qc-ncr-rework-rename-closebug
title: Tamir adlandirmasi + tamirli NCR kapatma stok hatasi
kind: implementation
status: done
---

## Objective
Kullanici (16.11.2026, foto-kanitli): (A) "Yeniden Isleme" kullanici-dili "Tamir" olacak (menu "Tamir Isleri" ile uyum; teknik adlar aynen). (B) Tamir isi bitmis (R1 Done, 12dk, harcanan parca yok) NCR 26-00050 Kapat'ta "NCR alaninda [E2MBAN02] icin yalnizca 0.0 var" patliyor.

## Accept
- A: kullanici-gorunur rework/Yeniden Isleme 0 (teknik adlar aynen); tr.po tutarli, stale yok.
- B: teshis kanitli (urun nerede + bekci nereye bakiyor + neden) + minimal duzeltme (RPC bypass kapali, faz kilitleri aynen).
- Kapilar: lint strict 0/0 + py + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (rework rename + close bug), sessionID ses_e1e9a1d6effe9OJ5AwFWPQtmV2
- base: 0806818 (remote main) -> hedef 1.3.91
- reviewer: ses_e1e89488dffejgpFYH0HEfmvjB (sonuc bekleniyor)
- 16.11 gece: is tamam (commit `1070308`, 13 dosya, push YOK). Teshis: urun ORADA (178'de 2.0), bekci rezerve dustugu icin 0.0 buluyordu (kendi karar transferi assign → self-block). Duzeltme: elde-miktar karsilastirmasi. Rename: EN Rework→Repair, TR Yeniden Isleme→Tamir (teknik adlar aynen). Parent teyidi: diff 13 dosya (tamami qc, yabanci yok) + lint qc/full 0/0 + XML ALL OK + py OK. Review sonrasi push + staging `-u` + restart + ekran teyidi.
- 16.11 gece: review BLOKLAYICI YOK (self-block gercek, asiri-onay kapanista yakalanir, own-excluded'a gerek yok, terminoloji eksiksiz+teknik-ad guvenli; 4 POLISH not). Parent ek-teyidi: `tr.po:2040` SMS bos-msgstr BU DIFF DISI (pre-existing, diff'te yok) -> dokunulmadi. Push `0806818..1070308` done (remote `1070308`). Siradaki: staging `-u` + restart + ekran teyidi (Tamir dili + 26-00050 Kapat akisi: dogrulama istegi).

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
