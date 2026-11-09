# Kapanış Denetimi TUR 3 — 6 Paralel Kör-Nokta Taraması

> Kullanım: her STREAM ayrı bir oturuma **aynen** yapıştırılır (ORTAK BAŞLIK dahil —
> her oturum kendi kendine yeterli olmalı). Tümü salt-okunur, birbirini beklemez.
> Raporlar `scratch/tur3_<STREAM>.md` dosyasına yazılır.
> Tur 1 (A/B/C/D) + Tur 2 (E/F/G/H/I/J/K) kapandı; bu tur **hiç bakılmamış modellere**
> bakar. Amaç: "15'ten 19'a taşınmamış bir şey kaldı mı?" sorusunu model-envanteri
> düzeyinde kapatmak. Bulgu = ya TAŞINACAK (eksik) ya BİLİNÇLİ-DIŞI (karar + gerekçe).

---

## ORTAK BAŞLIK (6 oturumda da en üste konur)

Sen `product-owner` modunda çalışan bir denetçisin. Proje:
`C:/work/20-projects/odoo/matiamobility` (Odoo 19 CE, CloudPepper).

Önce oku (sırayla): `AGENTS.md`, `.agents/rules.md`, `.agents/memory/HOT.md`,
`docs/discovery.md` (TAMAMI), `plans/kapanis_denetim_tur2_prompt.md` (ORTAK BAŞLIK:
kapanmış bulgular + bilinçli kararlar + API tuzakları listesi — tekrar raporlama),
tur 1 raporları (`scratch/kapanis_derin_*.md`), tur 2 raporları (`scratch/tur2_*.md`).

Bağlantılar: **15** Odoo (`MATIA_*` User-env, XML-RPC, **SALT-OKUNUR** — kapanacak).
**19 staging** `test-matia.cloudpepper.site` (`MATIAMOBILITY_ODOO_*`).
**PROD YASAK** (`matia.cloudpepper.site`). **WRITE YASAK — istisna yok**
(create/write/unlink/action_* çağırma; yalnızca `search_read`/`read`/
`search_count`/`fields_get`). Şifreleri yazdırma/loglama.

### Zaten kapsananlar — tekrar inceleme (regresyon şüphesi hariç)

SO/PO/MO içerik + sayaçlar, ürün master + maliyet + rota + supplierinfo +
pricelist, ortaklar + banka + vade + liste, BOM satır/op/merkez, sequence'ler,
şirket ayarları + vergiler + günlükler + TCMB + kategori-hesap, ekler (PO/SO
337 + NCR 254 + pickings/mesaj sınıflandırması), kullanıcı envanteri + grup/
kural iskeleti, lokasyonlar + kuant/rezerve + lot/seri + move, mail/cron/deploy/
yedek/rollback, filtre/rapor/menü/aksiyon envanteri, 108 arşiv ürün, QC modülü +
206 NCR aktarımı.

### Bilinçli kararlar — FAIL yazma (sadece sapma/eksik tespiti)

Done fişler taşınmaz (stok sayımla); iptal kabuklar bilinçli; muhasebe göç-dışı
(Nilvera faz-2); `crm.lead` modeli 19'da yok (CRM kurulmadı); 3rd-party yok;
G ekranları yapılmayacak (filtre/baskı/etiket/aksiyon/capacity); 19'da
`uom.category`, `product.template.uom_po_id`, `stock.valuation.layer`,
`mrp.production.note/lot_producing_id`, `crm.lead`, `base.automation` YOK.

### Yöntem

1. Önce 15'te modelin **sayımını** al (aktif + arşiv ayrı; `search_count` domain'i
   `[]`, arşiv için `context: {"active_test": False}` — 15'te de geçerli).
2. 19'da karşılığı var mı (model yoksa "MODEL YOK" + kurulu modül listesi kanıtı).
3. Varsa sayım + 5 örnek içerik karşılaştırması.
4. Hüküm ver: TAŞINACAK (sayı>0 ve 19'da karşılığı yok/eksik) / BİLİNÇLİ-DIŞI
   (gerekçe + daha önce hangi kararda kapsandığı) / BOŞ (iki tarafta da 0).
5. Her bulgu kanıtlı: model + id/name + sayı. Türkçe rapor.

### 19 baseline (2026-11-08, teyit için yeniden ölç)

`product.template` 1049/108 · `res.partner` 404/17 · `mrp.bom` 484/20 ·
`sale.order` 166 (161 cancel + 5 sale) · `purchase.order` 230 (165 + 26 + 39) ·
`mrp.production` 1972 · `stock.picking` 92 · `stock.lot` 3948 ·
`stock.quant` 732 (tamamı 0-adet) · `stock.orderpoint` 0 · supplierinfo 1549 ·
NCR 206 (203 closed + 2 cancelled + 1 submitted) · kurulu modül 82.

---

## STREAM L — Satış/satınalma kenar modelleri → `scratch/tur3_L.md`

1. `crm.lead` + `crm.stage`: 15'te kaç kayıt/kaç stage? 19'da model yok (teyit) —
   pipeline verisi kapanışta nereye gidecek (BİLİNÇLİ-DIŞI mı, karar eksiği mi)?
2. `sale.order.template` (teklif şablonları): 15'te var mı, 19'da karşılığı?
3. `purchase.requisition` + `purchase.agreement`: 15'te açık/kapalı sayılar?
4. `delivery.carrier`: 15'te kaç taşıyıcı + fiyat kuralı; 19'da karşılığı?
5. `pos.config` / `pos.session` / `pos.order`: 15'te POS verisi var mı (Shop
   sequence'leri vardı)? Varsa BİLİNÇLİ-DIŞI mı?
6. `sale.coupon` / `loyalty.*`: 15'te kupon/sadakat kaydı var mı?
7. `sale.advance.payment` / avans faturası kalıpları: 15'te avans uygulaması
   izi var mı (F akışıyla kesişir)?

## STREAM M — Üretim/depo kenar modelleri → `scratch/tur3_M.md`

1. `repair.order`: 15'te kaç kayıt (RO sequence vardı)? 19'da model yoksa
   BİLİNÇLİ-DIŞI hükmü + gerekçe.
2. `stock.scrap`: 15'te kaç hurda kaydı (NCR'den farkı)? 19'da 0 — hurda
   geçmişi taşınacak mı?
3. `stock.landed.cost`: 15'te kaç maliyet kaydı + 19'da karşılığı?
4. `stock.picking.batch` / `stock.picking.wave`: 15'te kullanım var mı
   (BATCH/WAVE sequence'leri vardı)?
5. `mrp.unbuild`: 15'te söküm emri var mı (WHTR/UB sequence'leri vardı)?
6. `product.packaging` + `stock.package`/`stock.quant.package`: 15'te paket/
   ambalaj kaydı var mı (N1PGRN kutular ürün olarak taşındı — kayıt olarak
   ayrıca var mı)?
7. `stock.putaway.rule`: 15'te ürün/kategori bazlı yerleştirme kuralı var mı?
   Varsa 19'da karşılığı (depo akışını etkiler).
8. Dropship/özel `stock.route` + `stock.rule` kayıtları: ürün rotaları dışında
   kalan özel kural var mı (fason/resupply zinciriyle kesişir)?

## STREAM N — İnsan/kurumsal veri → `scratch/tur3_N.md`

1. `hr.employee`: 15'te kaç çalışan + 8 kullanıcıyla bağı? 19'da model var mı?
2. `maintenance.equipment` / `maintenance.request`: 15'te kayıt var mı
   (Maintenance modülü kuruluydu)?
3. `project.project` / `project.task` (+ `account.analytic.line`): 15'te proje/
   görev/süre kaydı var mı (Projetgrup kapsam-dışı — envanter + hüküm)?
4. `calendar.event` / `calendar.meeting`: 15'te toplantı verisi (belgelere bağlı
   olanlar dahil)?
5. `fleet.vehicle` / `fleet.vehicle.logbook`: 15'te araç kaydı?
6. `survey.survey` / `event.event`: 15'te anket/etkinlik?
7. `knowledge.article` / `website.*` içerik (sayfa/blog/dosya): 15'te kurumsal
   içerik — BİLİNÇLİ-DIŞI hükmü + gerekçe.

## STREAM O — Ortak/ürün yardımcı veriler → `scratch/tur3_O.md`

1. `res.partner.category` (etiketler): 15'te kaç etiket + ortaklara dağılımı;
   19'da karşılığı?
2. `res.partner.industry` / `res.partner.title`: 15'te kullanım + 19 aynası?
3. `res.partner.bank`: iki tarafta da 0 mı (IBAN-yok kararı teyidi)?
4. Ürün görselleri: 15'te `image_1920` dolu kaç şablon, 19'da kaçında var?
5. Ürün ekleri: `ir.attachment` res_model `product.template`/`product.product`/
   `mrp.bom` olanlar 15'te kaç, 19'da kaçı var (NCR/PO/SO dışı kalanlar)?
6. `product.price.history` (varsa): 15'te kayıt + 19 karşılığı?
7. Mükerrer partner ismi taramasını H'den devral: VAT-tekilleşme sonrası kalan
   çift var mı?

## STREAM P — Sistem/ayar kenarı → `scratch/tur3_P.md`

1. `ir.config_parameter` tam diff (şifre/token DEĞERLERİNİ yazmadan, yalnız
   anahtar listesi + dolu/boş): 15'te olup 19'da olmayan anahtarlar tek tek.
2. `auth.oauth.provider`: 15'te Google/OAuth girişi var mı? Varsa 19'da karşılığı
   (kullanıcılar giremezse go-live bloklanır!).
3. `mail.template`: 15'te özelleştirilmiş şablonlar (G'de raporlar bakıldı,
   şablon içerikleri bakılmadı) — hangileri standarttan farklı?
4. `mail.alias`: 15'te kaç alias kaydı (satınalma/satış alias'ları dahil)?
5. `account.fiscal.position`: 15'te mali pozisyon kaydı + 19 karşılığı (TR/US
   vergileriyle kesişir).
6. `res.lang`: iki tarafta aktif diller + varsayılan?
7. `digest.digest`: KPI özetleri 15'te kime gidiyordu (cron listesiyle kesişir)?

## STREAM Q — Muhasebe-dışı bırakılanların kesin listesi → `scratch/tur3_Q.md`

1. 15 sayımları (aktif+arşiv): `account.move` (93 fatura 19'da mı gerçekten 0?),
   `account.payment`, `account.bank.statement`, `account.asset`,
   `account.budget`, `account.tax` dışı kayıtlar.
2. `account.analytic.*` (N ile kesişir — burada muhasebe tarafı).
3. e-Fatura/e-Arşiv: 15'teki e-belge kayıtları (`l10n_tr` e-fatura kuyrukları)
   + Nilvera faz-2 teyidi (karar discovery'de var mı, eksik adım?).
4. `stock.valuation.layer` 33460: modelsiz kalışı + açılış sayımıyla değerleme
   planı (E ile tutarlılık).
5. Yukarıdakilerin TAMAMI için tek tablo: model | 15 sayısı | 19 durumu |
   hüküm (BİLİNÇLİ-DIŞI + karar referansı). Eksik karar varsa BLOKÖR adayı
   yaz (muhasebe kaydı etkileyen her şey çift-model teyitli olmalı — proje
   kuralı).

---

## RAPOR ŞABLONU (6 stream de kullansın)

```
# Tur 3 Denetim Raporu <STREAM> - <tarih>
## Run başı sayımlar (15 / 19) + run sonu tekrar
## Model tablosu: model | 15 aktif/arşiv | 19 aktif/arşiv | hüküm
## TAŞINACAK listesi (model/id/name + neden)
## BİLİNÇLİ-DIŞI listesi (model + gerekçe + karar referansı)
## BOŞ listesi (iki tarafta 0)
## BLOKÖR'ler / NOT'lar / Kullanıcı kararı gerekenler
## Hüküm: GEÇER / GEÇMEZ (+ 3 cümle)
```
