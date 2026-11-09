# SO Kapanış — Staging Birebir (2026-11-07)

> Kapsam: 13 taslak SO, staging (`test-matia`) only. Prod'a dokunulmadı.
> Kaynak: Odoo 15 salt-okunur (`MATIA_*`), hedef staging XML-RPC.
> İlke: her yazma öncesi `fields_get`, 19 ezber kalıp yok, her bulgu kanıtlı.

## 1) Karşılaştırma (15 vs 19, fields_get'li)

- `sale.order`: `currency_id/pricelist_id/payment_term_id/date_order` iki tarafta var;
  `commitment_date` iki tarafta var (hepsi False).
- `sale.order.line`: 15 `tax_id` + `product_uom`, 19 `tax_ids` + `product_uom_id`
  (fields_get ile kanıtlı, sürüme göre okundu).
- Sonuç (düzeltme sonrası, `scratch/so_compare.py`):
  13/13 `state=sale`, şirket US, para/liste eşleşiyor, tarih birebir,
  satır adet/fiyat/vergi birebir (14 satır: 13 SO + SO/23-00007'de 2 satır).
- Beklenen ID farkları (gerçek fark değil): partner/liste/para ID'leri farklı DB'de
  farklıdır, isimler aynı (`US Demo / Matia` vb). USD liste ismi farklı ama eşleşme
  doğru: 15 `Pricelist USD (USD)` -> 19 `Price List (USD)` (PLMAP).

| 15 SO | Ürün x adet @ fiyat | 19 durum |
|---|---|---|
| SO/23-00007 | TEKRMD07 1x$1 + TEKRMD03 0x$0 (teslim 1) | birebir (sıfır satır id 1935 eklendi) |
| SO/23-00025 | TEKRMD03 1x$1 | birebir |
| SO/24-00006 | TEKRMD03 1x$17398.8 | birebir |
| SO/26-00008 | TEKRMD03 1x$34998 | birebir |
| SO/26-00028 | TEKRMD06 1x$18279.17 | birebir |
| SO/26-00032 | TEKRMD06 1x₺31199 (TRY) | birebir |
| SO/26-00060 | TEKRMD03 1x₺1 (TRY) | birebir |
| SO/26-00067 | TEKRMD02 1x₺36198 | birebir |
| SO/26-00070 | TEKRMD02 1x₺36198 | birebir |
| SO/26-00071 | TEKRMD02 1x₺36198 | birebir |
| SO/26-00072 | TEKRMD02 1x₺36198 | birebir |
| SO/26-00076 | TEKRMD02 1x₺36198 | birebir |
| SO/26-00077 | TEKRMD07 1x₺30999 | birebir |

Vergi: 13 SO'da da boş iki tarafta (dağılım SO 31/3 + boş/646 ile tutarlı).

## 2) Onaylı düzeltmeler (staging, 3 kalem)

1. **Tarih (onay: evet):** 19 `date_order` onay tarihiydi (06-07 Kas 2026),
   15 gerçek tarihlerine çekildi (13/13 ok, `scratch/so_fix.py` A).
2. **Kirli satır (onay: 15'teki gibi):** SO/23-00007 TEKRMD03
   (adet 0, teslim 1, fiyat 0) 19'da düşmüştü; 15'teki gibi 0-adet satır
   eklendi (19 satır id 1935, ürün 173, Units 1, vergi boş).
3. **Fiş numarası (onay: aynı numara, dikkatli):** 19 yeni `WHUS/OUT/26-00001..13`
   (assigned) -> 15 numaralarına döndü (2 faz: temp -> hedef, 13/13 ok):
   23-00008, 23-00039, 24-00011, 26-00007, 26-00032, 26-00039, 26-00074,
   26-00083, 26-00087, 26-00088, 26-00089, 26-00091, 26-00092.
   Dikkat adımı: tek çakışma `WHUS/OUT/26-00007` temp fazıyla aşıldı;
   hedef dışı çakışma yok (tek hit kaynağın kendisiydi).
   Sayaç: `SLC Sequence out` (id 24) `number_next=1` -> **93**
   (max 92, yoksa 7. fişte çakışırdı). IST sequence'a dokunulmadı.

## 3) Kanıt / tekrar

- `scratch/so_compare.py` (fields_get + 13 SO satır satır + kirli veri + TEKRMD03 + fişler)
- `scratch/so_pick.py` (15: 1 done + 7 cancel + 5 confirmed; 19: 13 assigned)
- `scratch/so_detail.py` (sıfır satır tam detay + clash taraması)
- `scratch/so_fix.py` (tarih 13 + sıfır satır + 2-faz rename)
- `scratch/so_seq.py` + sequence write (24 -> 93)

## 4) Prod

- Prod'a yazılmadı. Sıradaki: kullanıcı göz kontrolü sonrası prod planı ayrı onaylı.

## 5) Fiş durum farkı (kullanıcı sorusu üzerine, 2026-11-07)

- Soru: `WHUS/OUT/23-00008` 19'da assigned (hazır), 15'te done (kapandı) — neden?
- Neden: 19 fişleri taze açık taleptir (taslak SO onaylanınca doğdu);
  15 fişleri tarihtir (teslim/iptal geçmişi). Aynı numara aynı sevkiyat demek
  DEĞİLDİR; numara referanstır, içerik farklıdır. Kanıt (`scratch/so_fisdiff2.py`):
  - 15 `WHUS/OUT/23-00008` done: TEKRMD03 x1 teslim + TEKRMD07 x1 iptal (bölünmüş).
  - 19 `WHUS/OUT/23-00008` assigned: TEKRMD07 x1 rezerve (açık talep).
    TEKRMD03 sıfır-satır move doğurmaz (doğru).
- 13/13 fişte durum farklı (15: 1 done + 7 cancel + 5 confirmed; 19: 13 assigned).
  Açık olan 5'inde (confirmed->assigned) aynı numara birebir anlamlı;
  kapanmış 8'inde numara yalnız referanstır.
- Karar (kullanıcı): numaralar aynı kalır — arşiv/mukayese numarayla yapılır.
  Kural: 19 = açık talep, tarihçe 15'te. Depoya brifing: numaraya değil
  state + move içeriğine bakılır. Eşleştirme origin (`SO/...`) + bu tablodan yapılır.

| Fiş | 15 state | 19 state |
|---|---|---|
| WHUS/OUT/23-00008 | done | assigned |
| WHUS/OUT/23-00039 | cancel | assigned |
| WHUS/OUT/24-00011 | cancel | assigned |
| WHUS/OUT/26-00007 | cancel | assigned |
| WHUS/OUT/26-00032 | cancel | assigned |
| WHUS/OUT/26-00039 | cancel | assigned |
| WHUS/OUT/26-00074 | cancel | assigned |
| WHUS/OUT/26-00083 | cancel | assigned |
| WHUS/OUT/26-00087 | confirmed | assigned |
| WHUS/OUT/26-00088 | confirmed | assigned |
| WHUS/OUT/26-00089 | confirmed | assigned |
| WHUS/OUT/26-00091 | confirmed | assigned |
| WHUS/OUT/26-00092 | confirmed | assigned |

## 6) Eksik 4 SO (kullanıcı sayımı üzerine, 2026-11-07)

- Bulgular (`scratch/so_count.py`, `so_missing.py`): 15'te 166 (163 sale + 3 cancel),
  19'da 162'ydi. 15 sale state'i teslimattan sonra da `sale` kalır;
  19'da karşılık: 13 gerçek açık (sale) + kapanmışlar iptal kabuk (cancel).
- 4 eksik ve sebebi: SO/22-00003 (sale, TEKRMD04 teslimli+done — ürün 19'da
  varyantsız düştüğü için arşiv scripti atlamış), SO/24-00012 + SO/26-00048 +
  SO/26-00050 (15'te cancel — script yalnız sale/done alıyordu).
- Onaylı düzeltme (`scratch/so_fix2.py`, staging): 4'ü iptal kabuk olarak eklendi
  (id19 474-477), 15 numarasına döndü, loga eklendi. TEKRMD04 varyantı 19'da
  mevcutmuş (id 169, arşivli) — varyant açmaya gerek kalmadı. SO/26-00048'in
  ortağı kendi US şirketi olduğundan şirket ortağı (id 6) kullanıldı.
- Tasarım kararı (onaylı): kapanmış SO'ların done fişleri 19'a taşınmaz
  (stok hareketi doğurur); iptal kabuk + origin yeterlidir, stok sayımla gelecek.
  Örnek: SO/26-00075 15'te teslimli (1/1) + fişi done (WHUS/OUT/26-00090);
  19'da iptal kabuk (satır var, fiş yok) — tasarım gereği.
- Final: 19'da 166 (153 cancel + 13 sale), isimler 166/166 birebir, log 13+153,
  log-dışı 0. Not: 15 canlı olduğundan sayılar kayar; kullanıcının "153"ü eski
  arşiv sayımıdır (şimdi 153 cancel ile tutuyor).

## 7) TEKRMD02 seri sorusu (2026-11-07)

- Soru: 15'te SO'da görünen seri no 19'da yok — ayar eksik mi?
- Bulgular (`scratch/so_serial2.py`, `so_serial3.py`): ayar EKSİK DEĞİL.
  tracking: 15 `serial` = 19 `serial` (fields_get'li). Tip: 15 `product`
  (Storable) -> 19 `consu` (Goods) — 19'da storable tipi YOK, doğru eşleşme.
  Seriler: iki tarafta da 100 kayıt, isimler birebir (örn 26J02B01 19'da id 3159).
- Fiş gerçeği: 15'in 4 TEKRMD02 fişinde (26-00087/88/89/91) zaten move.line YOK
  (confirmed, boş); 26-00083'teki tek satır iptal (TEKRMD03 + 26J02B01).
  19'da 5 fiş assigned, lot boş — taze talepte normal (depo henüz seri seçmedi).
- Sonuç: düzeltme yok. Seri, stok sayımı + fiş toplamada seçilecek.

## 8) Envanter Takibi boş (2026-11-07, ekran görüntüsü üzerine)

- Bulgu: 19'da 1157 şablonun TAMAMINDA `is_storable=False`; 15 karşılığı
  storable olan 1089'unda açılmalıydı (`scratch/so_storable.py`).
  tracking'de sapma YOK (0), tip eşleşmesi doğru (19'da storable tipi yok).
- Onaylı düzeltme (`scratch/so_storable_fix.py`, staging): 1089 write ok,
  19 dağılım True 1089 / False 68. TEKRMD02: serial + storable ✓.
  Kuant 0 olduğundan güvenli; 13 fişin move'u assigned kaldı (stok yok,
  toplamada seri seçilecek).
- Prod tekrarı: `scripts/migrate_from_15/m2_products.py` vals'e
  `"is_storable": t.get("type") == "product"` eklendi (py_compile temiz).

## 9) Seri sayım yolu (2026-11-07)

- Sayılar: 15'te 3951 lot + 8653 nonzero kuant; 19'da 3948 lot + 0 kuant.
  Lot master taşındı (3 düşen taşınmaz ürünlerin), eksik olan kuanttır.
- Sayım günü: Envanter → Fiziksel sayım → satır başına ürün + lokasyon +
  lot/seri + adet → Onayla → kuant oluşur, lot stoğa bağlanır.
  Seri takiplide her seri ayrı satır (adet 1). Sonrası: 13 açık SO fişinde
  seri seçilip toplanır.
- Örnek (SO/26-00075): 15'te teslim edilen cihaz 26J26B01 (WHUS/OUT/26-00090
  done). Lot 19'da var (id 3166, kuantsız — cihaz müşteride, doğru).
  Kabuk note'una referans yazıldı (id19 326, stok etkisi yok).
  Genelleme (tüm kapanmış serili SO'lar) kullanıcı kararında bekliyor.

## 10) Seri referansı tümüne + açık-kapalı kesin mutabakat (2026-11-07)

- Karar: seri notu TÜMüne İngilizce; kapanmış/devam etmeyen 19'da açık görünmeyecek.
- Seri notu (`scratch/so_serial_all.py`, staging): 15'te seri-takip teslimli
  satırı olan 149 SO'ya İngilizce note yazıldı (149/149 ok, 0 fail).
  Format: `Delivered serial(s) in Odoo 15: <b>KOD: seri</b> (FİŞ, done)`.
  Örn SO/26-00075: TEKRMD02 26J26B01; SO/23-00007 (açık): TEKRMD03 16B08A06R.
  Teslimsiz 17 SO'da note yok (doğru).
- Açık-kapalı mutabakatı (`scratch/so_recon.py`, taze veri): isimler 166=166,
  eksik yön yok. 19'daki 13 `sale`ün 13'ü de 15'te kalan talepli (kalan=1);
  yanlış-açık YOK. 15 `sale` state'i teslimattan sonra da kalır; 19'da
  150'si iptal kabuk (148 seri-notlu + 2 serisiz), 3'ü 15'te de cancel.
- SO kısmı kapandı: sayım 166/166, satır/tarih/seri birebir, prod'a dokunulmadı.

## 11) Fişi iptal 7 SO kapatıldı (2026-11-07)

- Soru: SO/26-00067 15'te fiş iptal ama 19'da açıktı — neden? Kural gereği:
  satır teslimsiz (0/1) → açık talep sayılmıştı; fiş iptali siparişi kapatmaz.
- Karar (kullanıcı): fişi 15'te iptal 7 SO ölü talep → 19'da iptal.
  `scratch/so_cancel7.py`: 7/7 SO cancel + fişleri cancel (stok etkisi yok,
  kuant 0). 19 dağılım: 160 cancel + 6 sale.
- Kalan 6 açık (23-00007 + 26-00070/71/72/76/77): 15'te fiş done(1) +
  confirmed(5), gerçekten açık. Kural netleşti: fiş iptal + teslimsiz =
  ölü talep (iş kararı), fiş confirmed/done + kalan = açık.

## 12) SO/23-00007 da kapatıldı (2026-11-07)

- Neden açıktı: TEKRMD07 satırı teslimsizdi (0/1). Ama 15'teki tek fiş done,
  TEKRMD07 move'u iptal edilmiş, backorder yok, devam eden operasyon yok
  ($1 demo satır, US Demo/Matia, 2023). Kural genişletildi: fiş done/cancel
  + devam eden operasyon yoksa = ölü talep.
- 19'da iptal edildi (SO id 175 + fiş WHUS/OUT/23-00008 cancel); seri notu
  korundu (TEKRMD03: 16B08A06R). 19 dağılım: 161 cancel + 5 sale
  (26-00070/71/72/76/77 — 15'te fiş confirmed, gerçekten açık).

## 13) Final denetim TR/US (2026-11-07, `scratch/so_final_audit.py`)

- Şirket: TR 13 / US 153 iki tarafta aynı. İsimler 166=166, eksik yok.
- Alanlar: şirket/ortak/para/tarih/vade 0 fark; satır adet+fiyat 0 fark;
  vergi 0 fark; note kapsama 149/149 (teslimsiz 17'de note yok, doğru).
- Liste 166 "fark" = gösterim artefaktı: kayıtta `Price List` / `Pricelist TRY`
  doğru, dropdown görünen ad para kodunu ekler (`Price List (USD)`); para
  alanı 0 farkla teyitli.
- Satır-sayısı 10 farkın tamamı kural-dışı drop: `Delivery_001` nakliye
  satırları (9 SO) + kodsuz satırlar (24-00025, 26-00037; 22-00003'ün varyant
  kodu boş ama ürün eşleşti). Aktarım-dışı kurallar gereği doğru.
- Sonuç: taşınmayan KALMADI (kural-dışı hariç), taşınan DOĞRU.
