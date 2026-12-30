---
issue: 25
id: qc-ncr-suggestion-required
title: Oneri Turu (secim) Gonder'de zorunlu
kind: implementation
status: done
---

## Objective
Kullanici karari: "Oneri Turu" (suggestion tipi Selection) zorunlu olacak — 1.3.40 submit-alani konvansiyonuyla ayni (taslak Kaydet de bloklar, cekirdek kirmizisi + Gonder'de server adli mesaj + JS sessiz-kirmizi).

## Accept
- View `required="1"` (view-required, model-required DEGIL — wizard/split/part akislari patlamasin; 1.3.40 deseni).
- Server submit gate'e eklenir; JS gate setine eklenir.
- Text donusumuyla ayni commit (1.3.72).
- `tr.po` yeni msgid gerekirse EN+TR.

## Execution
- on-kosul: karisik-dil 1.3.71 bitince; Text donusumuyla birlestirilir (tek bump).
- DONE 15.11: commit e2c7fc1 icinde (view required="1" + server gate + JS seti) + push ac84968..e2c7fc1.
- next: staging teyit (kullanicida); sonra done.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
