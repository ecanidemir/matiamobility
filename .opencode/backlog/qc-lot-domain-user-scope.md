---
id: qc-lot-domain-user-scope
title: Lot dropdown tasiyicilari kullanici-kapsamina indir (capraz-sirket crash)
kind: implementation
status: done
---

## Objective
Tamir isi (ve ayni desen) lot dropdown'lari tek-sirket kapsamda AccessError vermesin: tasiyici yalniz okunabilir lotlari tutar; Eldeki kolonu ve server guard'lar dogrulugu korumaya devam eder.

## Acceptance (kullanici arızasi 19.11: available_lot_ids + Administrator + stock.lot read AccessError)
- Kok neden: `stocked_lot_ids` sudo ile capraz-sirket lot id'leri donduruyor (3948/4005 lot damgali); `available_lot_ids` M2M cache'ine yazilirken/okunurken kural patliyor.
- Duzeltme: tasiyici compute sudo-id'leri KULLANICI aramasiyla suzer (`search([('id','in',sudo_ids)])` — asla raise etmez, sadece filtreler); `own` (mevcut lot) yalniz okunabilirse korunur (`exists()` kapsami).
- Eldeki (available_qty Float) + server guard'lar (free-stok, urun-aidiyet, tracking) aynen — dogruluk kaybi YOK; sadece liste okunabilir-kume ile sinirli.
- Kapsam: `matiamobility_qc` icindeki TUM `available_lot_ids` tasiyicilari (NCR satiri, wizard satiri, rework satiri, MO-NCR wizard satiri). Manufacturing wizard AYNI delik (ayri takip bileti parent'ta).
- Residual (bilincli): kaydin KENDI lotu kapsam-disiysa (capraz-sirket lot secili) form o alanda sirket-degisimi ister (Odoo standart mesaji) — tasiyici crash'i kapanir, veri-delik acilmaz.
- Cift-dil: yeni metin beklenmiyor. Kapilar: fields_get + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u otomatik modda.
- Commit SADECE bu isin dosyalari. Version 19.0.1.3.142.

## Execution
- base: (baslarken guncel main = 5a815bc)
- worker: (baslatiliyor)
- reviewer: (sonuc gelince)
