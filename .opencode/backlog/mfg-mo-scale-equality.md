---
id: mfg-mo-scale-equality
title: MO miktar artisi - stoksuz DB'de olcek sinirinda blok
kind: investigation
status: done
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

## Sonuc (2026-12-14, orchestrator) - DONE
- Kok neden: `_matia_demand_within_mo_scale` `mo.product_qty * move.unit_factor` kullaniyordu; `unit_factor = talep / (MO miktari - uretilen)` oldugundan cap her zaman mevcut talebe esitleniyor, esitlik dahil her artis bloklanıyordu.
- Duzeltme (`stock_move.py`): cap BOM oranindan = cekirdek `_get_moves_raw_values` + `mrp.bom.explode` ile ayni matematik (MO miktari yuvarlamasiz BOM birimine, satir miktari BOM satiri biriminde UP). Sifir kontrolu BOM satiri biriminde; BOM okumalari sudo; `bom_line.bom_id != mo.bom_id` (phantom/degismis BOM) ise stok kapisina don.
- Test: `test_27` skip kaldirildi + `test_29_mo_qty_increase_fractional_bom_ratio` (BOM 3/satir 1, MO 1->4; UP serbest, bir hassasiyet adimi ustu blok).
- Review: code-reviewer oturumu `ses_d8e8eb5bfffef4HohX7xT6bEb2`. Tur 1 BLOKLAYICI (HALF-UP vs cekirdek UP yuvarlamasi) -> duzeltildi; tur 2 BLOKLAYICI (test_29 yanlis oran) -> duzeltildi; tur 3: "No blocking issues found".
- Kapilar: py_compile OK; lint_i18n --strict 0/0; manifest bump YOK (kod-only, SKIP_MANIFEST_BUMP=1 ile kapi bilincli atlandi).
- Commit `f20e3f3` (main'e push edildi). Staging (test-matia, f20e3f3 deploy edildi): `test_16`, `test_27`, `test_29` kosuldu -> EXIT=0, FAIL/ERROR yok.
