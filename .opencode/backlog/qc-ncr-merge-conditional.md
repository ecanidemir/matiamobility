---
issue: 14
id: qc-ncr-merge-conditional
title: Sartli Kabul'u Stoga Iade'ye birlestir (veri tasiyarak)
kind: implementation
status: done
---

## Objective
Kullanici karari (16.11.2026, "tavsiye edildigi gibi"): `conditional_accept` AYRILIGI kalkiyor, `return_stock` tek karar oluyor. Kod davranisi birebir ayni (taranmis); 202 kayit tasinacak (1 conditional + 201 return_stock; aktif risk kucuk).

## Tasarim (onayli)
- Selection'dan `conditional_accept` duser; joint tuple'lar tek degere iner; split wizard 5→4 sutun; filtre/pivot/rapor sadeleşir; `tr.po` stale temizligi.
- Veri tasiyima: pre-migrate SQL `UPDATE ... SET decision='return_stock' WHERE decision='conditional_accept'` + post-migrate chatter notu ("Onceki karar: Sartli Kabul..."). Yedek + not sarti.
- `rework_verdict="conditional"` AYRI kavram — dokunulmaz (rapor/view/JS kosullari korunur).

## Accept
- Karar listesinde tek "Stoga Iade (Tavizli)"; eski kayitlar tasiNmis + notlu.
- Split dagitimda sartli sutunu yok; dagitim return_stock'a gider.
- Kapilar: lint strict 0/0 + py + XML; migration dry-run (staging klon? yoksa rollback'li prova YOK — staging `-u` oncesi yedek + sonrasi sayim); review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (merge conditional), sessionID ses_e1e6c1899ffefPPepf4TH3RM86 (NOT: 1.3.95 cakismasi cozuldu — 1.3.96, taban 9db2dc3 tazeli + clobber kontrolu)
- base: 9db2dc3 -> hedef 1.3.96
- reviewer: ses_e1e67bb06ffeg0BT7HWoTN6LIu (BLOKLAYICI YOK; tekilleme tam, verdict/preset korunmus, migration idempotent/guvenli; 3 POLISH not)
- 16.11 gece: is tamam (commit `5fb2ccf`, 11 dosya: ncr.py + split wizard/py+xml + views + rapor + JS + tr.po + README + manifest + migrations/19.0.1.3.96(pre+post), push YOK). Parent teyidi: diff 11 dosya + lint qc/full 0/0 + py OK + XML ALL OK + node OK. Review sonrasi push -> `9db2dc3..5fb2ccf` done (remote `5fb2ccf`). Siradaki: staging YEDEK + Update now + `-u` (migration log + sayim 0 + chatter notu) + restart.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
