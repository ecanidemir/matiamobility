# Plan: Locations Gorunumunde Lotsuz Quant Deligi (inventory 1.0.2)

## Sorun

`stock-locations` sayfasi (`stock.view_stock_quant_tree_editable`, editable list,
`create="1"`) lot takibi zorunlu urunde (`P2CPAS32`, `tracking=lot`, staging teyitli)
lot bosken satir kaydediyor. Kayit sonrasi `lot_id` `readonly="id or ..."` ile
kilitlendigi icin duzeltilemiyor; `user_id` set edildiginden
`_unlink_zero_quants` (sadece `user_id IS NULL` siler) de temizlemiyor.
Ornek: staging `stock_quant` id 2932 (`WHUS/Stock`, qty NULL, lot NULL, user 2).

## Kok neden (canli kanit, test-matia == prod, diff temiz)

- `stock_quant_views.xml:107`: `lot_id` zorunlu DEGIL (`required` yok); form
  gorunumunde (`view_stock_quant_form_editable`) `required="tracking != 'none'"`
  varken liste gorunumunde yok.
- `stock_quant.py:264` `create()`: inventory_mode'da `product/location/lot` izinli
  alanlar; lotsuz create gecerli sayiliyor, `lot=None` ile quant aciliyor.
- ayni delik `view_stock_quant_tree_inventory_editable`'da da var; bu plan yalniz
  raporlanan Locations gorunumunu kapatir (dar kapsam).

## Degisiklik (matiamobility_inventory 19.0.1.0.1 -> 19.0.1.0.2)

- Yeni `views/stock_quant_views.xml`: `stock.view_stock_quant_tree_editable` mirasi,
  tek xpath `//field[@name='lot_id']` -> `required="tracking in ('lot', 'serial')"`.
  `readonly` aynen kalir (server `write()` zaten lot degisimini reddeder;
  NULL-qty karsilastirma tuzagina girilmez).
- Manifest `data`'ya yeni dosya (views sirasi korunur). Yeni kullanici metni YOK
  (attribute-only) -> `tr.po` degisikligi gerekmez.
- Kayitli lotsuz sifir satirlar upgrade'de etkilenmez (view `required` sadece
  kaydetme aninda calisir); 2932'nin silinmesi ayri onayli tekil islem.

## Dogrulama

- Local: XML parse + `lint_i18n.py` 0 hata + pre-commit hook.
- Staging (kullanici panel: Update now -> inventory Upgrade): lotsuz satir
  kaydi engellenir (kirmizi zorunlu alan); normal urunlerde akis ayni; 2932
  silinir; `WHUS/Stock` dagilimi teyit.
- Prod: staging GECER olmadan Upgrade YOK (deploy-penceresi kurali: stored alan
  yok, pencere riski yok).

## Deploy

`git push` -> panel Update now -> Apps Upgrade (staging once, prod ayri onay).
