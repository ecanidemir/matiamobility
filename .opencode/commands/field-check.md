---
description: Model/alan dogrulama (odoo_19 MCP fields_get, salt-okunur)
agent: build
---

Hedef: **$ARGUMENTS** (ornek: `matiamobility.ncr`, `matiamobility.ncr.state`, `sale.order`)

`odoo_19` MCP ile **salt-okunur** dogrulama yap. Yazma islemi yok.

1. Model adi verildiyse: `fields_get` ile tum alanlari cek. Tablo halinde
   `field | type | required | relation/comodel | selection` kolonlariyla ozetle.
2. Alan adi verildiyse (`model.field`): once modelin `fields_get` ciktisinda alanin
   **var olup olmadigini** kontrol et. Yoksa benzer isimler oner (`state`, `status` gibi
   yakin eslesmeler); varsa tipini, required/readonly olusunu ve `selection` degerlerini yaz.
3. Emin olmadigin alan icin `search_read` ile 1-3 kayit ornegi cek ve gercek degerleri goster.
   `aggregate_records` kullanma (`__count` Fault verir).
4. Ciktiyi su formatta ver:
   - **Var mi:** evet/hayir
   - **Tip ve kisitlar**
   - **Ornek degerler** (varsa, en fazla 3)
   - **Kod icin oneri:** hangi alan/API kullanilmali, hangisinden kacinilmali

Veri cekilemezse (baglanti/credential hatasi) hatayi aynen goster ve tahmin yurutme.
