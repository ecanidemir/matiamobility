---
id: qc-ncr-final-accept-audit-387
title: matiamobility_qc NCR+rework SON HAL kabul denetimi (19.0.1.3.387)
kind: verification
status: done
---

## Objective
HEAD 053d201 / manifest 19.0.1.3.387 üzerinde bağımsız, salt-okunur kabul denetimi.
Kod değişikliği YOK; prod'a dokunma YOK. Staging'de AUDIT- önekli senaryo koşmak serbest,
kayıtları kapatıp temiz bırak. Odak güvenlik değil; yalnız akışı engelleyen / yarım bırakan /
yanlış stok-kayıt üreten / çıktıyı yanıltan gerçek hatalar. Her bulgu dosya:satır + senaryo +
gözlenen etki + kod kanıtıyla; doğrulanamayan "doğrulanamadı".

## Base
- HEAD 053d20198dd765fa6a3b71d1bbd409066e92cc85 (2026-12-21 14:11+03)
- Manifest 19.0.1.3.387 (doğrulandı)
- Workspace: C:\work\20-projects\odoo\matiamobility (ana checkout, matiamobility_qc temiz)

## Execution
- explore / ses_d67a33b7dffeeeIoC509M8EZJU / "explore - muse-ember-1.1 - qc-final387-action-inventory" — aksiyon zincir envanteri (salt-okunur)
- reviewer / ses_d67a33b74ffeddlY5nt0NyJRUS / "reviewer - muse-ember-1.1 - qc-final387-regression-print" — son düzeltme regresyonu + Print kodu (salt-okunur)
- general / ses_d67a33b6affeRJ3WE0qV36amGj / "general - muse-ember-1.1 - qc-final387-staging-live" — staging canlı senaryolar S1-S8 (AUDIT387 ön ekli, temizlik şartı)
- workspace lifecycle: none (ana checkout; kod değişikliği yok)

## Bilinen/kabul edilmiş (yeniden bulgu yazma)
- Eşzamanlı iki submit havuz yarışı; kriter kütüphanesi yinelenen kayıtlar;
- Vendor return receipt üzerinden (tasarım); receipt coverage havuzu NCR dışı return'leri de sayar;
- JS kapıları fail-open; lot'suz oluşmuş lot-takipli tamir işi (oluşma yolu yok);
- Consumed Parts'ta Drawing yok (ürün tıklama popup'ı var; kullanıcı kararı).

## Kabul
1. Envanter: aksiyon | koşul | zincir | çalışıyor/sorunlu
2. Senaryo sonuçları: geçti/tıkandı + kanıt (kayıt no, stok öncesi/sonrası)
3. Bulgular önem sırasında KRİTİK/MAJOR/MİNÖR (yalnız akış etkisi)
4. Form ↔ çıktı fark listesi
5. "Sorun bulunamadı" başlıkları için 1 cümle kanıt
6. Genel hüküm

## Durum
- [x] Base doğrulama
- [x] Kod zinciri envanteri
- [x] Regresyon incelemesi (son düzeltmeler)
- [x] Staging senaryoları
- [x] PDF çıktı denetimi
- [x] Rapor + hüküm

## Execution notu (canlı koşu)
- general işçisi 3 turda scripti yazıp çalıştırmadan döndüğü için canlı koşu parent devraldı
  (memory #98 deseni): scratch/qc_audit387_run.py parent tarafından düzeltildi+koşuldu
  (script hataları: phase-lock sırası, stock.move.name, _action_assign private, reserved_uom_qty,
  action_create_returns adı, g_sys typo, UoM category_id 19'da yok).
- Auth reçetesi: MATIAMOBILITY_ODOO_* + test-matia.cloudpepper.site/test-matia + unverified SSL ctx.
- Temizlik: kalan açık AUDIT387 NCR = 0 kanıtlı (scratch/qc387_cleanup.py); kullanıcılar pasif.

## Sonuç (2026-12-21, HEAD 053d201 / 19.0.1.3.387)

### KRİTİK (koşullu) — canlı reprodükte
Lot/serial takipli üründe kısmi transfer + backorder sonrası Close kilitlenir:
- Senaryo (E1b, NCR WHTR/NCR/26-00136): LotA 4 + LotB 4 return_stock; kısmi validate
  A2/B1 -> backorder INT/26-00072 (A2+B3, move_line'sız). Close -> Fault
  "Not enough stock for ... (lot AUDIT387-LOT-A) at WHTR/NCR Alanı." — oysa NCR
  lokasyonunda LotA=2, LotB=3 duruyor. Backorder elle validate edilince kapanıyor
  (kurtarma yolu var ama kullanıcıya söylenmiyor).
- Kök zincir: (1) backorder move'larında move_line yok -> pending anahtarı
  (ürün, False) `ncr.py:6946` -> kalan (LotA 2) kredilenmiyor; (2) Close tam-miktarlı
  top-up yaratıyor (`ncr.py:6985-6990` -> `_prepare_execution_picking:7693` tam qty
  move_line); (3) inventory guard `matiamobility_inventory/models/stock_move_line.py:197`
  on_hand(2) < line.quantity(4) -> ValidationError. Aynı `[:1]` deseni trim'de de var
  (`ncr.py:6995`). Düzeltme yönü (bu denetimde kod değişmedi): pending anahtarını
  move_line'sız backorder'da move'un kendi lot bilgisinden / move_line'ların tamamından
  kur; top-up move_line miktarını kalanla sınırlı yarat.

### MAJOR
- Yok (kritiğin dışında akış kilidi/mükerrer stok/mükerrer kayıt canlıda görülmedi;
  lot pinleme, backorder top-up kilidi olmadığında, scrap kısmi 4+2, split çocukları,
  çift-tık korumaları kanıtlı geçti).

### MİNÖR
1. Vendor fallback kapsama dışlaması (kod kanıtlı, legacy koşullu): `ncr.py:6540-6544`
   allowed kümesinde fallback supplier lokasyonu yok; `7635-7647` fallback varış
   `_add_done:6563` filtresine takılır -> done=0, Close döngüsü. Yalnız grandfathered
   bağımsız vendor transferi + property_stock_supplier boşken.
2. Overuse mesajı farklı UoM'de beklenti toplamını katlıyor (kapı doğru):
   `ncr_rework.py:1180-1212` kapı BOM UoM'ünde toplar; mesaj `1240-1263` (bom_line,uom)
   anahtarlı, her satırda tam beklenti -> görüntü şişer. Canlı E3 UoM satıra
   yerleşmediği için canlı doğrulanamadı; kod kesin.
3. MO close bypass chatter'ı çift/erken: `mrp_production.py:121-123` context yokken de
   notify_bypass=True -> ilk tıklamada not, wizard confirm'de tekrar. Gate doğru.
4. Print/qc_report boş bölüm gürültüsü: `qc_report.xml:60-66` boş Evidence listesi,
   `:29` koşulsuz Instruction, `:31-44` satırsız criteria başlığı; `ncr_report.xml:362-365`
   koşulsuz kapanış satırları (açık NCR'da boş tarih/kapatan/gün).
5. Print açıklığı: Karar Belgeleri'nde "NCR'ye Alma Hareketi" NCR adı basar (move adı
   değil); hurda satırında Hurda Emri top-up emri (SP/00038 qty2) işaretliyken Miktar
   satır toplamı (6) -> emir miktarıyla karıştırılabilir.
6. i18n: lint 0 hata/6 uyarı; `ncr_report.xml:146` "Auto-segregated at submit" tr.po'da yok.
7. Submit JS kapısı `detected_at_location`'ı listele­miyor (`ncr_gate.js:166-207`);
   alan required+default="warehouse" (`ncr.py:216-228`) olduğundan pratik kırık yok.

### Çürütülen eski şüpheler (kanıtlı)
- "Labor (min)" doğru: `ncr_rework.py:333-337` değer dakika; PDF'te 30,00 (dk) canlı görüldü.
- `origin_location_id` required + tüm yaratım yolları set ediyor (`ncr_line.py:162-169`);
  supplementary dışlama-2 ORM akışında tetiklenemiyor (legacy kolon NOT NULL değilse
  doğrulanamadı).
- Lot pinleme birincil yol doğru (`ncr.py:7693-7714`, lot bazlı `_execution_done_by_key:6571`);
  E2 aynı lot iki satır stok doğru, aynı closing_move iki satırda (baskı tekrarı yanıltıcı olabilir).
- Vendor return receipt akışı bu tur canlı kapatıldı (S1/S2, returnpk 403/407, closed).

### Senaryo özeti (geçti/tıkandı)
- S1 beş karar: geçti — return_stock (kısmi iddiası E1b'de ayrıca koşuldu), scrap kısmi
  4+2=6 kanıtlı (SP/00037+SP/00038), vendor_return closed, rework->return closed, split
  çocukları farklı kararlar (return+scrap) parent closed.
- S2 rework sonrası: scrap ✓ vendor ✓ split+çocuklar ✓ hepsi closed.
- S3/E1: KRİTİK yukarıda (401 elle backorder validate ile kapatıldı).
- S4 supplementary: geçti (yanlış-varış belgesi kapanışı hızlandırmadı, meşru pending
  sonrası closed; miktar-bazlı negatif kanıt zayıf).
- S5: seri ✓ lotsuz ✓ stoksuz create'te doğru hata ("Only 0 available ...").
- S6 çift tık: submit2/decide2/close2 reddi, picking 1->1, mükerrer yok.
- S7 roller: depo-only ACL reddi ✓ reporter back-to-draft reddi ✓ manager back-to-draft ✓
  depo job-start/finish reddi ✓ tech start/finish ✓ reporter decide reddi zinciri ✓.
- S8 PDF: 3 kayıt render + metin karşılaştırması ✓ (bölümler aşağıda).

### Form <-> çıktı farkları
- Bölümler tam: başlık, kaynak, parti satırları, containment, etki, karar+gerekçe,
  karar geçmişi (rework_round sütunu dahil), tamir işleri (lot->tamir lotu, işçilik dk),
  tüketilen parçalar, çocuk NCR (kod sayımı 6<->6; canlı çocuklu PDF render edilmedi),
  ana+ek kapanış belgeleri (ek hurda örneği canlı), kanıtlar (N/A), legacy (doğrulanamadı).
- Farklar: yukarıda MİNÖR 4-5; formda olup çıktıda olmayan önemli alan bulunamadı.
- qc_report colgroup yok (uyumsuzluk oluşamaz), thead'ler mevcut; ncr_report tüm
  tablolarda colgroup<->th<->td birebir (reviewer sayımı).

### Doğrulanamadı
- E3 farklı-UoM canlı mesajı (satıra Box UoM yerleşmedi); lotsuz+backorder Close yolu;
  legacy'li kayıt PDF'i; çocuk-NCR PDF bölümü canlı; origin kolon NOT NULL durumu;
  qc_plan inactive-arşiv RPC kenarı (UI yolu sorunsuz).

## Genel hüküm
Sistem olduğu gibi kullanılabilir; ÖNCE düzeltilmesi gereken tek madde KRİTİK:
lot/serial takipli kısmi transfer+backorder sonrası Close kilidi (E1b reprosu yukarıda).
Diğerleri MİNÖR (vendor fallback kenarı, overuse mesajı, chatter/PDF gürültüsü, 1 eksik tr.po).
Kod/DB değişikliği yapılmadı; staging AUDIT387 kayıtları kapatıldı, açık kayıt 0.
