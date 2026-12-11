# pp-04: fatura kesinleşince fiyat düzeltme (standart yol)

Tarih: 2026-11-26 | Bilet: `.opencode/backlog/pp-04-fatura-duzeltme-akis.md`
Kapsam: YALNIZ `matiamobility_purchase` + TR şirketi (kod US'de bloklar);
prod/staging write YOK.

## Alan doğrulaması (canlı `fields_get`, 2026-11-26, prod salt-okunur)

- `stock.landed.cost`: `target_model` required [picking, manufacturing];
  `picking_ids` M2M, `vendor_bill_id` M2O account.move, `date` required,
  `account_journal_id` required, `cost_lines` O2M → `stock.landed.cost.lines`.
- `stock.landed.cost.lines`: `product_id` required (product.product),
  `price_unit` required (Cost), `split_method` required
  [equal, by_quantity, by_current_cost_price, by_weight, by_volume],
  `account_id` optional.
- `product.template`: `landed_cost_ok` bool, `type` [consu, service, combo],
  `is_storable` bool.
- `account.move.line`: `purchase_line_id`, `quantity`, `balance`,
  `price_unit`, `discount`, `is_downpayment`, `product_uom_id`,
  `amount_currency` — hepsi mevcut.
- `account.move`: `state` [draft, posted, cancel], `move_type`
  [in_invoice, in_refund, ...], `invoice_date`, `date`, `currency_id`.
- `stock.move`: `purchase_line_id`, `picking_id`, `state`, `date`,
  `origin_returned_move_id`, `remaining_qty`/`remaining_value` (non-stored),
  `price_unit`, `value`, `quantity`.
- `purchase.order.line`: `price_unit`, `product_qty`, `product_uom_id`,
  `qty_invoiced`, `qty_received`.
- Şirket 1 = TR (TRY), şirket 2 = US (USD). `712%` hesap YOK (prod, 2026-11-26).
- OCA `purchase_stock_price_unit_sync` prod'da YOK (bind teklifi ayrı bölüm).

## Tasarım (pp-05 ile çakışmaz)

- Köprü (MANUEL buton, oto yok): `action_sync_prices_from_bills` posted
  faturalardan gerçek birim fiyatı hesaplar, PO satırına yazar. OCA modülü
  (kurulunca) done hareketleri senkronlar. Tahmini taraf = DONMUŞ BAZ:
  yazımdan ÖNCE okunan done receipt `price_unit` ağırlıklı ortalaması
  (`move.value` kullanılmaz, pp-01 kararı).
- Gerçek taraf = Σ `balance` / Σ `quantity` (stok UoM'üne çevrilmiş;
  avans satırları hariç; `purchase_line_id` boşsa uyar+dur; miktarsız
  `in_refund` satırı tutara girer, paydaya girmez).
- Receipt LC: `action_create_receipt_price_landed_cost` havuz
  `d × min(net alınan, net faturalı)` ile TASLAK LC + `compute_landed_cost`
  (önizleme); Validate kullanıcıda. `remaining==0` satır atlanır.
  By_quantity; satılmış/tüketilmiş pay için ayrı yevmiye YOK.
- PPV hesabı: `712%` + expense-tipi + `deprecated=False`, şirket içinde;
  yoksa UserError (DUR — hesap planı değişikliği bu bilette YOK).
- Journal: şirketin `Inventory Valuation` (STJ) jurnali; yoksa UserError.
- PPV hizmet ürünü: `data/purchase_ppv_data.xml` (type service,
  `landed_cost_ok`, purchase/sale kapalı). Hesap ürüne DEĞİL cost line'a
  (runtime çözünürlük).
- İdempotens: ikinci çalış yeni delta yoksa bilgi mesajı; aynı
  PO+fatura+picking üçlüsünde iptal-dışı LC varsa blok.
- US şirket: iki aksiyon da UserError (TR-dışı kapsam dışı).

## Kabul

- Normal zincir + fason zincir (RES/SBC/MO'ya dokunulmaz) testleri yeşil.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz,
  `lint_error_log` temiz.

## Düzeltme turu (2026-11-26, review 4 BLOCKING + 4 küçük)

- B1: iade işareti `move_type`'a göre normalize (`in_refund` → -1,
  `abs` ile; gerçek UI girdisi pozitif miktar + negatif bakiye).
- B2: LC guard'ı (gross pickings + latest bill) çiftine daraltıldı;
  ikinci fatura satırı yeniden açar. Header `vendor_bill_id` tercihen
  latest `in_invoice` (domain uyumu).
- B3: negatif havuz serbest (çekirdek ters kayıt destekler); blok yok.
- B4: `depends` += `stock_landed_costs`.
- P1: guard default-deny (`!= TR`); fixture TR ülkeli.
- P2: teslimatsız koşu "receipt" mesajıyla çıkar (PO yazılmaz, belge yok).
- P3: PO yazımı order kuruna `_convert` ile döner (çekirdek `_convert`
  imzası 19.0 kaynak-kanıtlı); yabancı-para PO akışı gerçektir (ithalat).
- P4: iade picking'leri LC hedefinde YOK — çekirdek `compute_landed_cost`
  hedefteki TÜM done harekete dağıtır (`_get_targeted_move_ids` +
  `get_valuation_lines` filtrelerinde iade istisnası yok), iade dahil
  edilse havuz seyrelirdi; iade zaten havuzda netlenir.
- OCA-etkisi düzeltmesi (FINAL staging, OCA-bağlı E2E): LC havuzu
  yazım SONRASI re-read ile `est x kalan + eligible brüt - güncel
  değerler - bekleyen taslaklar` olarak hesaplanır; senkron/validate
  ile değere girmiş kısım tekrar book edilmez (test_19).
- Kısır-döngü düzeltmesi (OCA-bağlı first-run): PO gerçekten yazıldıysa
  ve kalan ihtiyaç sıfırsa hata yerine success dönülür (rollback yok,
  PO senkronu korunur); est_post re-read sayesinde OCA'lı kısmi
  faturada hayalet LC çıkmaz (test_20/test_21).
- FINAL-2 düzeltmesi (staging, 13 test): `current` artık
  `remaining_value` DEĞİL, kalana oranlı stored `move.value` okur —
  cünkü fatura-post `standard_price`'i (dolayısıyla
  `remaining_value`'yi) otomatik günceller ve eski okuma faturalanan
  farkı sıfırlıyordu. Dönüş tipi kararlı: LC→LC dict, LC'siz→PO dict
  (bool dönüş KALDIRILDI; test_20 dict bekler).
- FINAL-3/4 doğrulaması (canlı çekirdek + staging log çaprazı):
  FINAL-4'teki 13 fail, pre-round-13 kodun (`remaining_value`-bazlı
  `current`) birebir imzasıdır (test_07'de −80, test_21'de −400,
  test_05/08/12/15-19'da LC'siz bool/dict); mevcut ağaçtaki
  value-bazlı `current` + dict-only dönüş ile 22 testin tamamı
  el-iziyle kapanıyor (CI koşusu orchestrator'da).
- TUR-19 kök-nedeni (çekirdek-kanıtlı, FINAL-7/8 imzası): value-bazlı
  `current` OCA'sız ortamda da SIFIRLANIR. Bill-post
  (`stock_account/.../account_move.py:42` → `_set_value`) ve PO-write
  (`purchase_stock/.../purchase_order_line.py:122` valuation_trigger)
  done hareketleri faturadan yeniden değerler; post-write okuma her
  zaman gerçeği bulur, `need` tam-faturalıda 0'a, kısmi-faturalıda
  negatife düşer (0.0 / eksik-LC / −80 / −400 — FINAL-7/8 ile birebir).
  TUR-15/18 pinleri de bu yüzden tabloyu kıpırdatmadı (bill-post
  pin'i ezer). Çözüm: havuz DONMUŞ bazdan hesaplanır (FINAL-5
  semantiği: `(real−est) x min(alınan,faturalı) − booked(non-cancel)
  − manual`), değerler HİÇ okunmaz; izlenen manuel düzeltme
  (`product.value` kaydı, `value_manual`/Adjust Valuation) uygulanan
  havuz sayılır (test_19/20/21 kurulumları izlenen kayda çevrildi;
  çıplak `value` yazımı çekirdekçe silinir, teste yaramaz). PO-write
  sonrası `est` re-read SADECE OCA-korumasıdır (CI'da no-op): estimate
  yüzdüyse satır atlanır (çift-sayım yok).
