# pp-05 derin maliyet düzeltme — implementasyon planı (kısa)

Tarih: 2026-11-26 | Bilet: `pp-05-derin-maliyet-duzeltme` | Dal: `feat/pp-05-derin-maliyet` (taban `6dcb3b3`)
Tasarımın tamamı: `plans/purchase_price_after_receipt.md` §7 + §9.2/§9.3/§9.4 + §9.7 (uzman 21 madde).
Bu dosya yalnızca implementasyon kararlarını pinler; formüller §9.3'tedir, tekrar yazılmaz.

## Kararlar (ticket § + uzman ile birebir)

1. **Yeniden kullan, yeniden yazma:** havuz matematiği pp-04'ündür
   (`_pp04_line_real`, `_pp04_line_estimated`, `_pp04_net_received`,
   `_pp04_bill_lines`, `_pp04_check_scope`, PPV ürün/hesap/cüzdan helper'ları).
   pp-05 bunları çağırır; kopyalamaz.
2. **Çift-kayıt kilidi (iki yönlü):** pp-05 receipt cost satırları pp-04 ile AYNI
   adı taşır (`Price difference <order> <product>`), LC `description` etiketi
   `pp-05:<order>|...` ile başlar. `_pp04_booked_pool` iki öneki de sayar
   (3 satırlık genelleme + test); pp-05'in receipt-booked okuması da iki öneki sayar.
   Böylece pp-04↔pp-05 her sırada idempotent kalır.
3. **Sema değişikliği YOK:** iz = `stock.landed.cost.description` yapısal etiketi
   (`pp-05:<PO>|bills:...|mos:...`), kilit = `FOR UPDATE` (ham SQL, `_table`
   üzerinden, ID sırası). Bump 9.9→9.10 view/kod teslimi içindir (staging otomatik `-u`).
4. **Tek transaction, commit YOK** (uzman C5): receipt→B→C sırayla
   `compute_landed_cost()` + `button_validate()`; ara hata = tam rollback.
5. **Derinlik ≤ 2 + `visited_mo_ids`** (A→B→C; D kapsam dışı).
6. **Saf matematik ayrı modül** (`purchase_deep_cost_math.py`, odoo import'suz):
   kuruş-en-büyük-paya, taban-sığdırma, etiket kur/çöz, ağırlıklı ortalama.
   Yerelde `python3` ile gerçek red/green koşar; Odoo entegrasyonu staging'de.

## Akış (`action_process_price`, buton "Process Price" / "Fiyatı İşle")

1. `_pp04_check_scope()` (TR + confirmed) + şirket ön-koşulları:
   `anglo_saxon_accounting` False (şirket; True ise DUR),
   kilit tarihleri (`_get_user_fiscal_lock_date(journal)` + hard/purchase/tax;
   LC tarihi = son fatura `date`i, kilitli güne LC YOK).
2. Satır havuzu (pp-04 helper'ları): d × min(net alınan, net faturalı);
   kategori `average`/`fifo` + `periodic` + storable değilse satır atlanır
   (raporda listelenir); `currency.is_zero(pool)` ise bilgi mesajıyla çık.
3. `FOR UPDATE` kilidi: receipt move'ları + etkilenen ürünler (ID sırası).
4. FIFO yürüyüş (receipt done tarihinden, `search_read` date,id sıralı):
   MO-tüketimi→B; satış/teslimat→COGS (kayıt YOK); hurda (`scrap_id`)→fire (kayıt YOK);
   iade (`origin_returned_move_id`)→katman düşümü; sayım (`is_inventory`)→kuyruktan düşür,
   dağıtma; internal transfer/NCR-internal→yer değiştirme (yürüyüş DIŞI).
   Lotlu B: `move.line.lot_id` birincil, yoksa FIFO.
5. Receipt LC: TAM havuz − iki önekli booked = delta; delta ≠ 0 ise taslak LC
   (`by_quantity`; `remaining==0` ise atla) + `compute_landed_cost()`.
6. B LC'leri: MO başına tek LC + tek cost line (`by_quantity`; byproduct varsa
   `by_current_cost_price` + `cost_share`; `former_cost` toplamı 0 ise
   `by_quantity` + uyarı). Fason MO da kendi LC'sini alır (ayrı cost line).
   Açık MO'lar işlenmez, bilgi listesine yazılır. Unbuild'li MO kapsam dışı + uyarı.
7. C LC'leri: B-birim-ekstra × tüketilen B (byproduct paylaşımlı), aynı tek-LC kuralı.
8. Validate: receipt→B→C sırayla `button_validate()` (TEK transaction).
   Negatif delta serbest (core ters işler); sıfır-altı: sığanı uygula + uyar (katı blok YOK).
9. Chatter: havuz, korunan toplam, açık-MO/unbuild/atlanmış-satır listeleri; LC listesi action'ı dön.

## Testler (`test_pp05_deep_cost.py`, pp-04 fixture deseninin aynısı)

1. Örnek zincir: A 10@100→200 ⇒ receipt 1000, B +100, C +200, toplam korunur.
2. Kesim: receipt-öncesi MO/stok dokunulmaz (FIFO eski/yeni ayrımı).
3. Birim: mm / kg / adet + Ton→Kg çevrimi.
4. İade-sonrası ters: net-delta kadar ters LC (uzman A7).
5. Sıfır-altı: sığdır + uyar (blok yok).
6. Açık MO: işlenmez, listelenir.
7. Unbuild: kapsam dışı + uyarı.

## Kapılar

`lint_i18n --strict` 0/0 · `check_manifest_bump` temiz · `lint_error_log` temiz ·
py_compile + XML parse · matematik modülü yerel green · Odoo testleri staging'de (orchestrator).

## Açıklar (orchestrator/staging'e devredilen)

- O1: `_get_user_fiscal_lock_date` imzası + `target_model=mfg` anahtarı + `by_current_cost_price`
  davranışı staging `fields_get`/koşuda teyitlenecek (plan + odoo-reference 19.0'a dayanıyor;
  bu subagent'ta MCP yok, canlı doğrulama yapılamadı).
- O2: pp-04'ün `_pp04_line_covered` guard'ı pp-05 LC'sini de "kapsar" sayar (aynı pickings +
  latest bill) → pp-04'ün mesajı pp-05 sonrası ikinci basışta "validate et" der; sonuç doğru
  (yapılacak iş yok), mesaj pp-05'i adıyla anmaz. Kabul edilebilir; istenirse mesaj genelleştirilir.
- O3: `test_09` fason deseni pp-05 B-seviyesi fason testine şablon olacak; SBC MO bitirme
  helper'ı staging yeşiline göre sertleşecek.
