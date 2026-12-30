---
id: inv-line-import-research
title: SO/PO/INT Excel satir ekleme arastirmasi (OCA taramasi)
kind: research
status: done
---

## Question
Satis siparisi formundaki butonla Excel'deki parca kodu + miktar listesini SO'ya gecirme
israfi icin uygun hazir/OCA modulu var mi? PO ve dahili transfer (INT) icin de gecerli mi?

## Evidence
- Repo ici (explore): `matiamobility_sale*` yok; Excel okuyan custom kod yok (`openpyxl`/`xlrd`
  `matiamobility_*` icinde 0 eslesme). `sale.order` inherit yalniz
  `matiamobility_intercompany`'de (fiyat sync + search filter, form butonu yok).
- Odoo standart `base_import` (liste gorunumu Yildiz > Import): SO formu baglami yok,
  `product_id` ID eslestirmesi ister; kod+miktar akisina UX yok. Elendi.
- OCA `sale-workflow/sale_order_line_input` (19.0):
  https://github.com/OCA/sale-workflow/tree/19.0/sale_order_line_input
  Liste gorunumunden hizli satir girisi; Excel okumaz. Elendi.
- OCA `edi/sale_order_import` (19.0):
  https://github.com/OCA/edi/tree/19.0/sale_order_import
  UBL XML/PDF elektronik siparis; Excel destegi yok. Elendi.
- apps.odoo.com'daki Excel import modulleri ucretli 3rd-party; proje politikasi
  (once OCA, yoksa `matiamobility_*`, repoda canli 3rd-party yok) geregi elendi.

## Conclusion
Uygun hazir modul YOK. Ozel wizard dogru yon. Kullanic karari: ev sahibi
`matiamobility_inventory` (tek yer; SO/PO icin `sale`+`purchase` depends eklenecek).

## Uncertainty
- CloudPepper server'da `openpyxl` kurulu mu? Degilse `external_dependencies` + kurulum gerekir.
  (Orkestrator staging'de dogrulayacak.)
