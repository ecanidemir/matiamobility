---
id: inv-product-pdf-research
title: Ürün PDF butonu — çekirdek product.document doğrulama
kind: research
status: done
---

## Objective
Backend ürün formunda referans koduyla aynı isimli tek PDF'i açan buton için çekirdek `product.document` yapısının yeterli olduğunu kanıtla.

## Acceptance
- staging `fields_get` ile `product.document` alanları + `product.template` bağlantısı doğrulandı (res_model/res_id delegation, 39 field).
- Ürün formu Documents akışı + butondan PDF açma (`ir.actions.act_url`, `target='new'`, `/web/content/.../raw?download=false`) belirlendi.
- Tek-PDF kuralı: `<default_code>.pdf`, boş/tekil-olmayan/eksik → gizli; yalnız template-seviyesi dokümanlar.

## Execution
- worker: general ses_e07e59b0cffeXya33th2iTPBy5 (staging salt-okunur, 0 yazma) — COMPLETED 2026-11-20
- explorer: ses_e07e08a10ffejZpFZgMXYfw5v3 (repo deseni: inventory haritası + m6_genealogy toplu-script kalıbı) — COMPLETED
- result: özel Binary alan/model yok; `product.document` yeniden kullanımı onaylandı. Staging'de 0 doküman (greenfield).

## Notes (web araştırması, 2026-11-20)
- `product_document_type` (OCA, 19.0 VAR): tip sınıflandırma, tek PDF'te şart değil.
- `website_sale_product_attachment` (17.0'a kadar): webshop referansı, kapsam dışı.
- Drive canlı senkron (Webkul/SM/FaOTools/Novator): ücretli + bakım yükü → reddedildi; Drive klasör = kaynak, script kopyalar (V1).
