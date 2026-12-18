# sale-so-price-apply — SO fiyatlarını ürün satış fiyatına ve fiyat listesine aktar

Bilet: `.opencode/backlog/sale-so-price-apply.md` (ana checkout, salt-okunur referans).
Çalışma alanı: worktree `wt-so-price-apply`, dal `qc-so-price-apply`, taban `ff38771`.

## Amaç

Yeni `matiamobility_sale` modülü: sale order formuna (draft + confirmed, satış
gruplarına) onaylı buton. Wizard tüm ürün satırları için önizleme gösterir;
onaylanınca (a) `product.template.list_price` kur çevrimiyle güncellenir,
(b) SO pricelist'ine ürün bazlı SABİT fiyat kuralı yazılır.

## fields_get kanıtı (staging test-matia, 2026-12-18 — koordinatörden)

- sale.order: state, pricelist_id, currency_id, order_line, date_order, company_id mevcut
- sale.order.line: product_id, price_unit, discount, product_uom_id, is_downpayment,
  display_type, product_template_id mevcut
- product.template.list_price Float stored=True; currency_id compute readonly
- product.product.list_price store=False compute (YAZMA, template'e yazılır)
- product.pricelist.item: pricelist_id, applied_on, product_tmpl_id, product_id,
  compute_price, fixed_price, min_quantity, date_start/end mevcut
- View kalıbı doğrulanmış (repo içi kanıt): `sale.view_order_form`
  (matiamobility_inventory `view_order_form_line_import`),
  `sales_team.group_sale_salesman` (matiamobility_inventory access satırı).

## Tasarım

- Modül: `matiamobility_sale`, 19.0.1.0.0, category Matia, depends `sale_management`
  (sale.view_order_form sale modülünden gelir, sale_management ona bağımlı).
- Buton: `views/sale_order_views.xml`, `sale.view_order_form` header'a,
  `groups="sales_team.group_sale_salesman"`,
  `invisible="state not in ('draft', 'sale')"`, type=object
  `action_open_so_price_apply_wizard` (sale.order extension).
- Wizard: `matiamobility.sale.so.price.wizard` (TransientModel) +
  `matiamobility.sale.so.price.wizard.line`. `default_get` SO'nun her ürün
  satırı için önizleme satırı doldurur; atlanan satırlar: product_id boş,
  display_type dolu (section/note), is_downpayment.
- Satır değerleri:
  - `effective_price`: SO para biriminde ürün UoM'unda net birim fiyat =
    price_unit x (1 - discount/100); satır UoM'u farklıysa
    `line.product_uom_id._compute_price(v, product.uom_id)`.
  - `target_price` (template'e yazılacak baz, template para biriminde):
    `_convert(effective, so_currency -> template_currency)` - (variant
    list_price - template list_price) attribute farkı.
  - `pricelist_price` (pricelist para biriminde, pricelist varsa):
    `_convert(effective, so_currency -> pricelist.currency_id)`.
    Attribute farkı düşülmez: kural template bazlıdır.
- Çakışma: aynı template için birden çok satırda farklı `target_price` veya
  `pricelist_price` gelirse apply öncesi UserError (çakışanlar listelenir),
  hiçbir şey yazılmaz. Float karşılaştırması ilgili para biriminin
  `currency.round()` değeriyle yapılır.
- Uygulama (wizard `action_apply`):
  - state draft/sale değilse UserError; kullanıcı satış grubunda değilse
    AccessError.
  - Her template bir kez: `sudo().write({'list_price': target})`.
  - Pricelist varsa template bazlı tarihsiz kural ara
    (applied_on='1_product', min_quantity=0, date_start/end boş):
    yoksa create (compute_price='fixed'), varsa write fixed_price +
    compute_price='fixed'. Pricelist yoksa adım atlanır, mesajda belirtilir.
  - SO chatter'ına plain-text özet message_post (kullanıcı user_id ile).
- Yetki gerekçesi (sudo): satış kullanıcısına ürün/pricelist master write
  verilmez; sudo kapsamı SO satırlarındaki template/pricelist ile sınırlı,
  wizard önizleme+onay ve chatter audit'i var. Buton + metot grup kontrolüyle
  salesman ile sınırlı.

## i18n

Kaynak metinler EN; `i18n/tr.po` TR karşılıkları, `#:` occurrence gerçek
kayıtlara işaret eder (kalıp: patterns `model:ir.model.fields,...` / 
`code:addons/<modül>/...`). Kapı: `python scripts/lint_i18n.py --strict`.

## Testler (TransactionCase, @tagged standard/at_install)

(a) aynı para birimi: list_price + pricelist kuralı create
(b) kur çevirmeli: USD SO -> TRY template (kur testte sabitlenir)
(c) mevcut kural varken fixed_price güncelleme
(d) çakışan iki farklı fiyat -> UserError + hiç yazma yok
(e) pricelist'siz SO -> satış fiyatı yazılır, kural yok
(f) discount'lu satırda etkili fiyat
(g) draft/sale dışı durumda ret
(h) çok varyantta attribute farkı düşülür (ekstra, davranış sabitleme)

## CI

`.github/workflows/odoo19-tests.yml` test job: `-i` listesine
`matiamobility_sale`, `--test-tags` listesine `/matiamobility_sale`.

## Riskler

- `_convert` formülü (result = amount * to.rate / from.rate) ve rate gün/para
  birimi varsayımları CI testiyle doğrulanacak; Windows'ta Odoo runtime yok.
- sudo write: grup kontrolü + sınırlı kapsam + chatter audit ile dengelenir.
- Transient wizard satırları stored alan değildir; deploy-penceresi riski yok.
