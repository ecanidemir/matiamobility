---
id: prod-replenishment-143-audit
title: Prod replenishment 143 urun detayli denetim raporu
kind: research
status: done
---

## Objective
Prod'da (matia.cloudpepper.site) replenishment ekraninda gorunen 143 urunun gercekten gerekli miktarlarda olup olmadigini, neden replenishment'a dustugunu ve neden otomatik satinalma/uretim acilmadigini urun bazinda kanitla belirlemek.

## Acceptance
- 143 urunun tam listesi: urun, stok (onhand/free/reserved), reorder kural i (min/max/qty_to_order), acik PO/MO/stok hareketi, kategori/rota bilgisi.
- Siniflandirma: gercekten gerekli / zaten siparis uretimde karsilaniyor / kural hatali (min/max/rotalar) / segmentasyon-urun tipi hatasi vb.
- Otomatik PO/MO neden acilmadi sorusuna mekanizma duzeyinde cevap.
- Rapor kullaniciya sunulur; prod veri salt-okunur kalir (yazma yok).

## Execution
- Baslangic: 2026-12-30, parent-direct canli veri (odoo_19 MCP + XML-RPC audit scripti, salt-okunur).
- Bulgu: 152 aktif orderpoint tamamı trigger=manual, min/max=0. qty_to_order>0: 144 urun (143 IST + 1 SLC TEKRMD06).
  Talep: MO bilesen 146 hareket, fason resupply 124 hareket. 103 urunde acik tedarik yok; 21 istenmeyen isaretli.
- Rapor: docs/replenishment-rapor-2026-12-30.md (144 urun tablosu). Kanit CSV: scratch/replenishment_143.csv.
  Scriptler: scratch/replenishment_audit.py, rep_analyze.py, rep_moves.py, rep_report.py.
- Next: trigger/min-max/fason-bilesen karari kullanicida (bu turde prod yazma yapilmadi).
