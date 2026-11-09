# PO Satır ↔ MO Dönüşüm — Tasarım

Tarih: 2026-11-09 | Kapsam: `matiamobility_purchase` | Durum: tasarım (canlı şema doğrulaması bekliyor)

## 1. İstek

- PO satırındaki fason ürün (taslak veya onaylı PO) son anda içeride üretilmek istenirse:
  tek butonla ürünü PO'dan çıkarıp bağlı RES emirlerini iptal edip aynı miktarla MO açmak.
- Ters yön: MO üzerindeki butonla MO'yu iptal edip aynı ürün/miktarla PO açmak.

## 2. Kararlar (kullanıcı, 2026-11-09)

1. **Sadece untouched zincir:** `done` hareket / teslimat / üretim varsa buton engeller,
   önce manuel iade/iptal gerekir.
2. **Taslak MO + BOM yoksa engelle:** yeni MO her zaman taslak açılır; normal BOM
   bulunamazsa buton hata verir.
3. **Tedarikçi: önce eski PO, yoksa wizard:** MO bir fason zincirden geldiyse eski
   tedarikçi/fiyat kullanılır, yoksa wizard (tedarikçi + fiyat + tarih) açılır.
4. **Boş PO iptal edilir:** taşınan satır son satırsa PO `button_cancel` ile iptal olur.

## 3. Standart zincir (arka plan)

- PO onayı (`purchase`) fason satır için otomatik yaratır: RES fişleri
  (`Stock → Subcontracting`, `origin = PO adı`) + fason ÜE (`mrp.production`,
  hammadde = RES, mamul = taşeron konumu) + giriş fişi (mamul → stok).
- Mevcut modül zaten `origin = PO adı` üzerinden RES buluyor
  (`matiamobility_purchase/models/purchase_order.py:128-148`).
- Yeni butonlar aynı zinciri tersine çözer; Odoo'nun kendi `action_cancel`
  basamaklarını kullanır (el ile `state` yazmak YOK).

## 4. Mimari

- Her iki buton da `matiamobility_purchase` içinde (`depends: purchase, stock, mrp` Mevcut).
  Yeni modül YOK.
- `purchase.order.line`: "İçeride Üret" (satır seviyesi).
- `mrp.production`: "Fasona Ver" (sadece normal ÜE'de görünür).
- Ortak yardımcı: BOM bulma (varyant-önce, sonra şablon — mevcut `_get_x_subcontract_missing`
  deseninin aynısı), UoM dönüşümü (`_compute_quantity`, HALF-UP), çift-yönlü chatter
  bağı (PO ↔ MO linkleri, origin referanslı).
- Denetim izi: onaylı belge satır/fiç **silinmez**, `cancel` ile bırakılır. Gerçek silme
  yalnız taslak PO satırında (`unlink`).

## 5. Akış A: PO satırı → MO

1. Guard: satırın fason BOM'u (`type=subcontract`) var mı? Yoksa engelle.
2. Guard (purchase PO): satırda `qty_received > 0` ise engelle; bağlı RES'te `done`
   move varsa engelle; fason ÜE'de `qty_produced > 0` ise engelle.
3. İptal sırası (tek transaction): fason ÜE `action_cancel` → artık RES fişleri
   `action_cancel` → giriş (receipt) move'ları `action_cancel`.
4. PO satırı: taslak PO'da `unlink`; onaylı PO'da satır DB'den silinemez
   (Odoo standardı) — satırın move'ları iptal edilmiş olur, chatter'a
   "iç üretime taşındı, teslim alınmayacak + MO linki" düşer.
   PO'da başka satır kalmadıysa PO `button_cancel`.
5. Yeni MO (taslak): ürün + miktar (satır UoM → ürün UoM çevrilir), `bom_id` =
   normal BOM (yoksa adım 1'de zaten engellenmişti), `origin` = PO adı,
   şirket/depo PO'dan. Otomatik onay YOK.

## 6. Akış B: MO → PO

1. Guard: MO normal ÜE mi (fason ÜE değil)? `qty_produced > 0` veya hammadde
   `done` varsa engelle.
2. MO `action_cancel` (ham/mamul move'lar Odoo basamağıyla iptal olur).
3. Tedarikçi: MO `origin` bir PO adına işaret ediyorsa o PO'nun
   `partner_id` + ürün `supplierinfo` fiyatı; yoksa wizard sorar.
   Fason BOM (`type=subcontract`) yoksa engelle.
4. Yeni PO her zaman **taslak**: satır = ürün + miktar (MO UoM → alış UoM),
   fiyat supplierinfo/wizard'dan. Onayı kullanıcı verir — onay zaten standart
   fason zinciri (RES + fason ÜE) yaratır. Chatter çift-yönlü bağlanır.

## 7. Kenar durumlar

- Çok satırlı onaylı PO'da tek satır taşınır; diğer satırlar ve fişlerine dokunulmaz.
- Birden fazla normal/fason BOM varsa: tekse otomatik, çoksa wizard'da seçim
  (faz-1'de çoklu-BOM engelle + mesaj da kabul edilebilir — implementasyonda karar).
- Eşzamanlılık: `assigned` fişlere dokunan işlem yok (mevcut `Eksikleri Gönder`
  kuralıyla aynı); cancel Odoo kilidiyle atomik.
- Negatif-stok bloğu (`matiamobility_inventory`) etkilenmez (MO açma stok
  hareketi yaratmaz; RES validate anında çalışır).

## 8. Doğrulama (sırayla)

1. Staging `fields_get`: `purchase.order.line` (`move_ids`, `qty_received`,
   `product_uom_id`), `stock.move` (`is_subcontract`, `production_group_id`,
   `origin_returned_move_id`), `mrp.production` (`product_id`, `product_qty`,
   `qty_produced`, `state`, `origin`, `bom_id`, iptal metodu),
   `mrp.bom` (`type`, `product_id`, `product_tmpl_id`, taşeron alanı),
   `stock.picking` (`origin`, `state`). HOT: ezber alanla kod YOK.
2. `py_compile` + manifest import + `odoo-reviewer` (kritik yok hedefi).
3. Staging senaryoları: taslak PO → MO; onaylı untouched tek-satır PO → MO;
   onaylı çok-satırlı PO'da tek satır; guard'lar (done RES / üretilmiş MO /
   BOM'suz / tedarikçisiz); ters yön + wizard; boş-PO cancel; chatter bağları.
4. Prod kurulum + veri yazımı ayrı onaylı (proje kuralı).

## 9. fields_get geçidi (2026-11-09, staging salt-okunur — GEÇER)

- Scriptler: `scratch/fg_conversion_gate{,2,3,4,5}.py` (repo'ya girmez, scratch gitignore'da).
- Tüm modeller PASS: satır (`move_ids`, `qty_received`, `display_type` selection,
  `state` selection — satır-içi butonda çıplak `state` kullanılabilir);
  PO `state` draft/sent/to approve/purchase/cancel; move
  draft/waiting/confirmed/partially_available/assigned/done/cancel;
  ÜE `subcontractor_id` (fason ayrıştırıcı) + state
  draft/confirmed/progress/to_close/done/cancel; BOM type normal/phantom/subcontract.
- Düzeltmeler: `product.supplierinfo`'da `product_uom` YOK → PO satırına ÜE'nin
  `product_uom_id` yazılır; `product.template`'te `uom_po_id` YOK;
  üretim tipi kodu `mrp_operation` (canlı); `ir.ui.view.xml_id` stored değil
  (name+model+type ile aranır); PO formda `order_line` INLINE `list`
  (ayrı tree view miras alınmaz — buton `//field[@name='order_line']/list` içine).
- Zincir kanıtı: fason ÜE `origin` = giriş fişi adı → fiş `origin` = PO adı
  (WHTR/SBC/26-00692 → WHTR/IN/26-00180 → PO/26-00150, MTP).
- Denetim: `odoo-reviewer` 3 kritik buldu (satır-ötesi cancel sızıntısı,
  draft dalda ölü kayıt, şirketsiz BOM) → üçü kapatıldı + teyit turunda
  1 ek NameError (`fields` importu) yakalanıp düzeltildi. Hüküm: push verilebilir.

## 10. Staging test (2026-11-09, 8/8 GEÇER — iz kalmadı)

- Kurulum: pull + `odoo-bin -u matiamobility_purchase --stop-after-init` (CLI, servis
  stop/start), 1.2.0 `installed`, servis `active`. 2 view hatası yolda düzeltildi:
  (a) `subcontractor_id`'yi view'da kullanmak `-u`'da ParseError verdi (kısmi
  registry — bkz errors-log `u19-partial-registry-depends`); (b) gerçek çözüm
  `depends += mrp_subcontracting` oldu, görünürlük doğrudan alanla.
- Senaryolar (`scratch/test_conversion_staging.py --write`, ürün M2S1WN01):
  A taslak-PO→MO (WHTR/MO/26-01878 taslak, satır silindi);
  B onaylı-PO→MO (WHTR/MO/26-01879 taslak, SBC/26-00700 + RES/26-00359 +
  IN/26-00183 cancel teyitli, boş PO cancel);
  C1 MO→wizard (eski PO yoksa wizard); C2 wizard→PO (PO/26-00159 taslak
  3.0x100.0 supplierinfo fiyatıyla, MO cancel); D guard (BOM'suz satırda Fault).
- C2 ilk denemesi `_convert_to_subcontract_po`'yu RPC'den çağırdı → underscore
  metotlar remote çağrılamaz (beklenen Odoo davranışı); wizard üzerinden retest GEÇER.
- Temizlik: TEST-CONV/TEST-WIZ kaydı 0 (PO/MO/fiş), yetim zincir unlink ile silindi.

## 11. BOM otomatik kopya (2026-11-09, staging 5/5 GEÇER — iz kalmadı)

- Karar (kullanıcı): ilk kullanımda kopyala (yerinde çevirme YOK — Odoo operasyonlu
  BOM'u fasona çevirmeyi ValidationError ile yasaklar; PO onayı fason zinciri için
  vendor'un `subcontractor_ids`'inde olmasını şart koşar, yoksa sessizce normal giriş).
- `copy_bom_for_type` (common.py): bileşen birebir, operasyonlar fason hedefte
  ayıklanır, yan ürün fason kopyayı engeller, boş BOM engellenir, code `-FSN`/`-IN`
  (idempotent), `picking_type_id` fason kopyada bilerek boş (receipt tipiyle eşleşme
  şartı), `subcontractor_ids` vendor'lu, chatter çapraz bağlı. Çevirme yok, append-only.
- PO→MO: sub yoksa normalden fason kopya (PO partneri taşeron yazılır), normal yoksa
  sub'dan normal kopya; buton görünürlüğü `x_convertible_to_mo` (ikisinden biri).
  MO→PO: vendor önce (eski PO/wizard), sonra fason kopya `_convert` içinde.
- Planning: capacity resolver'lara `type=normal` filtresi (planning 1.1.0);
  explode type-aware olduğu için dokunulmadı. Gerekçe: id-sıralı seçim ileride fason
  BOM'u seçip kapasite yükünü sessizce sıfırlayabilirdi.
- Test (`test_bom_copy.py --write`, 5/5): M2C2HN06 normal→fason kopya (id 505,
  1 satır, vendor'lu, picking-bos) + PO onayı→SBC/26-00701 OTOMATİK (vendor eşleşme
  kanıtı); fason-only ürün (şablon 304) taslak PO→MO + normal kopya (operasyonsuz).
  Temizlik: TEST-COPY kaydı 0, kopya BOM'lar unlink ile silindi.
- Dersler: `u19-rename-deadlock` (store=False rename → deprecated alias şart);
  `supplier_rank` staging'de hep 0 (fatura göç dışı) → test vendor'ı supplierinfo'dan.
