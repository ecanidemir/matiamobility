# Derin Kapanış Denetimi — 4 Paralel Oturum Promptu

> Kullanım: her STREAM ayrı bir oturuma aynen yapıştırılır (ortak başlık
> dahil — her oturum kendi kendine yeterli olmalı). Tümü salt-okunur,
> birbirini beklemez. Raporlar `scratch/kapanis_derin_<STREAM>.md` dosyasına
> yazılır, kullanıcıya geri getirilir.

---

## ORTAK BAŞLIK (4 oturumda da en üste konur)

Sen `product-owner` modunda çalışan bir denetçisin. Proje:
`C:/work/20-projects/odoo/matiamobility` (Odoo 19 CE, CloudPepper).
Önce oku: `AGENTS.md`, `.agents/rules.md`, `.agents/memory/HOT.md`,
`docs/discovery.md` (tamamı), `docs/f2_setup_state.md`,
`plans/so_kapanis.md`, `plans/po_kapanis.md`, `plans/mo_kapanis.md`,
`plans/kapanis_dogrulama_prompt.md` (önceki tur + raporu:
`scratch/kapanis_dogrulama_rapor.md` varsa onu da oku — tekrar iş yapma).

Bağlantılar: 15 Odoo (`MATIA_*` User-env, XML-RPC, SALT-OKUNUR — kapanacak,
birdaha erişilemeyecek). 19 staging `test-matia.cloudpepper.site`
(`MATIAMOBILITY_ODOO_*`). **PROD YASAK** (`matia.cloudpepper.site`).
**WRITE YASAK** — tek istisna yok. Şifreleri asla yazdırma/loglama.
Şüpheli her alan adını `fields_get` ile doğrula (sürüme göre alanlar farklı:
19'da `tree/attrs/_sql_constraints/uom.category` YOK; 15'te `stock.lot` yok
(`stock.production.lot` var); 15 satır vergisi `tax_id`/`taxes_id`, 19'da
`tax_ids`; 19 ürün tipi consu/service/combo + ayrı `is_storable`; 15 `type`
product/consu/service; 19 pickingi `quantity`, 15 move.line `qty_done`;
19 MO'da `note` YOK (chatter var), 15 MO'da `lot_producing_id` VAR).

Yöntem: run başı sayımları rapora işle (15 canlı, oynar). Her bulgu kanıtlı
(örnek id/name + sayı). Türkçe rapor. Her başlık PASS/FAIL + şiddet:
BLOKÖR (prod geçişini durdurur) / NOT (izlenir). Sonunda hüküm GEÇER/GEÇMEZ.

---

## STREAM A — Ürün master derinliği → rapor: `scratch/kapanis_derin_A.md`

Önceki turlar ürün sayısını ve maliyet spot-check'i kapattı. Sen SATIR
DETAYINA in (şablon bazında, aktif+arşiv):

1. `product.template` alanları 15↔19: `list_price`, `standard_price`
   (şirket bazlı maliyet 19'da `ir.property`/company — E3PCM203 TR/US spot'unu
   genişlet: en yüksek 20 maliyetli ürünü iki tarafta karşılaştır),
   `weight`, `volume`, `barcode`, `description`/`description_purchase`
   (boş-dolu farkları), `sale_ok`/`purchase_ok` (M2 kuralı vs 15 gerçeği —
   bilinen 3 istisna hariç sapma var mı?), `tracking`, `is_storable`
   (1089 True / 68 False hedefi), `type`, `categ_id`, `uom_id`/`uom_po_id`.
2. `stock.warehouse.orderpoint` (min-maks kuralları): 15'te kaç tane, 19'da
   kaçı var? Eksikler listelensin (go-live sonrası tedarik durur!).
3. Tedarikçi satır detayı (`product.supplierinfo`): fiyat kademeleri
   (`min_qty`), geçerlilik tarihleri, teslim süresi — 1549 kaydın dağılımı
   + 10 örnekte birebirlik. Düşen 14 kaydın gerekçesi dosyada mı?
4. Fiyat listesi satır detayı (`product.pricelist.item`): 123 satırda
   `min_quantity`, tarih aralığı, formül vs sabit fiyat — 15 ile birebir mi?
5. Ürün görselleri/ekleri: 15'te `image_1920`/attachment'ı olan kaç ürün,
   19'da kaçında var? (Binary göçe dahil mi?)
6. Stok değerleme katmanları: 15'te `stock.valuation.layer` var mı, 19'da
   karşılığı ne? (Tasarım: sayımla açılış — doğrula ve yaz, sürpriz kalmasın.)
7. Negatif/sıfır kuantlar 15'te: sayımda sorun çıkaracak kayıt var mı
   (sayıma hazırlık notu)?

---

## STREAM B — Ortaklar + tedarik zinciri master → rapor: `scratch/kapanis_derin_B.md`

Önceki turlar 421 ortağı sayıyla kapattı. Sen İLİŞKİ DERİNLİĞİNE in:

1. Child contact'lar (`res.partner` parent_id'li): 15'te kaç, 19'da kaç?
   Eksik adres/ilgili kişi listelensin (teslimat adresi kaybolmasın!).
2. Banka hesapları (`res.partner.bank`): 15'teki kayıtlar 19'da var mı?
   (IBAN yok kararı — doğrula, istisna varsa yaz.)
3. Ortak bazında: `payment_term_id`, `property_product_pricelist`,
   `property_payment_term_id`, `property_supplier_payment_term_id`,
   vergi dairesi (`l10n.tr.tax.office` eşleşmesi 32/32 duruyor mu?),
   `user_id` (satınalmacı/satışçı ataması), `vat`, `country_id`/`city`,
   teslimat/fatura adresi ayrımı.
4. `account.payment.term` satır detayı: 14/70 gün + 2 split — 19'da
   `nb_days`/`percent`/`delay_type` mapping'i satır satır doğru mu?
5. Fiyat listesi atamaları: açık SO'lardaki liste 19'da müşteride de aynı mı?
6. Mükerrer/klon kartlar: M4 temizliğinden arta kalan çift var mı
   (ada göre grupla, 2+ aynı isimleri listele)?
7. Arşiv ortaklar (17): 15'teki karşılıkları da arşivli mi, yoksa canlı
   ortak mı arşivlenmiş (yanlış-arşiv riski)?

---

## STREAM C — Üretim master derinliği → rapor: `scratch/kapanis_derin_C.md`

Önceki turlar BOM sayısını ve WC sayısını kapattı. Sen SATIR/OPERASYON
DETAYINA in:

1. BOM satırları (`mrp.bom.line`): 1456 satırda ürün+adet+birim birebir mi?
   10 fason BOM'da satırın taşeronu (`subcontractor_ids` veya satır
   şirketi) 15 ile aynı mı? (M3M2MN10 özel kuralı duruyor mu?)
2. Operasyonlar (`mrp.routing.workcenter`): 148 op'da merkez/süre/mode
   (`time_cycle_manual`, batch) 15 (`time_cycle_manual`) ile aynı mı?
   Kullanıcının 2 özel op'u duruyor mu? Maliyet kuralı (Gerçek zaman +
   Hesaplanmış + son 3 İE) kayıtlara yansımış mı?
3. İş merkezleri (`mrp.workcenter`): 6 merkezde kapasite/verimlilik/maliyet
   (TR 750TL / SLC 30$), takvim + tz, `active` durumu 15 ile aynı mı?
4. Rotalar: üründeki `route_ids` (Buy/Manufacture/Resupply) 15 ile aynı mı?
   (Bilinen istisnalar: Cup holder/Foot Plates/Tray Manufacture'sız;
   M3M2MN10 çift rotalı.) `product_selectable` kapalı rota var mı?
5. Operasyonsuz 2 normal BOM (M2H1SN05, M2CHWN02) hâlâ operasyonsuz mu?
6. Açık MO bileşen bağları: 19'daki açık ÜE'lerin hamlesi BOM'dan türemiş
   mi, eksik/yanlış hammadde var mı? (Fason RES hamleleri dahil.)
7. Arşiv BOM kuralı: ürünü arşivli 17 BOM arşivli mi, canlıda arşivli
   ürünlü aktif BOM var mı?

---

## STREAM D — Sistem + kullanıcı + muhasebe-kenarı → rapor: `scratch/kapanis_derin_D.md`

1. Kullanıcılar (M1 — hiç yapılmadı!): 15'teki 8 aktif user'ın grupları,
   şirketleri, depoları ne? 19'da yalnız `admin` var — farkı tablo yap.
   (Taşıma İŞİ değil, envanteri çıkar; karar kullanıcıda.)
2. `ir.sequence` TAMAMI: 19'daki her sequence için max-kayıt vs
   `number_next` (SO/PO/MO/IN/OUT/RES/SBC dahil). Çakışma riski olanı
   BLOKÖR yaz (ör: next ≤ max).
3. Muhasebe kenarı (göç-dışı ama kilit gerekli): günlükler (journals) +
   kasa/banka hesapları 19'da açık mı? Mali yıl kilidi iki şirkette de
   01.01.2026 mı? `res.currency` kurları güncel mi (TCMB cron çalışıyor mu,
   son 3 gün USD/EUR var mı)? Kategori-hesap eşleşmeleri 10/10 duruyor mu?
4. Ekler envanteri: 15'te SO/PO/MO/ürün üzerindeki attachment sayıları vs
   19 (NCR 193 ek taşındı mı? Ürün çizimleri? SO ekleri?). Binary boşluğu
   listele.
5. Mail/cron: giden+gelen posta çalışıyor mu? Cron listesinde ölü/hiç
   çalışmamış kritik iş var mı? (TCMB hariç — o teyitli.)
6. Şirket ayarları: ondalık hassasiyet, varsayılan vergiler, teslimat
   SLA/lead-time alanları (`sale_delay`?), incoterm — 15↔19 farkı var mı?
7. QC/NCR boşluğu: 15'teki NCR transferleri (206) + kalite akışı 19'da
   hangi modülle karşılanacak? `matiamobility_qc` durumu + kurulum
   engeli varsa yaz (iş kararı için).
8. `stock.location` (150 internal) + NCR hariç tutma + depo-şirket eşleşmesi
   15 ile aynı mı? Arşivli lokasyon var mı?

---

## RAPOR ŞABLONU (4 stream de kullansın)

```
# Derin Denetim Raporu <STREAM> - <tarih>
## Run başı sayımlar (15 / 19)
## PASS listesi (kanıtlı, 1 satır + örnek)
## FAIL listesi (kanıtlı: model/id/name + beklenen/gerçek)
## BLOKÖR'ler (prod'u durdurur)
## NOT'lar (izlenir)
## Hüküm: GEÇER / GEÇMEZ (+ gerekçe, 3 cümle)
```
