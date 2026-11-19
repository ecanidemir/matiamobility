---
id: mfg-mo-scale-equality
title: MO miktar artisi - stoksuz DB'de olcek sinirinda blok
kind: investigation
status: queued
---

## Objective

`test_27_mo_qty_increase_scales_demand_without_stock` temiz bir veritabaninda
(stok yok) dusuyor:

```
ValidationError: TEST MFG COMP at WH/Stock: need 3 Units but only 0 on hand; increase is blocked.
```

Test, MO miktari 2 -> 3 yapildiginda ham talebin olcekte (3 birim) serbest
kalmasi gerektigini iddia ediyor. Staging'de stok oldugu icin fark edilmemis
olabilir; CI stok olmadan kosuyor.

## Teshis beklentisi

- `_matia_demand_within_mo_scale` karsilastirmasi `<` mi `<=` mi? Sinir
  esitliginde (need == MO qty x unit_factor) blokluyorsa off-by-one.
- `matia_allow_demand_increase` context'i `mo.write` zincirinde ham hareket
  yazimina kadar tasiniyor mu?
- UoM cevrimi (unit_factor) sifir/1 varsayimlari.

## Accept

- Stoksuz DB'de MO miktari 2 -> 3 artisi bloklanmaz.
- Olcek ustu (or. 10 birim) artis hala bloklanir (test_16/27 ikinci kismi).
- `@unittest.skip` kaldirilir, CI'da test_27 yesil.
