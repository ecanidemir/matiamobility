# NCR kapanışı: "icra etme, doğrula" + izlenebilirlik sekmesi

Tarih: 2026-11-17
Modül: `matiamobility_qc`
Durum: uygulanıyor

## Amaç

1. **Kapat, hiçbir stok işlemi yapmaz.** Karar veren kişi ile icra eden
   (hurdayı yapan / iade transferini tamamlayan) kişi ayrıdır. Karar anında
   doğan belgeler **taslak** kalır; depo bunları Inventory'de tamamlar; NCR
   yalnızca "yapıldı mı?" doğrulamasıyla kapanır. Bugün hurda ve karar
   transferi kapanışta **otomatik** doğrulanıyordu (decider = executor).
2. İcra belgesi başka kullanıcı tarafından tamamlandığında NCR'a **chatter
   notu** düşer ve `execution_status` rozeti güncellenir (depoda biten iş
   NCR'da görünür).
3. **Closure & Traceability** sekmesi, kararın ürettiği tüm belgeleri
   gösterir: karar transferi, tedarikçi iade belgeleri, parti bazında ayırma
   hareketi / karar hareketi / hurda emri + durumları, tamir işleri, alt
   NCR'lar. Amaç: sonradan bakan kişi belge zincirini tek ekrandan sürebilsin.

Kullanıcı kararları (2026-11-17): (1) kural **tüm kararlara** uygulanır
(hurda + iç iade + tedarikçi iadesi + tamir); (2) iz sekmesi **parti + belge
listesi** derinliğinde.

## Kural

| Karar | Karar anında oluşan (taslak) | Kim tamamlar | Kapatma kapısı |
|---|---|---|---|
| `scrap` | satır başına 1 `stock.scrap` (kaynak: NCR lokasyonu) | depo (Scrap Orders → Validate) | her hurda emri `done` |
| `return_stock` / `rework` | 1 iç transfer (`return_picking_id`) | depo (transfer Validate) | transfer `done` |
| `vendor_return` (fiş akışı) | stok kaynağa döner + fiş chatter notu | depo (fişin Return akışı) | fiş iade kapsaması `done` |
| `vendor_return` (bağımsız) | 1 OUT transfer | depo | transfer `done` |
| `split` | alt NCR'lar | alt NCR'lar kendi akışında | tüm çocuklar `closed` + miktar mutabakatı |
| `track_stock=False` | belge yok (sökülen parça) | — | stok kapısı yok |

## Kod değişiklikleri

### `models/ncr.py`
- `action_close`: otomatik icra (`_close_scrap`, `_close_execution_picking`)
  kaldırılır; yerine `_prepare_missing_execution_documents` (eksik taslağı
  oluşturur, **çalıştırmaz**) + `_check_close_*` doğrulamaları çağrılır.
- `_close_scrap` ve `_close_execution_picking` **silinir** (ölü kod).
- `_close_split` → `_check_close_split` (saf doğrulama olduğu için ad
  düzeltilir; çağrı yerleri güncellenir).
- `_check_close_scrap` / `_check_close_execution` mesajları yönlendirici:
  hangi belgenin, nerede tamamlanacağı yazılır.
- Yeni alanlar:
  - `return_picking_state` (related) — transfer durumu.
  - `x_document_line_ids` (non-stored M2M) — Closure'daki salt-okunur parti
    belge listesi (aynı `line_ids` alanını ikinci kez render etmemek için).
  - `x_receipt_return_ids` (non-stored M2M) — fiş akışı iade belgeleri
    (`picking_id.return_ids`, iptal hariç).

### `models/ncr_line.py`
- `scrap_state`, `closing_move_state` (related) — listede durum kolonları.

### `models/stock_scrap.py` (yeni)
- `do_scrap` override: hurda tamamlanınca bağlı NCR'a chatter notu
  ("Scrap SP/0000x validated by X; NCR can be closed") + rozet recompute.
  Asla validasyonu bozmaz (try/except + `_logger.warning`).

### `models/stock_picking.py`
- `_action_done` genişletilir: `return_picking_id` ile bağlı NCR'lar için
  chatter + rozet; fiş akışı iadesinde de chatter notu.

### `views/ncr_views.xml`
- Closure & Traceability sayfası:
  - Üst grup: karar transferi + durumu, kapatma damgaları, metrikler, legacy.
  - "Vendor Return Documents" listesi (fiş akışı).
  - "Decision Documents" parti listesi (salt-okunur): ürün, lot, miktar,
    kaynak lokasyon, ayırma hareketi, karar hareketi + durumu, hurda emri +
    durumu.
  - Tamir işleri ve alt NCR listeleri (salt-okunur).

### `i18n/tr.po`
- Yeni alan/mesaj çevirileri; kaldırılan mesajların kayıtları silinir.

## Riskler / notlar

- Kapanış artık stok hareketi üretmediği için "karar verildi ama icra
  edilmedi" durumu kapanışta **hata** olarak görünür (istenen davranış).
- Eski (bu sürümden önce karar verilmiş) kayıtlarda taslak belge silinmişse
  kapanış onu yeniden oluşturur ama **çalıştırmaz**; kullanıcı depoda
  tamamlar. Tarihsel kayıtlar zaten `closed`.
- Rozet `store=True` ve `scrap_id.state` / `return_picking_id.state`
  bağımlılığı var; belge tamamlanınca ORM recompute eder, ek hook sadece
  chatter içindir.
- i18n kapısı: `python scripts/lint_i18n.py --strict` 0 hata.
- Stored alan yok → deploy penceresi riski yok (yine de `-u` şart).

## Doğrulama (staging, test-matia)

1. `WHTR/NCR/26-00042` (decided/scrap, taslak hurda hazır):
   - Kapat denemesi → **engellenir**, mesaj hurda emrini adıyla söyler.
   - Hurda Inventory'den elle doğrulanır → NCR'a chatter düşer, rozet
     "Hurdaya Ayrıldı" olur (ekran yenilenince).
   - Sonra Kapat → `closed`.
2. İç iade (`return_stock`) kararlı bir NCR: transfer doğrulanmadan kapatma
   engellenir; doğrulandıktan sonra chatter + kapanış.
3. Closure sekmesi: hurda emri / transfer / hareket linkleri tıklanabilir ve
   doğru kayıtları açıyor; alt NCR ve tamir işi listeleri dolu.
4. RPC ile kapatma denemesi (hurda taslakken) → aynı UserError.
