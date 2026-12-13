# Fiyatsız mal kabul kilidini kaldırma + faturada kesinleşen maliyet — ürün yönü ve plan

Tarih: 2026-11-25 | Kaynak: kullanıcı talebi (TR) + web araştırması + canlı ölçüm
Durum: taslak plan (orchestrator uygulamaz; onaylı biletler `.opencode/backlog/` altında)

## 1. İhtiyaç (need)

- Satınalmada fiyatlar ürün tesliminden sonra, faturayla geliyor.
- Ekip fiyatı bilmeden mal kabulü yapmamaya çalışıyor → mal kabul bekliyor → RES (fasona gönderim) + SBC akışı ve iç MO üretimleri zincirleme duruyor.
- İstek: PO rahatça onaylansın, ürün gelince mal kabul direkt onaylansın, RES/MO/SBC harcamaları yürüsün; fiyat faturayla kesinleşince PO fiyatları güncellenince ürün maliyeti + üst ürün maliyetleri sorunsuz güncellensin.

Canlı ölçüm (2026-11-25, salt-okunur, prod `matia`):
- `product.category`: Finished Goods / Semi-Finished / Raw-Commodity / Raw-Critical / Spare Parts = `average` + `periodic`; şirket varsayılanı `standard` + `periodic`.
- Kurulu: `stock_account`, `stock_landed_costs`, `purchase_stock`, `mrp_account`, `account` (hepsi `installed`).
- Yani ana stok AVCO + periyodik değerlemede; kapanış `action_close_stock_valuation` ile. Bu, aşağıdaki standart-davranış analizini doğrudan etkiler.

## 2. Standart Odoo 19 gerçeği (araştırma özeti, kanıtlı)

- Mal kabul, PO fiyatıyla değerlenir (tahmini fiyat). Fatura farklı gelirse Odoo geçmişi yeniden yazmaz:
  - AVCO’da elde kalan kısım stok değerine düzelir, tüketilmiş/satılmış kısım gider/COGS’e gider (forumda Zehntech/Odo Bridge anlatımı; AVCO’da Price Difference hesabı devreye girmez, Standard’da girer).
  - 19.0’da katman (`valuation layer`) yok; değer hareketlerde (`value`), periyodikte kapanış girişiyle muhasebeleşir (`inventory-valuation.md` tarifi).
- Kapatılmış MO’nun maliyet analizi, bileşen fiyatı sonradan düzelince OTOMATİK güncellenmez (forum: ya manuel yevmiye, ya MO iptal/yeniden, ya MO’ya Landed Cost). Yani "PO fiyatı güncellenince üst ürün maliyeti sorunsuz güncellensin" standartta YOK.
- Standart sermayeleştirme yolu Landed Costs’tur: fatura → Create Landed Costs → transfer/MO hedefli, Compute → Validate. Yalnız AVCO/FIFO ürünlerde (19.0; 20.0’da standard da), yalnız elde kalana; satılmış/tüketilmiş COGS’e gider. Makbuz sonrası erken validate gerekir.
- OCA 19.0 durumu (2026-11-25, dal kontrolü):
  - VAR: `purchase_stock_price_unit_sync` (19.0.1.0.0, bitmiş hareketin maliyetini PO satırıyla senkronlar; `product_cost_price_avco_sync` ile kullanılabilir der).
  - YOK (18.0’da vardı, 19.0’da dalda yok): `purchase_stock_cost_update` (PO’dan Fix valuation), `product_cost_price_avco_sync` (katmanı baştan doğruymuş gibi yaz + aradaki çıkışları yeniden fiyatla — istenen derin düzeltmeye en yakın), `stock_move_purchase_price_update`.
  - VAR ama farklı iş: `purchase_landed_cost` (alternatif dağıtım; roadmap’te "Upgrade cost price ... " yapılmamış), `stock_landed_costs_purchase_auto` (PO onayında otomatik landed cost taslağı).
  - Viindoo `to_purchase_landed_cost`: OPL-1 + 17/18.0, lisans/politika dışı (temiz-kal’a aykırı).
- Sonuç: 19.0 CE’de hazır, derin geriye-dönük (tüketilmiş + üretilmiş ebeveyn dahil) çözüm YOK. Standart + 1 OCA senkronu kısmi çözer; tam istek özel geliştirme ister ve muhasebe riski taşır.

## 3. Önerilen yön (varsayım değil, kullanıcı tercihiyle)

Kullanıcı tercihleri (2026-11-25):
- PO fiyatı: "fark etmez, en uygunu; tahmini fiyat tercihim, 0 gerekiyorsa ayrı field’a tahmini gireriz — sen öner" → Tahmini fiyat ana yol, 0 toleranslı.
- Düzeltme derinliği: Stok + üst ürün dahil (derin).
- OCA: önce tara/uyarla, sonra özel.
- Kapsam: hepsi tek seferde (normal + RES/SBC + iç MO).

Buna göre iki kademeli çözüm:

**Kademe A (standart, güvenli, önce):** Tahmini fiyatla PO onayla → mal kabul bloklanmasın → RES/MO yürüsün → fatura → PO/fatura fiyat eşitlemesi + Landed Cost ile elde kalan stoğu düzelt. Tüketilmiş kısım COGS/gidere gider (denetlenebilir, muhasebeciyle mutabık).
**Kademe B (derin, riskli, muhasebe onaylı):** Kademe A sonrası kalan fark için (tüketilmiş bileşen + üretilmiş üst ürün + fason dönüş) geriye-dönük düzeltme — yöntem §7'de kesinleşti: yerleşik LC mekanizmalarını orkestre eden "Fiyatı İşle" butonu (değerlemeyi yeniden yazma yok). Muhasebe kaydını etkiler → F1 kuralı gereği diğer-model teyidi ALINDI (8 tur); muhasebeci onayı ALINDI (Metin-1 Evet + Ek sorular iletildi, hesap adı bekleniyor). Performans/audit yükü bounded research ile ölçülmeden yazılmaz.

Challenge notu: "PO güncellenince her şey sorunsuz güncellensin" muhasebede sorunsuz değildir (kapanmış dönem, satılmış mal, fason iade, kur farkı, negatif stok). Bu yüzden Kademe B ayrı bilet + ayrı onay; Kademe A tek başına zinciri çözer (operasyon durmaz), maliyetin tamamını değil elde kalanı düzeltir.

## 4. Kapsam

İçinde:
- Normal PO → mal kabul (tahmini fiyat toleranslı, 0 engelsiz).
- RES/SBC fason zinciri (bileşen gönderimi + fason hizmet bedeli) + iç MO tüketimi/üretimi.
- Fatura sonrası fiyat kesinleştirme akışı (PO satırı ↔ fatura senkronu + landed cost destekli).
- OCA 19.0 taraması (`thirdparty.md` prosedürü: boş dal, lisans, depends).
- Kapsam (2026-11-25 kararı): yalnız TR şirketi (company 1, TRY, anglo=false); US bu sistemin dışında.

Dışında (ayrı karar):
- Muhasebe hesap planı değişikliği, kur farkı otomasyonu, dönem kapatma revizyonu.
- Fiyat tahmini için tedarikçi portalı / EDI / otomatik fiyat çekme.
- Satış tarafı fiyat güncellemesi.

## 5. Gözlenebilir başarı ölçütleri

- Fiyatsız/tahminli PO onaylanabiliyor ve mal kabul fiyat yok diye bloklanmıyor (TR/EN).
- Mal kabul sonrası RES ve iç MO aynı gün açılabiliyor (bekleme yok).
- Fatura gelince gerçek fiyat girilebiliyor; elde kalan stok değeri düzeliyor (envanter değer raporu + kapanış girişiyle mutabık).
- Kademe B (onaylanırsa): tüketilmiş bileşenin üst ürün maliyetine yansıması staging’de 1 PO + 1 MO + 1 RES zincirinde sayı-değil-değer kanıtıyla gösteriliyor (spot + negatif durum dahil).
- Stok hareketi prod’da test edilmiyor; tüm kanıt staging’de. 15’e yazma yok.

## 6. Riskler ve açık kararlar

- Periyodik değerlemede fatura-fiyat farkının kapanışa etkisi netleşti (pp-02: muhasebeci onayı + diğer-model 8 tur teyidi; kalan: PPV hesap adı).
- Derin düzeltme kapanmış dönem/satılmış malda geçmişi değiştirir → audit izi + yetki + performans bounded olmalı.
- OCA 19.0’da istenen modüller yok; port maliyeti vs özel yazım Ticket pp-01’de ölçülecek.

## 7. Ek maliyetin B ve C'ye yansıtılması — karar (2026-11-25, kullanıcı yöntem seçimini delege etti)

- Soru: A fiyatı kesinleşince fark B'ye (ve C'ye) landed cost gibi eklenebilir mi, otomatik ya da "Fiyatı işle" butonuyla?
- Cevap: Evet — B'ye uygulanabilir; mekanizma MO hedefli landed cost'tur (kanıt: `stock.landed.cost.target_model ∈ {picking, manufacturing}`, `mrp_production_ids`, `mrp_landed_costs` prod'da `installed`).
- Karar: PO'da manuel tek buton ("Fiyatı işle", fason dahil) yerleşik mekanizmaları orkestre eden özel çözüm. Gerekçe: 19.0'da hazır derin çözüm yok (18.0 `product_cost_price_avco_sync` dalda yok; 19.0 katmansız `value` mimarisi portu yeniden yazım demek), OCA `purchase_stock_price_unit_sync` yalnız receipt senkronlar; değerlemeyi yeniden yazmak yerine denetlenebilir/geri alınabilir landed cost belgeleri kullanılır.
- Sayısal kural (oransal, lot yok — ham malzemelerde lot genelde olmuyor): birim fark d = gerçek − tahmini. Toplam havuz = d × net alınan (iade düşülmüş; kısmi faturada yalnız faturalı miktar; çok faturada ağırlıklı ortalama P_gerçek = Σ(net fatura TRY) / Σ(stok UoM miktarı); avans satırları hariç; UoM çevrimi `_compute_price/_compute_quantity` ile; `purchase_line_id` boş satırda dur; miktarsız fiyat-farkı `in_refund` satırının TUTARI paya dahil edilir, MİKTARI paydadan dışlanır (uzman C4 netleştirmesi, 2026-11-26; birim fiyat sapmasını önler); `purchase_line_id` boşsa uyar+dur, paydayı şişirmez). Havuz BÖLÜNMEZ: receipt-hedefli LC'ye TAM havuz girilir (`by_quantity`) — standart LC hareketin tüm miktarına bölüp yalnız kalan oranınca (`remaining_qty/move.quantity`) kalan değere işlediği için tüketilen pay kaybolmaz, MO LC'leriyle tamamlanır. B birim ekstrası = MO'ya düşen fark / üretilen B. C seviyesi: C'nin tükettiği her B birimi, taşıdığı ekstrayı (B fungible → ağırlıklı ortalama) C'ye taşır; cap A>B>C (D kapsam dışı) + `visited_mo_ids` döngü koruması; by-product varsa `cost_share` ile paylaşılır.
- Kullanıcı örneğiyle doğrulama: A 10 @100 → gerçek 200 (d=100). Receipt LC'ye TAM 1.000 girilir; Odoo bunun 900'ünü kalan 9 A'nın değerine işler (kalan oranı), 100'lük tüketim payı MO LC ile B'ye (+100) taşınır; C 2 B kullandıysa C'ye +200. Toplam 1.000 korunur (kritik oran davranışı staging'de doğrulanacak).
- Sınır (standart, değişmez; diğer-model teyitli 2026-11-25): landed cost yalnız elde kalana değer işler; satılmış/tüketilmiş pay için AYRI yevmiye YOK — `anglo=false + periodic` altında fatura tutarın tamamı zaten gidere yazıldığı için bu pay kapanış dışında doğal olarak gelir tablosunda kalır (ayrı kayıt = mükerrer gider). Geçmiş COGS yeniden yazılmaz. B'nin satılmış kısmı C'ye yürümez.
- Buton (taslak davranış): fark hesapla → receipt + MO (B) + MO (C) taslak landed cost'ları (fason M ayrı cost line) → Compute önizleme → tek Onayla ile sırayla validate (receipt→B→C, tek transaction — 7. tur; ayrı muhasebe onayı yok, önizleme+onay aynı kullanıcıda) → PO/fatura/MO linkleri chatter'da; idempotent (ikinci basış yalnız yeni deltayı işler); iptal/geri alma pp-01'de doğrulanacak.
- Hesap yöntemi: watermark YOK, ayrı registry modeli YOK — recompute-and-topup: her çalışta ilgili receipt'ten ileriye sınırlı yürüyüş (Q_önceki + early-exit), LC'lerin kendi linklerinden (`vendor_bill_id` + hedefler + yapısal `description` etiketi: kaynak PO/move) uygulanmışı düş, farkı yaz (pozitif/negatif ters) + `FOR UPDATE` kilidi. `stock.landed.cost.description` alani mevcut (prod `fields_get`: `{type: text, store: true}` — 2026-11-27 kanitli; etiket mekanizmasinin zemini). İptal/unbuild/iade-sonrası hallerine dayanıklı kılar.
- Terminoloji notu (2026-11-27, review uzlastirmasi): "fatura sonrasi `move.value` siser" (pp-01) ifadesindeki `value`, `remaining_value`'yu kastediyor olabilir ya da pp-01 olcumu OCA'li ortamdaydi; `stock.move.value` stored alani fatura-post'ta kipirdamaz (tur-13 onculu). `current` okumasi stored `value` uzerindendir.
- Yalnız done tüketimler işlenir; açık MO'lar kapanışta güncel değeri otomatik alır (tüketim produce/kapanışta değerlenir, pp-01'de doğrulanacak) — buton onları işlemez, bilgi amaçlı listeler. Kapanış kancası gerekmez (2026-11-25 kullanıcı bulgusu).

## 8. Açık analizi (2026-11-25, stres testi)

Yöntem: biletler + negatif-stok kodu (taşeron/sayım muafiyetleri) + canlı para birimleri (TRY/USD/EUR aktif) + forum/çekirdek kanıtları.

### Kritik (tasarıma girdi)
1. Çıkış sınıflandırması: "tüketilen" tek tip değil — MO tüketimi→B; satış/teslimat→COGS; hurda→fire gideri; satıcı iadesi→havuz küçültme; sayım farkı→kapsam dışı (kalan Odoo hesabına göre); iç transfer/NCR segregasyon→yer değiştirme (iç konumsa kalan). FIFO yürüyüşü tipe göre dağıtır.
2. Kısmi fatura: yalnız faturalanan miktar işlenir (satır eşleşmesi), kalan bekler; re-run. Avans/depozito final değildir.
3. Çoklu PO/receipt: aynı A'dan üst üste alımlar → FIFO katmanları; buton bir PO'yu işlerken eski receipt katmanlarını da okur.
4. Fason tüketim olayı: RES gönderimi değil, taşeron MO (SBC) bitimidir.
5. İade: buton öncesi→havuz küçülür; buton sonrası→iade hareketi + iade faturası `recompute-and-topup` havuzuna girer, YALNIZ net negatif delta kadar ters LC (uzman toplu-tur A7 düzeltmesi, 2026-11-26; eski "koşulsuz otomatik ters kayıt" hükmü değişti). Standartta done LC iptali yok (19.0 `button_cancel` reddeder); ücretli Cancel modülü politika dışı.
6. Döviz (karar 2026-11-25): maliyete giren = fatura tutarı (fatura kuru) − tahmini tutar (kabul kuru); ödeme kuru oynaklığı finansal kur farkıdır. Fatura-satırı para birimi (vendor pricelist) + üç kur pp-02'de muhasebeciyle teyit.
7. Odoo 20 notu: 20'de satılmış mala COGS replay var; 19'da YOK — cascade tasarımının gerekçesi.
8. Receipt LC tutarı (diğer-model kritik düzeltme, 2026-11-25): receipt-hedefli LC'ye `d × elde_kalan` DEĞİL tam havuz (`d × net_alınan`) girilir; Odoo kalan oranınca işler, tüketilen pay MO LC'leriyle tamamlanır (staging'de doğrulanacak).
9. Sanal FIFO kuyruğu: yalnız eski stok değil, ilgili PO receipt'inden SONRA gelen receipt'ler de kuyruğa girer; tüm `in` + çıkışlar kronolojik işletilir, ilgili receipt'in kalanı bulunur.
10. Sayım eksiği: kuyruktan normal çıkış gibi düşer ama payı MO'lara dağıtılmaz (dönem farkı olarak kalır). NCR: yalnız `usage=='internal'` lokasyonlar stoktur.
11. Fatura satır kuralları: avans (`is_downpayment`) + storable-olmayan satırlar hariç; UoM çevrimi `product_uom_id._compute_price/_compute_quantity` ile; vergide indirilemeyen (`include_base_amount`) kalemler maliyete; `purchase_line_id` boşsa uyar+dur; miktarsız fiyat-farkı `in_refund` satırı paydayı şişirmez.
12. Döngü koruması: `visited_mo_ids` + derinlik ≤ 2. Kilit: `fiscalyear_lock_date` (+`tax_lock_date`) + `hard_lock_date`/`purchase_lock_date` (staging `fields_get` ile mevcut teyitli 2026-11-25; önceki "YOK" notu çürütüldü) kodda açıkça kontrol edilir.
13. 7. tur: iç-içe transfer yürüyüş dışı; ÖTV/indirilemeyen maliyete dahil, KDV tevkifatı hariç; PPV-dışı LC'ler recompute dışı; kilit kapsamı dar (PO/receipt + etkilenen ürünler, ID sırası); tek Onayla sıralı validate; lot kuralı geneli (her seviyede).
14. 8. tur + muhasebe-çaprazı (2026-11-25): PPV hesabı EXPENSE (710/712; 150 AKTİF altına YASAK — perpetual'da stok kendi kendini sıfırlar); tevkifat istisnası (indirilemeyen KDV maliyete); kilit metot imzası `_get_user_fiscal_lock_date(journal, ignore_exceptions=False)` → tarih/`date.min`; tek transaction = ara hatada TAM rollback (re-run temiz baştan); sığmayan kısım COGS-azaltıcı etki olarak P&L'de kalır.
13. Registry model YOK (6. tur): ayrı tablo açılmadan LC sorgulanır; kaynak PO/move için yapısal `description` etiketi + eşzamanlılıkta `FOR UPDATE` kilidi.
14. Sıfır-altı: katı blok yerine sığanı uygula + uyar (6. tur: kapanışta doğal COGS); phantom için özel kod YOK (explode genel yürüyüşte çözülür).

### Doğrulama bekleyen (pp-01)
- MO-hedefli LC'de elde-kalan-dışı pay + periyodik kapanış etkisi; tek belgede çok MO; NCR konumu sayımı; by-product paylaşımı; tamir-parça tüketimi (öneri: kapsam dışı→gidere); açık-MO tüketim zamanlaması; çok MO'lu üründe performans.

### Operasyonel (pp-02/pp-05/pp-06)
- Vergi tabanı önerisi: vergi hariç birim fiyat (iskonto dahil); kredi notu (in_refund) negatif delta; kapalı dönem validate engeli + mesaj; yetki: ayrı muhasebe onayı YOK (2026-11-25 kararı); aynı PO'da çift taslak kilidi (LC linkleri + `description` etiketi + `FOR UPDATE` — ayrı registry YOK).
- Kesim kuralı (2026-11-25 sorusu): bu PO'nun malı öncesi etkilenmez. Teknik kesim PO onayı değil mal kabul (receipt done) tarihidir — olmayan mal tüketilemez, iç lokasyonlarda negatif stok bloğu da bunu zorlar (fason lokasyon muaf, pp-01'de bakılacak). Önceki MO'lar ve önceki A/B/C stokları dokunulmaz; havuz ve tarih receipt başınadır (kısmi kabuller ayrı, iadeler düşülmüş).
- Eski stok varsa (lot yok): FIFO tüketim varsayımı — tüketimler kronolojik yürünür, önce eski stok düşer, sonra bu receipt'in malı. Örnek: eski 20 + yeni 10, sonra 25 tüketim → 20'si eskiye, 5'i yeniye → yalnız 5 birimlik fark B'ye yürür. Buton T0..T1 arasını kapatır; sonrası için kalan A zaten düzelmiş olur, sonraki MO'lar otomatik doğru maliyeti alır.

## 9. Saha doğrulaması — kullanılacak alanlar ve hesaplar (2026-11-25, canlı prod salt-okunur)

### 9.1 Şirket/kategori zemini
- TR: TRY, `anglo_saxon_accounting=false`, `periodic`, varsayılan `standard`; `lc_journal_id` + `account_stock_journal_id` = Inventory Valuation (kurulu).
- US: USD, `anglo_saxon_accounting=true`, `periodic`.
- Kategoriler: Finished/Semi/Raw-*/Spare = `average` + `periodic`.
- Sonuç: kapsam yalnız TR şirketidir (2026-11-25 kararı); US bu sistemin dışında. Aşağıdaki zemin TR içindir; pp-02 yalnız TR için teyit eder. Kilit dayanağı: `fiscalyear_lock_date`/`tax_lock_date` mevcut.

### 9.2 Alan envanteri (canlı `fields_get` ile doğrulandı)
- Fatura↔PO eşleşmesi: YALNIZ satır-bazında `account.move.line.purchase_line_id` (`purchase_id` çoklu-PO'da güvenilmez; `purchase_line_id` boşsa uyar+dur, `invoice_origin` tahmini YOK) + `quantity` + `balance` (gerçek taraf; Odoo kur çevrimli) + `price_unit` (+`discount`, `tax_ids`); fatura `invoice_date`/`date` + `currency_id` + `invoice_currency_rate` + `state`/`payment_state` (posted şart); PO satırında `qty_invoiced`/`qty_to_invoice`/`qty_received` + `price_unit`/`technical_price_unit`/`price_unit_product_uom`; kur: `res.currency.rate(name, rate, inverse_company_rate)`. Tahmini taraf = İLK kabul birim maliyeti (`price_unit`, stok UoM'ünde) — `move.value` KULLANILMAZ (önceki LC/navlun içerir, recompute'u bozar).
- Mal kabul kesimi: `stock.picking.date_done` + `state` + `origin` + `return_ids`/`return_id`/`return_count`; hareket izi: `stock.move.move_orig_ids`/`move_dest_ids` + `origin_returned_move_id` + `picking_id` + `production_id`/`raw_material_production_id` + `state` + `date`.
- Değer okuma: `stock.move.value` (monetary; "değersizse 0") + `quantity` vs `product_uom_qty` (Demand); `product.product.avg_cost` + `total_value` + `standard_price` + `cost_method` + `uom_id` + `tracking` (ham örneklemede `none`+`lot_valuated=false`, canlı 8 şablon; yarı-mamulde `serial`+`lot_valuated=true` → C seviyesinde lot-bağı opsiyonu pp-01'de) + `lot_valuated`; kategori: `property_cost_method`/`property_valuation`/`property_stock_valuation_account_id`/`property_stock_journal`/`property_price_difference_account_id`.
- Birim disiplini: TÜM miktar matematiği stok UoM'ünde (`product.uom_id`); PO/fatura satır UoM'ü → stok UoM'ü `_compute_quantity` (HALF-UP), fiyat → `_compute_price`; `price_unit_product_uom` referans. Örnek: 3000mm alım + 100mm tüketim → havuz ve paylar mm bazında; 3m fatura vs mm stok çevrimi zorunlu; Ton→Kg gibi kategori-içi farklar dahil.
- LC belgesi: `stock.landed.cost(target_model ∈ picking/manufacturing, picking_ids, mrp_production_ids, vendor_bill_id, date, currency_id, account_journal_id, amount_total, state ∈ draft/done/cancel, cost_lines, valuation_adjustment_lines)`; satır: hizmet ürünü (`landed_cost_ok`) + `price_unit` + `split_method ∈ equal/by_quantity/by_current_cost_price/by_weight/by_volume` + `account_id`; düzeltme satırı: `move_id` + `product_id` + `quantity` + `former_cost` + `additional_landed_cost` + `final_cost`. LC `date` = fatura muhasebe tarihi (`account.move.date`, 5. tur teyitli).
- MO: `mrp.production(state, product_qty, qty_produced, move_raw_ids, move_finished_ids, move_byproduct_ids, origin, production_group_id, scrap_ids, unbuild_ids)`; `consumption ∈ flexible/warning/strict` esneklik ayarıdır (zamanlama değil).
- LC açma kuralı (kesinleşti, diğer-model 2026-11-25): LC başına tek MO + tek cost line; kuruş farkı en büyük paya; `remaining_qty==0` ise receipt LC atlanır (yalnız MO LC — 4. tur teyitli). Sıfır-altı koruması: ters kayıt ürünün `total_value` değerini sıfırın altına düşüremez (blok + mesaj). Metotlar: `compute_landed_cost()` + `button_validate()` (davranış pp-01'de kanıtlanır). Alanlar canlı teyitli: `remaining_qty`/`remaining_value`, `subcontractor_id` (MO), `is_subcontract` + `cost_share` (hareket), `mrp.bom.byproduct.cost_share` (şablon).
- Storable filtresi (canlı teyitli 2026-11-25): `product.is_storable` ("Track Inventory") kullanılacak; kategori kontrolü `property_cost_method` ile.
- Cost-line hesabı (çift teyitli 2026-11-25): PPV niyetli hizmet ürünü (`landed_cost_ok`) TDHP 710/712 altında `expense` / `expense_direct_cost` türünde fiyat-farkı hesabına bağlanır — 150 (AKTİF) altına AÇILMAZ (perpetual'a geçilirse LC bu hesabı alacaklandırıp stoku kendi kendine sıfırlar). Teknik kısıt yalnız `deprecated=False`. Hesap adı pp-02'de muhasebeciyle netleşir; yevmiye kesilmese de alan zorunlu + denetim izi.
- YOK — bilerek kullanılmayacak: `stock.move.unit_cost` (19.0'da alan yok; birim = `value`/`quantity` ile türetilir); satır-bazında Apply On (19.0'da hedef belge bazında); `extra_cost` (statik birim ek, fatura-linkli değil → bu tasarımda kullanılmaz).

### 9.3 Hesap formülleri
- d = gerçek birim − tahmini birim. Gerçek taraf = fatura satır `balance`'ı (KDV hariç + ÖTV/indirilemeyen dahil, tevkifat HARİÇ — istisna: KDV'nin kanunen indirilemediği hallerde (binek araç, KDV istisnalı işlem) tevkifatlı KDV de maliyete eklenir, 9. tur; iskonto dahil, Odoo kur çevrimli, stok UoM'üne çevrilmiş). Tahmini taraf = DONMUŞ BAZ: receipt `stock.move.price_unit` (canlı teyitli; şirket parası, stok UoM) — `move.value` kullanılmaz (önceki LC/navlun içerir, recompute'u bozar). Kayıt: ayrı model YOK (6. tur) — LC'lerin kendi linkleri (`vendor_bill_id` + hedefler + yapısal `description` etiketi: kaynak PO/move; baz birim + kur + net miktar etikette/izde); eşzamanlılıkta `FOR UPDATE` kilidi. Ödeme kuru oynaklığı finansal kur farkıdır. Yuvarlama (diğer-model, 2026-11-25): ara adımlarda `_compute_quantity(..., round=False)` (erken yuvarlama YOK); yalnızca nihai LC tutarında `currency.round()`; LC başına tek MO + tek cost line (split yuvarlaması baypas edilir); kalan kuruş farkı en büyük paya; çevrilemez UoM çifti → hata + dur. Çifte-sayım YOK (diğer-model teyitli): MO LC yalnız finished/byproduct düzeltir, hammaddelere dokunmaz.
- Havuz(receipt) = d × net alınan (iadeler düşülmüş; kısmi faturada yalnız faturalı miktar; çok faturada ağırlıklı ortalama; avans hariç; UoM stok birimine çevrilmiş; vergi hariç + indirilemeyen vergiler dahil).
- Receipt LC'ye TAM havuz girilir (`by_quantity`); Odoo kalan oranınca (`remaining_qty/move.quantity`) kalan değere işler. MO LC `by_quantity` (yan ürün varsa `by_current_cost_price` — `cost_share` ile birebir, ek pay hesabı YOK; `former_cost` toplamı sıfırsa `by_quantity` + uyarı — 6. tur); MO payı = d × FIFO-atfedilen tüketim; B birim ekstra = pay / üretilen; C payı = Σ(tüketilen B × o B'nin birim ekstrası, by-product varsa `cost_share` ile).
- FIFO yürüyüş (sınırlı, 6. tur: receipt anındaki `Q_önceki` tek sorgu + receipt tarihinden ileriye kronolojik; ilgili katman sıfırlanınca early-exit; `read_group` YOK), tipe göre: MO→B; satış/teslimat→COGS (ayrı yevmiye YOK); hurda→fire gideri; satıcı iadesi→ilgili receipt katmanından düşüm (`origin_returned_move_id`; ayrı negatif katman YOK — diğer-model teyitli); sayım eksiği→kuyruktan düş, dağıtma; iç-içe transferler yürüyüş DIŞI (değerleme sınırını geçmez, 7. tur); NCR(internal)→yer değiştirme. Sorgularda `active_test=False`; sızan `to_date`/`from_date` temizlenir.
- Korunum: receipt-gerçekleşen + ΣMO-LC + COGS/gider payları ± ters kayıtlar = havuz; her çalış bu eşitliği raporlar (özel sıfır-delta kuralı YOK — karar her zaman T0 recompute'unda, 5. tur; sıfır-altı: sığanı uygula + uyar, katı blok YOK — 6. tur; tek Onayla receipt→B→C sıralı validate, tek transaction — ara hata = TAM rollback, re-run en baştan temiz çalışır, 8. tur).

### 9.4 Senaryo → mekanizma haritası
- Kısmi kabul: receipt başına ayrı havuz+tarih. Kısmi fatura: yalnız faturalı miktar, kalan bekler (satır eşleşmesi `purchase_line_id`+`quantity`).
- İade: buton öncesi havuzu küçültür (ilgili receipt katmanından düşüm, `origin_returned_move_id`/`return_ids` ile netleştirme; ayrı negatif katman YOK); sonrası otomatik ters kayıt (negatif LC). Sıfır-delta özel kuralı YOK (5. tur).
- Çoklu receipt: FIFO katmanları (eski receipt önce). Fason: tüketim olayı SBC bitimidir (alan: `mrp.production.subcontractor_id`, hareket bayrağı `stock.move.is_subcontract` — ikisi de canlı teyitli); fason lokasyon `usage=internal` (canlı: TR loc 27 Subcontracting) → kalan sayımına DAHİLDİR, ek filtre gerekmez (diğer modeldeki `is_subcontracting_location` alanı YOK); resupply yine de tüketim değil yer değiştirmedir; M ayrı cost line.
- Açık MO: işlenmez, bilgi listesi (kapanışta otomatik güncel alır). Unbuild: ekstra gömülü B unbuild ile ayrılırsa ekstra geri dönmez (değerleme farkı/fire); unbuild gören üretimler kapsam dışı + uyarı listesi. By-product: `cost_share` ile paylaşılır (şablon `mrp.bom.byproduct.cost_share`, gerçekleşen `stock.move.cost_share` — ikisi de canlı teyitli). Rework/NCR: pp-01 ölçümüne göre ya oransal pay ya kapsam-dışı→gidere.
- Kapalı dönem: validate engeli + mesaj (kilit tarihleri). Çift taslak: `description` etiketiyle çakışma kontrolü + `FOR UPDATE` kilidi (ayrı registry YOK — 6. tur).
- Phantom BoM (5. tur teyitli): ara ürün stoklanmaz, bileşenler üst MO'nun `move_raw_ids`'ine açılır; ekstra doğrudan tüketen MO'ya işlenir (seviye atlanır). (6. tur: ÖZEL KOD YOK — explode genel yürüyüşte çözülür.)
- Fatura önce gelirse (receipt öncesi bill): havuz ≈ 0 çıkar; buton "işlenecek fark yok" bilgi mesajıyla çıkar, belge yaratmaz.
- Satış iadesi (müşteri C'yi iade eder): kapsam dışı — standart ortalama maliyetle döner, butonun işi yok.
- Lot kuralı (kesinleşti, diğer-model 4. tur): hammaddede lot yok (canlı teyitli, FIFO); lotlu B'de (`tracking`+`lot_valuated`) C seviyesinde `stock.move.line.lot_id` ile birebir lot bağı BİRİNCİL, lot bulunamazsa FIFO.
- Ön-koşullar (buton çalışmadan önce, diğer-model teyitli): TR şirketi (doğru şirket bağlamı `with_company`); kategori average/FIFO; storable ürün; fatura posted; `periodic`+`anglo=false` hâlâ aktif; kilit kontrolü `company._get_user_fiscal_lock_date(journal, ignore_exceptions=False)` (dönüş: tarih veya `date.min`; `self.env.user` bağlamı, `sudo()`suz — 8. tur) + `hard_lock_date`/`purchase_lock_date`/`tax_lock_date` (alanlar canlı teyitli); kilit YALNIZ ilgili PO/receipt hareketleri + etkilenen ürünlere, ID sırasıyla (7. tur); LC linklerinde işlenmemiş delta (ayrı registry YOK); negatif deltada sığanı uygula + uyar (katı blok YOK — 6. tur); LC tarihi = fatura `date`i; havuz `currency.is_zero` ise boş LC üretmeden bilgi mesajıyla çık. Eksikte uyar+dur.
- Birim senaryoları (staging kanıtı): mm (3000mm alım / 100mm tüketim), kg, adet, karma Ton→Kg (fatura UoM ≠ stok UoM); çevrim + kuruş-farkı kuralı teyidi.

### 9.5 Kalan ölçümler ve kararlar
- pp-01: MO-hedefli LC'de kalan-dışı pay + periyodik kapanış etkisi; tek-MO kuralı davranış kanıtı; TR şirketi odağı (US kapsam dışı); NCR/by-product/rework; açık-MO zamanlaması; performans.
- pp-02: şirket-bazlı muhasebeleşme + FX/vergi/dönem/kredi-notu + ters-kayıt onayı (diğer model teyidi). Yetki kararı verildi: ayrı muhasebe onayı YOK. Kalan: PPV hesap adı (muhasebeci) + staging kanıtları.
- pp-06: §9.4'teki her satır staging'de değer-kanıtlı (spot + negatif).

### 9.6 pp-01 kapanış (2026-11-25, orchestrator)
- Bind-vs-build: (a) `purchase_stock_price_unit_sync` 5. OCA modülü bağlanır + (b) özel "Fiyatı İşle" (§7 aynen). Port reddedildi (katman ölü). İcra pp-04'tedir.
- pp-03 alan kararı: tahmini fiyat `price_unit`'te taşınır, ayrı alan yok (0-fiyat confirm/validate bloksuz kanıtlı).
- Eski-stok: FIFO yürüyüş şart (basit kalan-oranı karışık tarihte çürütüldü → "ölç, tahmin etme").
- pp-05 tuzakları: `remaining_qty` search'te `>` desteklemez (client-side filtre); `purchase.order.line.product_uom` yok (`product_uom_id`); `product.product.detailed_type` yok (`type`+`is_storable`); tek-MO konvansiyon (çekirdek kısıt değil); kapanış girişi server-action 460 (koşulmadı); `hard_lock_date` MEVCUT (staging `fields_get`).
- Staging artıkları (`PP01-TEST`, `PP01E-`, 2 adet @0 kirlilik) sonraki koşularca bilinmeli.

### 9.7 Uzman toplu tur ALINDI (2026-11-26, 21 madde: 19 ONAY + 2 DÜZELT)

- A3 DÜZELT (ifade): "KDV hariç" tek başına B2 ile çelişir; plan §9.2/§9.3'teki tam kural geçerli (indirilemeyen KDV + ÖTV maliyete, indirilebilir KDV + tevkifat dışarıda; istisna: indirilemeyen KDV'de tevkifatlı KDV de maliyete). Plan metni zaten tam; kısa ifadelerde B2'ye atıf şart.
- A7 DÜZELT (davranış): koşulsuz otomatik ters LC YOK → iade hareketi + iade faturası recompute havuzuna girer, yalnız net negatif delta kadar ters LC (§8.5 güncellendi).
- B1 (PPV adı KAPANDI): standart TDHP 7/A'da **712 - Direkt İlk Madde ve Malzeme Fiyat Farkı** varsa doğrudan bu kod (veya `712.01`, `expense_direct_cost`); yoksa aynı isimle yeni alt hesap.
- B3: dışarıda kalan tutar bilançoya çekilmez, gelir tablosunda COGS-azaltıcı etki olarak kalır.
- A2 detayı: fatura↔ödeme kuru farkı finansal kur farkına (**646/656**).
- C1 (kod yolu KAPANDI): `button_validate()` → `_set_value()` → `_get_value_data()` → `_get_value_from_extra()` → `_get_landed_cost()`; formül ezberlenmez, recompute-and-topup aynen.
- C5 (tasarım kısıtı): ara `cr.commit()` YOK → tek transaction rollback; implementasyon yarıda commit YAPMAYACAK.
- C8: kapanış girişi farkı Stok Değerleme Hesabı ↔ Stok Değişim Hesabı (+ varsa üretim lokasyonu sınıflandırması) arasında yazar.
- C2/C3/C4/C6/C7 ONAY (tasarım aynen). C4 netleştirmesi §9.2'ye işlendi (tutar paya, miktar payda-dışı).
