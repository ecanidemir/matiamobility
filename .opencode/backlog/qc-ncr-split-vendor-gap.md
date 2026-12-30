---
issue: 23
id: qc-ncr-split-vendor-gap
title: Bolmede tedarikci cikmazi (kaynak-kilitli alan)
kind: implementation
status: done
---

## Objective
Kullanici bulgusu (16.11.2026): split'te Tedarikciye Iade secilince tedarikci SART, ama tedarikcinin yazildigi alan (Tanim/kaynak) o fazda kilitli → cozum yok, cikmaz sokak. Oneri: Tedarikci Baglantili bolumunu incelemede aktif yapmak veya baska yol.

## Teshis beklentisi (is acilirken dogrulanacak)
- `vendor_id` submit sonrasi phase-lock ile kilitli (Description salt-okunur); split `_check_split_ready` vendor_return'da vendor ister → tedarikcisiz NCR'da vendor'a dagitim imkansiz.
- Aday cozumler: (a) wizard'a tedarikci sorusu (secim aninda toplanir, parent write'a split-context ile yazilir, cocuklara miras); (b) vendor alanlarini submitted'da manager'a acmak (faz-kilidi esnetir).

## Accept
- Tedarikcisiz NCR'da vendor'a dagitim MUMKUN olur (tek yol, net mesajlarla).
- Faz kilidi felsefesi korunur (tercih: a; b ancak gerekceli).
- Kapilar: lint strict 0/0 + py + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (split vendor heal), sessionID ses_e1e79a683ffeLFtzMJDga0sl4f
- base: local `926f0e7` -> hedef 1.3.94
- reviewer: ses_e1e759a6effeDpkUASkEvJ8vgb (BLOKLAYICI YOK; muafiyet darligi + wizard-kazanir + prefill-maske + diff-teyidi POLISH)
- 16.11 gece: is tamam (commit `e8e65bf`, 5 dosya, push YOK). Teshis: vendor sarti + faz-kilidi = cift kilit. Duzeltme: wizard vendor sorusu (x_has_vendor_return) + parent write (farkliysa, split-context) + faz muafiyeti (yalniz 2 alan) + cocuk mirasi. Parent: diff 5 + lint 0/0 + py + XML OK -> push `926f0e7..e8e65bf` done (remote `e8e65bf`). Siradaki: staging `-u` + ekran teyidi (tedarikcisiz NCR'da vendor dagitimi).
- 16.11 gece PASIF-ALAN ISI (ses_e1e6daeddffejWvQZ4D0Ydrvff, TAMAM: commit `9db2dc3` 1.3.95, 2 dosya, push YOK): teshis = invisible istemcide yeniden degerlenmiyor (server ister, alan gizli). Duzeltme: vendor alani her zaman gorunur (required yok). Parent: diff 2 + lint 0/0 + XML OK. Review'de (ses_e1e6abecfffenF9NHJttMWFDt7).
- SURUM NOTU: merge 1.3.95 hedefliyordu, bu commit numarayi aldi → merge 1.3.96'ya cekildi (taban tazeleme + clobber kontrolu iletildi); auto-close 1.3.97'ye kaydi.
- 16.11 gece: review BLOKLAYICI YOK (yan etki yok, gorunurluk gecerli; 2 POLISH not: olu tasiyici, sessiz yok-sayma). Parent: diff 2 + lint 0/0 + XML OK -> push `e8e65bf..9db2dc3` done (remote `9db2dc3`). Siradaki: staging `-u` + restart + ekran teyidi (Tedarikci alani her zaman gorunur).

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
