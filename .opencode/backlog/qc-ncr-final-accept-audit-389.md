---
id: qc-ncr-final-accept-audit-389
title: matiamobility_qc NCR+rework SON HAL kabul denetimi (19.0.1.3.389)
kind: verification
status: done
---

## Objective
HEAD 5d0119a / manifest 19.0.1.3.389 üzerinde bağımsız, salt-okunur kabul denetimi.
Kod/DB değiştirme YOK; prod'a dokunma YOK. Staging (test-matia) AUDIT389- önekli
canlı senaryolar serbest; kayıtlar kapatılıp temiz bırakılır. Odak güvenlik
sertleştirme DEĞİL; yalnız işi engelleyen / yarım bırakan / yanlış stok-kayıt
üreten / çıktıyı yanıltan gerçek hatalar. Her bulgu dosya:satır + senaryo +
gözlenen etki + kod kanıtıyla; doğrulanamayan "doğrulanamadı".

## Base
- HEAD 5d0119ade623e8d01f6ac3397ef61941306d13ec (doğrulandı 2026-12-21)
- Manifest 19.0.1.3.389 (beklenen 388'in bir üstü; 5d0119a 388->389 bump)
- Önceki denetim: qc-ncr-final-accept-audit-387 (KRİTİK: çok-lot kısmi transfer+
  backorder sonrası Close kilidi; düzeltmeler 4a1402a + 5d0119a)
- Workspace: ana checkout, matiamobility_qc temiz (kod değişikliği yok)

## Execution
- explore / ses_d6789def6ffeYbIwgRBAvAsnr9 / "explore - muse-ember-1.1 - qc-final389-inventory" - aksiyon zincir envanteri (salt-okunur)
- code-reviewer / ses_d6789dee3ffe9WNgGQFc6AfhYw / "code-reviewer - muse-ember-1.1 - qc-final389-regression-print" - son düzeltme regresyonu + Print kodu (salt-okunur)
- general / ses_d6789dee1ffe8uA01R71UlTYmX / "general - muse-ember-1.1 - qc-final389-staging-live" - staging canlı senaryolar A-I (AUDIT389 önekli, temizlik şartı)
- workspace lifecycle: none (ana checkout; kod değişikliği yok)

## Bilinen/kabul edilmiş (yeniden bulgu YAZMA; kodda hâlâ öyle olduklarını teyit et)
- Eşzamanlı iki submit havuz yarışı; receipt coverage havuzu ilişkisiz return'leri
  de sayar (dokümante); JS kapıları fail-open; kriter kütüphanesi yinelenen
  kayıtlar; vendor return receipt üzerinden (tasarım); lot'suz oluşmuş
  lot-takipli tamir işi (oluşma yolu yok); Consumed Parts'ta Drawing yok.

## Kabul
1. Envanter: aksiyon | koşul | zincir | çalışıyor/sorunlu
2. Senaryo sonuçları: geçti/tıkandı + kanıt (kayıt no, stok öncesi/sonrası)
3. Bulgular önem sırasında KRİTİK/MAJOR/MİNÖR (yalnız akış etkisi)
4. Form <-> çıktı fark listesi
5. "Sorun bulunamadı" başlıkları için 1 cümle kanıt
6. Genel hüküm: olduğu gibi kullanılabilir mi; önce hangisi düzeltilmeli

## Durum
- [x] Base doğrulama (HEAD 5d0119a + manifest 389)
- [x] Kod zinciri envanteri (explore, 3 tur: FILL+FILL-2)
- [x] Derin regresyon incelemesi (code-reviewer, #max)
- [x] Staging senaryoları A-I + S1b/S7a/S4/E3 (AUDIT389-, temizlik kanıtlı, 3 tur koşu)
- [x] PDF çıktı denetimi (406/407 txt satır satır + canlı advisory kanıtı 436/437)
- [x] Rapor + hüküm

## Sonuç (2026-12-21, HEAD 5d0119a / 19.0.1.3.389)

### KRİTİK
- Yok. 387 KRİTİK'i (çok-lot kısmi+backorder Close kilidi) canlıda kapandı:
  NCR 429, INT/26-00089 kısmi A2/B1 → backorder INT/26-00090; Close#1 Fault'suz,
  backorder validate sonrası closed. Quant A 65→61→63→65, B 30→26→27→30.

### MAJOR
1. **S1b forged direct-write submit (canlı kanıtlı)** — `models/ncr.py` write gate
   3953-3957 submit-clip istisnası + self-stamp (3430-3468); segregasyon yalnız
   `action_submit`'te (4857), `_check_state_requirements(submitted)` (4205-4307)
   segregasyonu denetlemez. Canlı (NCR 432): B-tech forged write
   (state=submitted, reporter/stamp=self, context submit) → ok=True, reporter
   24→27 çalındı, segregated=False, quant değişmedi (karantina YOK). Normal
   submit reddi kanıtlı: "Only the reporter or a manager can change draft…".
   Düzeltme yönü: forged reporter_id değişimini reddet VEYA segregasyon
   kontrolünü submitted gereksinimine al. Öncelik #1.
2. **Print advisory gerekçe koşulu ters (canlı kanıtlı, yalnız çıktı)** —
   `reports/ncr_report.xml:162` `distributed_affected != 'yes'`; form alanı
   `== 'yes'` iken gösteriyor (`views/ncr_views.xml:316-317`). Canlı: 436 (no/no)
   gerekçe PDF'de var, 437 (dağıtım=yes) gerekçe doluyken PDF'de YOK. 1 satır fix.
3. **Boş picking (koşullu, kod kanıtlı; canlı doğrulanamadı)** — `ncr.py:7004-7022`
   + `_prepare_execution_picking:7705-7706,7747`: kredisiz/all-zero yolda
   `moves=[]` ile picking create → birincil done linki kopar (`:7012`), kayıt
   boş belgeyle kilitlenebilir; dar legacy/manuel yol, E1b ana yolu değil.
   Fix: kredi katkısını pending başına izle + moves boşsa picking yaratma.

### MİNÖR
- Çok-lot greedy tahsis `ncr.py:6977-6993/6988-7003`: move_line'sız/çok-lot'lu
  pending'de miktar satır sırasıyla ilk eksik lotlara kredilenir (A1+B2 → A2+B1
  mispatch mümkün); serial canlıda doğruydu (S4), lot kompozisyonu doğrulanamadı.
- Trim yanlış belge `ncr.py:7705-7706,7763-7785`: atlanan satır linking'e girer,
  `candidates[:1]` kullanılmayan aynı-ürün move'unu çalabilir; Decision
  Documents'ta yanlış belge (coverage etkilenmez).
- Vendor fallback `ncr.py:6541-6555,7643-7655`: `limit=1, order` yok; çoklu
  supplier lokasyonda sıra ayrışırsa/vendor'suz legacy kayıtta done=0 döngüsü
  (canlı doğrulanamadı). Vendor'lı ana yol düzeldi ✓.
- S2 submit asimetrisi `ncr.py:4857`: `_segregate_stock` try dışında → RPC'de ham
  AccessError (UI korunuyor).
- S3 split open `ncr.py:4660-4701`: manager kontrolü yok; reporter RPC'de action
  alır, wizard create'te ham ACL. Confirm'de kontrol var (`ncr_split_wizard.py:347`).
- S7a close girişi `ncr.py:5902-5913`: manager kontrolü yok ama canlıda yan etki
  görülmedi (433/434 deneme anı picking/scrap birebir aynı) → desen riski, canlı etki yok.
- S8 cancel `ncr.py:6032-6061,4471`: kapı stok hareketinden SONRA (rollback korur);
  split-child entry koruması action'da yok.
- MO bypass docstring `mrp_production.py:114-126` ↔ `qc_gate.py:626-636`: context'siz
  doğrudan kapanışta not gitmiyor (docstring tersini söylüyor); gate doğru, audit notu kaybolur.
- Print: `qc_report.xml:32-46` Criteria koşulsuz (boş başlık/tablo); history İade
  Tipi sütunu boş basılıyor (406/407); çocuk miktar formatı `4.0/6.0` vs `10,00`,
  sıra ters, Yürütme sütunu boş; parent Karar Belgeleri boş satır; Evidence boşken
  `N/A`; "NCR'ye Alma Hareketi" NCR adı basıyor; EN split cümlesi TR PDF'de (407);
  406 Karar Belgeleri'nde lot hâlâ LOT-A (repaired AA değil).
- Create wizard `ncr_create_wizard.py:918-921`: generic Exception iç metni UserError'a sızıyor.
- Picking QC Checks `stock_picking.py:85-104`: state filtresiz find-or-create
  (bitmiş check tekrar açma kenarı kuyrukta doğrulanamadı).

### Sorun bulunamadı (1 cümle kanıt)
- x_next_step eşlemesi doğru (ncr.py:1510-1688 ↔ sunucu kontrolleriyle birebir).
- Close execution kapısı lot-exact (ncr.py:6610-6712, key bazında raise).
- Rework write/start/finish kapıları tam (ncr_rework.py:634-775,988-1140; canlı roller geçti).
- Overuse mesajı BOM UoM toplamı tek satır (ncr_rework.py:1189-1269, 053d201 fix ✓).
- Print colgroup=th=td tüm tablolarda birebir (ncr 13 tablo, qc 3 tablo).
- `remaining_by_key=None` eski davranışla aynı (7698 blok atlanır).
- UoM çevrimleri doğru yönde (6919-6922, 6967-6976, 6578-6581, 7717-7720).
- Çift tıklama korumaları canlı: submit2/decide2/close2 reddi, picking 1→1.
- Roller UI yolu canlı: depo-only submit reddi, tech submit OK, reporter
  back-to-draft/decide reddi, manager back-to-draft OK, admin decide kapıyı geçti.
- E3 iptal kurtarma canlı: move unlink + picking unlink sonrası Close yeni belge
  (INT/26-00098) üretti; sistem kilitlenmedi. (Kök neden: Odoo 19'da
  `stock.picking.button_cancel` RPC metodu yok — AttributeError kanıtlı.)

### Bilinen maddeler — teyit (yeniden bulgu değil)
JS fail-open (ncr_gate.js:306-309) ✓; detected_at_location listede yok ✓;
Consumed Parts Drawing yok/ürün tıklama var ✓; vendor return receipt üzerinden ✓;
"Auto-segregated at submit" tr.po tam ✓ (7660-7663); eşzamanlı submit yarışı,
receipt coverage havuzu, kriter tekrarları, lot'suz oluşmuş lot-takipli iş:
aksine kanıt yok.

### Hüküm
Sistem UI akışında olduğu gibi kullanılabilir; KRİTİK yok, günlük akışlar canlıda
eksiksiz geçti. Önce S1b (segregasyon atlatma = yanlış stok kaydı riski), sonra
print :162 koşulu (1 satır), sonra boş-picking guard'ı düzeltilmeli.

## Ara Sonuç (canlı kanıtlı, 2026-12-21)
- 387 KRİTİK (çok-lot kısmi+backorder Close kilidi): REGRESYON A geçti — NCR 429,
  INT/26-00089 kısmi A2/B1, backorder INT/26-00090; Close#1 Fault'suz decided,
  backorder validate sonrası closed. Quant A 65→61→63→65, B 30→26→27→30.
- S1b (yeni, canlı kanıtlı): Başkası reporter'ının claimed draft'ına sahte
  direct-write (state=submitted, reporter=self, stamp self, context submit)
  segregasyonsuz submit + reporter çalma BAŞARILI (NCR 432, reporter 24→27,
  segregated=False, quant değişmedi). Normal submit reddi kanıtlı kapalı.
- S7a reporter close created-path: yan etki YOK (deneme anı picking/scrap aynı).
- S4 serial kısmi: yanlış serial kredisi yok (SA/SB kanıtlı), kurtarma ile closed.
- Karar beşlisi + tamir sonrası üç hedef + split + aynı-lot-iki-satır + kısmi/ek
  hurda + seri/lotsuz + stoksuz/0 hata + çift tık + roller: HEPSİ geçti (bkz. rapor).
- PDF advisory gerekçesi: dağıtım-etkilenmiş kayıtta PDF'de YOK (canlı kanıt 437;
  ncr_report.xml:162 ters koşul). 436'da var.
- Temizlik: kalan açık AUDIT389 = 0 (search_read, iki kez), kullanıcılar pasif.
