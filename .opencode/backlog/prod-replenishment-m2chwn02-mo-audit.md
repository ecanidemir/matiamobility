---
id: prod-replenishment-m2chwn02-mo-audit
title: M2CHWN02 Chain Ring - Welded MO ihtiyaci denetimi
kind: research
status: done
parent: prod-replenishment-143-audit
---

## Objective
[M2CHWN02] Chain Ring - Welded urununun replenishment'ta neden 127 adet (denetim ani) ihtiyac gosterdigini, tuketen MO'larin gercekten gerekli olup olmadigini kanitla belirlemek.

## Acceptance
- Tuketen MO listesi: ad, mamul, miktar, durum, tarih, origin/satis baglantisi, rezervasyon durumu, ilerleme.
- Ureten MO(lar) ve acik PO ile net ihtiyac hesabi mutabakat.
- MO bazinda hukum: gerekli / gereksiz (iptal adayi-dupe-tarihi gecmis vb.) + gerekce.
- Prod salt-okunur; yazma yok.

## Execution
- Baslangic: 2026-12-30, parent-direct odoo_19 MCP (salt-okunur). Guncel: elde(WHTR+56D)=57, forecast=-127, to_order=127, outgoing=184, incoming=0.
- MO19-002-002 (2369, Upper Body-Weld 18, progress): tuketim 72, tum 24 bilesen assigned/rezerve; kardes -001 7 done; toplam 25 = ust SBC/26-00763-002 (kataforez 25) ihtiyaci. GERCEK; eksik 15.
- SBC-00644-002 (2040, Pressed Ring 112, confirmed): PO/26-00080 (Emin Ince) 170 siparis/158 alinmis (58 + 7 Ara 100 teslim); bilesen hareketi (112) hic tuketilmemis (quantity=0), resupply 100 (7 Ara ayni gun) acik. BUYUK OLCUDE BAYAT; kalan gercek is 12 mamul / 12 halka.
- Taslak MO-00021 (73, 11 adet draft): 8 Kas'tan onaysiz, tek bilesen draft; tedarik sayilmaz.
- Hukum: gorunen 127'nin gercek karsiligi net 27 yeni halka (MO19 eksigi 15 + SBC kalan 12). Uretim BoM: 1x M1CHRN02 Bended; urunde satici/PO gecmisi yok.
- Uyari: quant Production +186 / Inventory adjustment -243 (goc artigi); 56D 57 adedin fiziksel sayimi gerekli.
- Next: kullanici karari (SBC-00644-002 duzeltme, resupply-100 iptal degerlendirme, 27 uretim onayi, taslak MO73). Prod yazma yapilmadi.
