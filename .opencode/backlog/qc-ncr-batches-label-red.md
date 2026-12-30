---
issue: 9
id: qc-ncr-batches-label-red
title: Etkilenen Partiler -> Etkilenen Urunler + zorunlu kirmizi isaret
kind: implementation
status: done
---

## Objective
Kullanici geri bildirimi (15.11.2026): (1) "Etkilenen Partiler" yerine "Etkilenen Urunler" daha anlamli; (2) line_ids zorunlu oldugu halde Tanim sekmesindeki gibi kirmizi isaretlenmiyor.

## Accept
- EN kaynak da "Affected Batches" -> "Affected Products" (kullanici karari 15.11.2026); TR "Etkilenen Urunler". Msgid degisimi + tr.po guncellenir; gate mesajlarindaki label ayni terimden beslendigi icin otomatik tutarli.
- Bos line_ids Gonder oncesinde Tanim sekmesindeki zorunlularla AYNI kirmizi gorunumu verir (separator + widget; `o_field_invalid` deseni).
- Kapi: lint strict 0/0 + XML + node --check (JS degisirse).
- Davranis degisikligi YOK (sadece etiket + gorunum; gate mantigi aynen).

## Execution
- on-kosul: 1.3.71 review+push bitince; 1.3.72 (Text + Oneri Turu zorunlu + placeholder) ile TEK committe birlestir (ayni dosyalar: ncr_views.xml, ncr_gate.js, tr.po).
- arastirma: kirmizi yoklugun kok nedeni (separator vs x2many widget vs JS gate seti) worker tarafindan dosya:satir kanitli bulunacak; varsayimla degil.
- DONE 15.11: commit e2c7fc1 icinde (EN "Affected Products" + TR "Etkilenen Urunler" + separator hook + JS SEPARATOR_HOOKS + ncr_gate.scss) + push ac84968..e2c7fc1.
- next: staging teyit (kullanicida); sonra done.

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
