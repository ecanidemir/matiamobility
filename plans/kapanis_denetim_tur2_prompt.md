# Kapanış Denetimi TUR 2 — 7 Paralel Oturum Promptu

> Kullanım: her STREAM ayrı bir oturuma **aynen** yapıştırılır (ORTAK BAŞLIK dahil —
> her oturum kendi kendine yeterli olmalı). Tümü salt-okunur, birbirini beklemez.
> Raporlar `scratch/tur2_<STREAM>.md` dosyasına yazılır.
> Tur 1 (A/B/C/D) kapanış denetimi 2026-11-07'de yapıldı ve bulguları kapatıldı;
> bu tur **kapanmış bulguları tekrar açmaz**, kalan kör noktalara ve go-live
> çalışabilirliğine bakar.

---

## ORTAK BAŞLIK (7 oturumda da en üste konur)

Sen `product-owner` modunda çalışan bir denetçisin. Proje:
`C:/work/20-projects/odoo/matiamobility` (Odoo 19 CE, CloudPepper).

Önce oku (sırayla): `AGENTS.md`, `.agents/rules.md`, `.agents/memory/HOT.md`,
`docs/discovery.md` (TAMAMI — kararlar ve düzeltme kayıtları burada),
`docs/f2_setup_state.md`, `plans/so_kapanis.md`, `plans/po_kapanis.md`,
`plans/mo_kapanis.md`, `plans/kapanis_derin_denetim_prompt.md` (tur 1 kapsamı),
tur 1 raporları: `scratch/kapanis_derin_A.md`, `_B.md`, `_C.md`, `_D.md`.

Bağlantılar: **15** Odoo (`MATIA_*` User-env, XML-RPC, **SALT-OKUNUR** — kapanacak,
bir daha erişilemeyecek). **19 staging** `test-matia.cloudpepper.site`
(`MATIAMOBILITY_ODOO_*`). **PROD YASAK** (`matia.cloudpepper.site`).
**WRITE YASAK — istisna yok** (create/write/unlink/action_* çağırma; sadece
`search_read`/`read`/`search_count`/`fields_get`/`read_group`).

### Tur 1'de KAPATILAN bulgular — tekrar raporlama

Bunlar düzeltildi ve kanıtlandı; FAIL olarak yazma (regresyon şüphesi varsa
sadece tek satır "regresyon" notu düş):
- 337 PO/SO iş eki taşındı (80 belge, ad+boyut birebir, checksum 337/337).
- 13 yıl-bazlı sayaçta `use_date_range=True` + 2026 aralık kaydı; 6 sayaç
  15'in 2026 max'ının üstüne çekildi (WHTR/OUT 9, WHTR/INT 2, WHTR/RES 345,
  WHUS/IN 10, WHUS/OUT 94, WHUS/INT 2).
- Şirket ayarları: `security_lead=0`, `days_to_purchase=0`,
  `tax_calculation_rounding_method=round_per_line` (iki şirket).
- US vergisi: `Sales Tax 8.45%` (Salt Lake City 84104 / 2026) varsayılan satış;
  alış varsayılanı `0%`.
- `N1TRRN02` aktifleştirildi, `M2T1AN02` + BOM 275 arşivlendi, `E2BCAN03`
  (`WHTR/MO/26-00135`) iptal, `N2PGAN02` TR BOM arşivlendi.
- Supplierinfo 159 satır UoM m/kg, 17 TR maliyet tazelendi, 21 US-only üründe
  TR maliyet 0.0, 208 ortak ülke/dil, 412 ortak fiyat listesi, 301 parent→302,
  166 bileşensiz fason ÜE iptal, 7 ortak ad-trim, 125 tedarikçi vadesi,
  12 iptal SO aktif ikize taşındı.
- Sayaç: IST SBC 547, IST RES 26, WHTR/MO 311; SO 79 / PO 156 / WHTR/IN 156.
- 149 SO seri notu, 385 MO chatter notu, 191 PO teslimat özeti.

### Bilinçli kararlar — FAIL yazma, sapma olarak raporlama

- Done fişler taşınmadı (stok sayımla gelecek); 15 fişleri tarihçe, 19 fişleri
  açık talep. İptal kabuklar (161 SO / 142 PO / arşiv MO) bilinçli.
- 15-cancel PO/MO taşınmadı; 15-cancel SO iptal kabuk olarak taşındı.
- Muhasebe + e-belge göç dışı (Nilvera faz-2). `account.move` taşınmadı.
- `matiamobility_qc` + 206 NCR + 193 fotoğraf + 61 mesaj eki **ertelendi**
  (kullanıcı kararı). 8 kullanıcı taşıması **ertelendi**.
- 107 ürün 15'te aktif / 19'da arşivli: "inceleme listesi kararı" ile tutarlı
  kabul edildi (tek tek sınıflandırma STREAM H'nin işi — FAIL değil, envanter).
- 3 ürün (Cup holder, Foot Plates, Tray) `sale_ok=False` bilinçli.
- 15'te 420/420 ortak TRY listesinde → 19 birebir ayna (US'e USD liste vermek
  iş kararı, yapılmadı).
- Staging klonu neutralize (`database.is_neutralized=true`) → mail/cron pasif;
  prod'da teyit edilecek (STREAM J).

### Sürüm/API tuzakları (ezberden yazma, `fields_get` ile doğrula)

19'da YOK: `tree` view, `attrs/states`, `_sql_constraints`, `uom.category`,
`product.template.uom_po_id`, `stock.valuation.layer`, `mrp.production.note`,
`mrp.production.lot_producing_id`, `account.tax.compute_all` (XML-RPC'de
recordset döndürür → marshal edilemez), `crm.lead` (CRM kurulu değil).
19'da VAR/farklı: `is_storable` + `type=consu/service/combo`, `stock.lot`
(15: `stock.production.lot`), satır vergisi `tax_ids` (15: `tax_id`/`taxes_id`),
picking `quantity` (15 move.line `qty_done`), `models.Constraint`,
`res.groups.privilege_id` (15: `category_id`), `res.users.group_ids`
(15: `groups_id`), `product_selectable` (kapalıyken rota write'ı sessizce düşer).
MCP `search_records` geçersiz alan adında `success:true, count:0` döner —
0 sayımını alan adını `fields_get` ile doğrulamadan yazma.

### Yöntem

Run başı sayımları rapora işle (15 canlı, oynar — run sonunda tekrar ölç).
Her bulgu **kanıtlı**: model + id/name + beklenen/gerçek + örnek satır.
Şiddet: **BLOKÖR** (prod geçişini durdurur) / **NOT** (izlenir) / **PASS**.
Türkçe rapor. Sonunda 3 cümlelik hüküm: GEÇER / GEÇMEZ.
Kod yazma, dosya değiştirme (rapor dosyası hariç), script'leri `scratch/`
altına koy.

### 19 baseline (2026-11-08, teyit için yeniden ölç)

| Öğe | 19 |
|---|---|
| `product.template` | 1049 aktif / 108 arşiv |
| `res.partner` | 404 / 17 arşiv |
| `mrp.bom` | 485 / 19 arşiv |
| `sale.order` | 166 (161 cancel + 5 sale) |
| `purchase.order` | 230 (142 cancel + 49 purchase + 39 draft) |
| `mrp.production` | 1972 (1630 cancel + 254 confirmed + 88 draft) |
| `stock.picking` | 92 (73 assigned + 19 cancel) |
| `stock.lot` | 3948 |
| `stock.quant` | 732 — **hepsi 0 adet**, rezerve toplam 1.433.975 (!) |
| `stock.move` / `move.line` | 30200 / 2002 |
| `stock.warehouse.orderpoint` | 300 |
| `res.users` | 1 (admin) |
| `ir.attachment` (iş eki) | 354 |
| `ir.cron` | 2 (auto-vacuum + TCMB) |
| `ir.filters` | 6 |
| `res.groups` / `ir.rule` | 65 / 213 |
| kurulu modül | 81 |
| `ir.actions.report` / qweb view | 53 / 351 |
| `account.tax` | TR 38 / US 47 |

---

## STREAM E — Stok gerçekliği + lot/seri izlenebilirliği → `scratch/tur2_E.md`

**Neden:** 15 kapanınca stok ve seri geçmişi yalnız 19'dan okunacak. Tur 1 bunu
"sayımla gelecek" diye kapatmıştı; ama 19'da 732 sıfır-adetli kuant ve
1.43M rezerve miktar var — sayım öncesi anlaşılması şart.

1. **Kuant anomalisi:** 732 kuantın tamamı `quantity=0` ama `reserved_quantity`
   toplamı 1.433.975. Hangi belgeler bunu üretmiş (move/move.line → picking/MO
   eşleşmesi)? Rezerve miktarı olan kuantı liste (ürün+lokasyon+lot), 20 örnek.
   Sonuç: stok sayımı ve negatif stok davranışı için risk yaz.
2. **Move/move.line envanteri:** 30.200 move / 2.002 move.line hangi
   belgelerden geliyor (state dağılımı)? 15'te karşılığı ne (15'te done
   hareketler var mı)? "Done hareket taşınmadı" kararıyla tutarlı mı?
3. **Lot/seri birebirliği:** 3948 lot vs 15'in 3951'i; düşen 3 kayıt hangileri
   (taşınmaz ürünler mi)? 30 lotta `name`, `product_id`, `company_id`,
   `create_date`, `ref`, `expiration_date` birebir mi? `stock.lot` 19'da
   `product_qty`/`product_uom_id` var mı (alan adı doğrula)?
4. **Seri geçmişi okunabilirliği:** 149 SO seri notu + 385 MO chatter notu
   gerçekten lot adlarını içeriyor mu? 10 SO'da not ↔ 15'teki teslim edilen
   seri ↔ lot kaydı üçlüsünü uçtan uca doğrula (E2E örneği: 16B08A06R).
   Seri notunda geçen lot 19'da var mı (kırık referans avı)?
5. **Lot→MO bağı:** 19'da `stock.lot` üzerinden hangi MO'lar görülebiliyor?
   15'te lot hangi ÜE'de üretilmişti — 19'da bu bağ kurulabiliyor mu, kurulamıyorsa
   hangi alan/not eksik (izlenebilirlik boşluğu).
6. **Stok sayımı hazırlığı:** sayım günü hangi lokasyonlar sayılacak (150 iç
   lokasyon, NCR hariç), 68 taşeron negatif kuant + 4 US mükerrer kart stoğu +
   12 TR arşivli ürün stoğu + 1 lotsuz kuant (M2G1AN04) nasıl ele alınmalı —
   somut kontrol listesi çıkar.
7. **Yedek parça/azami stok:** 19'daki 300 `stock.warehouse.orderpoint` 15'teki
   min-maks kurallarıyla birebir mi (örnek 20 + dağılım)? Eksik/fazla var mı?

---

## STREAM F — Açık belgelerin çalışabilirliği (go-live readiness) → `scratch/tur2_F.md`

**Neden:** Kapanış "kayıt sayısı" düzeyinde birebir; ama go-live günü bu açık
belgelerle **çalışılacak**. Sayı tutsa da belge kullanılamıyorsa kapanış eksik.

1. **5 açık SO** (`sale`, 26-00070/71/72/76/77): satır ürün/miktar/fiyat/vergi/
   para/liste/teslimat adresi/ödeme koşulu 15 ile birebir mi? `qty_delivered`/
   `qty_invoiced` 0 mı? Onaylanabilir/teslim edilebilir durumda mı (eksik alan:
   `commitment_date`, `payment_term_id`, `pricelist_id`, `warehouse_id`)?
2. **49 onaylı PO** (`purchase`): satır kalan miktar (`qty_received` 0 mı),
   tedarikçi, para, teslim tarihi, `date_planned`, `incoterm`, fatura durumu.
   15'teki kalan miktarla aynı mı? **39 draft RFQ** taslak olarak kullanılabilir mi
   (satır+tedarikçi+fiyat dolu mu, boş taslak var mı)?
3. **254 confirmed + 88 draft MO:** bileşen/hamle dengesi (BOM ile uyumlu mu),
   `date_start`/`date_finished`, work order durumu, taşeron (`subcontractor_id`
   / `production_group`?), seri/lot alanı. Draft 88'in 15'teki karşılığı ne
   (15'te planlı mıydı)?
4. **73 assigned + 19 cancel picking:** assigned'lerin talebi hangi belgeye bağlı
   (origin alanı 15 numarasını taşıyor mu), miktarlar açık talep kadar mı,
   iptaller 15'te de iptal miydi?
5. **166 iptal fason ÜE** (`15:WHTR/SBC/` kopyaları): gerçekten ölü mü — canlı
   BOM/satır referansı, açık RES hamlesi, lot bağı var mı? 26-00285 (bomlu)
   hariç tutulmuştu, doğrula.
6. **Kritik senaryo testi (kâğıt üstünde):** (a) açık SO'yu onayla → teslimat
   oluştur, (b) onaylı PO'ya mal gir → stok, (c) confirmed MO'yu üret →
   mamul lot, (d) fason MO aç → RES hamlesi. Her adımda **eksik konfigürasyon**
   (rota, lokasyon, hesap, UoM, seri kuralı) var mı — liste hâlinde yaz.
   Hiçbir yazma yapma; sadece okunan konfigürasyonla çıkarım yap.

---

## STREAM G — Rapor/arayüz sürekliliği → `scratch/tur2_G.md`

**Neden:** Kullanıcılar 15'teki ekranları, filtreleri ve baskıları arıyor olacak.
Tur 1 bunlara hiç bakmadı.

1. **Kayıtlı aramalar/favoriler:** 15'te `ir.filters` kaç, hangileri (model +
   kullanıcı + public mi)? 19'da 6 kayıt var — hangileri taşındı, hangileri
   kayıp? Kayıp olanları listele (go-live sonrası yeniden kurulacak).
2. **Baskı şablonları:** 15'te özelleştirilmiş `ir.actions.report`/QWeb var mı
   (SO/PO/MO/irsaliye/etiket)? 19'da 53 rapor / 351 qweb view — 15'teki
   özelleştirmelerin karşılığı var mı, yoksa standart mı basılacak? Fark listesi.
3. **Ekran düzeni:** 15'te kullanıcıların kaydettiği list/kanban sütun
   düzeni (`ir.ui.view` kullanıcı bazlı, `res.users.settings`) var mı; 19'da
   karşılığı ne? (Varsa "yeniden kurulacak" notu.)
4. **`matiamobility_base` + `web_responsive`:** kurulu mu, sürüm ne, neyi
   değiştiriyor (TCMB cron, view xpath'leri)? 15'teki menü/aksiyon
   özelleştirmeleri (server action, automation, `base.automation`) 19'da var mı —
   sayı + isim listesi.
5. **Rapor verisi sürekliliği:** 15'te kullanılan analiz raporları (satış analizi,
   stok değer, üretim maliyeti) 19'da hangi veriyle çalışır? Done fişler
   taşınmadığı için hangi raporlar **geçmişi göstermeyecek** — dürüst liste
   (kullanıcıya söylenecek). `stock.valuation.layer` yok → stok değer raporu
   nasıl karşılanacak (kategori maliyet hesabı / açılış sayımı).
6. **Çok şirket görünümü:** `res.users` admin iki şirketi de görüyor mu;
   belge listelerinde şirket filtresi varsayılanı ne; TR kullanıcı US belgesi
   görecek mi (STREAM I ile kesişir, burada sadece UI tarafı).

---

## STREAM H — Artık veri + 108 arşiv ürünün sınıflandırması → `scratch/tur2_H.md`

**Neden:** Tur 1'de "107 ürün inceleme listesi kararıyla tutarlı" denip geçildi;
aslında hiçbirinin tek tek gerekçesi yazılmadı. 15 kapanınca bu liste bir daha
üretilemez.

1. **108 arşiv ürün (19) / 1154 vs 1153 şablon:** her biri için
   `default_code`, `name`, 15'teki `active`, 19'daki `active`, son hareket tarihi
   (15: `stock.move` / `mrp.production` / satır referansı), gerekçe sınıfı:
   (a) 15'te de arşiv, (b) legacy/yerini yeni kod aldı, (c) hiç kullanılmamış,
   (d) **yanlış arşiv — açılmalı**. Tablo hâlinde ver; (d) sınıfı BLOKÖR adayı.
2. **Çöp/test kayıtlar:** `test_email` partner (id 1296), demo satırlar
   (`$1` SO satırı), 15'te "test" içeren ürün/ortak adları — 19'da canlı mı?
   Silinmesi önerilen liste (write yok, sadece liste).
3. **Mükerrer avı:** aynı `default_code` 2+ kez; aynı isim+birim 2+ şablon;
   aynı VAT'lı 2+ ortak; aynı ürün+şirket 2+ aktif BOM. Sayı + örnek.
4. **Boş zorunlu alanlar:** ürünlerde `categ_id`/`uom_id` boş, ortaklarda
   `country_id` boş, BOM'da `product_uom_id` boş, satırlarda `product_uom_id`
   boş — 19'da kaç? (19 bu alanları zorunlu tutmuyor olabilir; kanıtla.)
5. **Barkod/GTIN çakışması:** 15'te barkodlu ürün kaç, 19'da kaç, çakışan var mı.
6. **Açıklama/not kaybı:** 15'te dolu olup 19'da boş `description`,
   `description_purchase`, `description_sale` alanları — sayı + 20 örnek.
7. **15'te silinmiş ama 19'da canlı kayıt:** 15'te `active=False` olup 19'da
   aktif olan ürün/ortak/BOM listesi (ters yön kontrolü — tur 1 tek yön bakmıştı).

---

## STREAM I — Yetki matrisi + çok şirket görünürlük (kullanıcı taşıma öncesi) → `scratch/tur2_I.md`

**Neden:** 8 kullanıcı taşınacak. Tur 1 yalnız 15'in grup listesini çıkardı;
19'un yetki iskeleti (65 grup / 213 kural) hiç denetlenmedi.

1. **15 grup envanteri → 19 karşılığı:** 15'teki her `res.groups` kaydı için
   19'da eşdeğer var mı (isim/privilege)? 15'te özel grup var mı (ör.
   satınalma onayı, üretim, depo sorumlusu) — 19'da eksik olanı listele.
2. **19'daki 213 `ir.rule`:** hangileri multi-company, hangileri `matiamobility_*`
   modüllerinden? 15'teki kayıt kurallarıyla farkı ne? Kullanıcı taşındığında
   "TR kullanıcı US belgesini görür mü" sorusunun cevabı (kanıtlı: kural
   domain'i + `company_ids`).
3. **`matiamobility_*` modüllerin ACL'i:** base (TCMB) ve varsa diğerleri —
   `ir.model.access` + `ir.rule` var mı, admin dışı kullanıcı erişebilir mi?
4. **Admin hesabı:** `admin` kullanıcısının grupları 15'teki `admin` ile aynı mı
   (superuser olmayan taraflar)? 19'da 2FA/parola politikası, `auth_signup`
   aktif mi, portal kullanıcı var mı.
5. **8 kullanıcı için hazırlık tablosu (write yok):** her kullanıcı için
   19'da açılması gereken alanlar: `login`, `name`, `company_id`,
   `company_ids`, `group_ids` eşlemesi, `tz` (ebru@ → Europe/Istanbul notu),
   `lang`, depo kısıtı (`property_warehouse_id` 15'te boş). Bu tablo taşıma
   oturumuna girdi olacak.
6. **Riske açık nokta:** 19'da `res.users` 1 tane; `matiamobility_qc` gibi
   modüller kurulduğunda grup/ACL ekleyecek mi (kurulum planı notu).

---

## STREAM J — Prod cutover altyapı hazırlığı → `scratch/tur2_J.md`

**Neden:** Staging'de her şey yeşil olsa da prod'da mail/cron/modül/deploy
ayarları farklı. Tur 1 bunları "prod'da teyit et" diye NOT geçti; somut liste yok.

1. **Mail:** 15'teki giden sunucu (SMTP host/port/şifre-tipi, `from` adresi,
   `alias_domain`), gelen (IMAP/POP, catchall), 19 staging'de ne var? Prod'da
   cutover'da doldurulacak alan listesi (şifre değerleri YAZILMAZ — sadece
   "dolu/boş" + alan adı).
2. **Cron seti:** 15'teki aktif cron'lar (isim + aralık) vs 19'daki 2 aktif.
   Prod'da açılması gerekenlerin listesi (Procurement, Mail Queue, Fetchmail,
   Scheduled Messages, Autopost, Stock Valuation, TCMB) + hangi sıklık.
3. **Modül seti:** 19 staging 81 modül (liste). Prod'da hedef aynı liste mi;
   `matiamobility_base` sürümü (TCMB), `web_responsive` pin commit'i,
   `matiamobility_qc` kurulumu ertelenmiş — prod'da kurulacak mı (karar notu).
4. **Deploy hattı:** `opencode.json`/CloudPepper ayarları — webhook ON,
   auto-upgrade OFF, auto-requirements ON; `addons_path` (extra-addons +
   `web.git-*`); repo kökünde manifest kuralı. **Deploy penceresi riski**
   (stored alan → `UndefinedColumn`) için cutover sırası önerisi.
5. **Yedek planı:** 15'teki 3 yedek planı neydi; 19/prod'da ne var (CloudPepper
   backup kayıtları, son yedek id/tarih/boyut)? Cutover öncesi/sonrası yedek
   adımları.
6. **Geri dönüş (rollback):** cutover ters giderse ne yapılır — 15'i açık tutma
   süresi, 19 prod DB'yi sıfırlama, staging'den yeniden kopya. Somut adımlar +
   sorumlu.
7. **15 kapanış adımları:** full dump + HTML export, arşiv modülü
   (`matiamobility_archive` F4/F5) durumu, 15'in salt-okunur bırakılma süresi,
   lisans/erişim iptali. Ne zaman ne yapılacak.

---

## STREAM K — Regresyon + düzeltme doğrulaması → `scratch/tur2_K.md`

**Neden:** Tur 1 + bugünkü düzeltmelerin hepsi staging DB'de tek tek yazıldı;
hiçbiri toplu regresyon kontrolünden geçmedi. Bu stream "kanıt defteri" üretir.

Her kalem için: **beklenen → gerçek → PASS/FAIL**, kanıt (id/name + sayı).

1. Ekler: 337 PO/SO eki 80 belgede; `ir.attachment` iş eki 354; örnek 5
   dosyanın `file_size` 15 ile aynı.
2. Sayaçlar: 13 sayacın `use_date_range=True` + 2026 aralığı (id 1-13) hedef
   `number_next`; 6 bump (9/2/345/10/94/2); diğerleri 156/311/547/156/79/77.
3. Şirket: `security_lead=0`, `days_to_purchase=0`, `round_per_line` (iki şirket);
   `fiscalyear_lock_date=2026-01-01` (iki şirket); VKN/adres/tel dolu.
4. US vergisi: `Sales Tax 8.45%` (id 85, grup `Tax 8.45%`, hesap 309) + şirket
   varsayılanı; alış varsayılanı `0%` (id 62).
5. Ürün: `N1TRRN02` aktif (şablon+varyant), `M2T1AN02` arşiv + BOM 275 arşiv,
   `E2BCAN03` iptal, `N2PGAN02` BOM arşiv, 1049 aktif / 108 arşiv.
6. Tedarik/fiyat: supplierinfo 1549 (UoM uyumsuz 0), 2 fiyat listesi + 123 satır,
   delay dağılımı 15 ile aynı, `product_code` dolu.
7. Maliyet: 17 TR güncel, 21 US-only TR=0.0, E3PCM203 TR/US spot.
8. Ortak: 404/17, 208 ülke/dil düzeltmesi, 412 fiyat listesi, 301 parent,
   7 ad-trim (boşluklu 0), `test_email` gibi artıklar (H ile kesişir).
9. Üretim: 485 aktif BOM, 148 operasyon kuralı (Gerçek zaman + Hesaplanmış +
   son 3), 6 iş merkezi, rota 1157 + resupply 314, 166 iptal UE, 19 arşiv BOM.
10. Belgeler: SO 166 (161 cancel + 5 sale), PO 230, MO 1972 (1630/254/88),
    picking 92 (73/19), 149 seri notu, 385 chatter, 191 PO özeti, 2071 belge
    15 numarasında.
11. Sayaç/numara çakışması: her belge türünde `name` tekrarı var mı (aynı isim
   2 kez) — 19 içinde çakışma taraması (tur 1 bunu sadece sayaç düzeyinde yaptı).
12. **Regresyon avı:** yukarıdakilerden herhangi biri sonradan bozulmuş mu
    (ör. arşivlenen ürün yeniden aktif, iptal edilen UE yeniden onaylı, sayaç
    geri dönmüş). Tarih bazlı kontrol: `write_date` en yeni 20 kayıt + ne
    değişmiş.

---

## RAPOR ŞABLONU (7 stream de kullansın)

```
# Tur 2 Denetim Raporu <STREAM> - <tarih>
## Run başı sayımlar (15 / 19) + run sonu tekrar
## PASS listesi (kanıtlı, 1 satır + örnek id)
## FAIL listesi (model/id/name + beklenen/gerçek)
## BLOKÖR'ler (prod geçişini durdurur)
## NOT'lar (izlenir)
## Kullanıcı kararı gerekenler (varsa, tek satır soru)
## Hüküm: GEÇER / GEÇMEZ (+ 3 cümle gerekçe)
```
