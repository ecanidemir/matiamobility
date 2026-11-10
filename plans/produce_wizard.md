# Kontrollü Üretim (Produce Wizard) — Tasarım

Tarih: 2026-11-09 | Kapsam: yeni modül `matiamobility_manufacturing` | Durum: tasarım (fields_get GEÇER, implementasyon bekliyor)

## 1. Produce vs Mark Done (sorulan fark)

- 19'da formda gördüğün **Produce / Produce All** butonlarının ikisi de `button_mark_done` metodunu çağırır
  (`mrp/views/mrp_production_views.xml:189-193`, `models/mrp_production.py:2226`).
- Ayrı bir `mrp.product.produce` wizard'ı 19'da YOK (wizard klasöründe yalnız
  `backorder`, `consumption.warning`, `serials`, `split`, `change_qty` var).
- `button_mark_done` → `pre_button_mark_done` standart wizard zinciri:
  seri/lot eksikse `action_generate_serial`, tüketim sapması varsa
  `consumption.warning`, miktar eksikse `backorder` wizard'ı açar; sorun yoksa
  `workorder_ids.button_finish()` + `_post_inventory()` + `state=done`.
- Yani "Produce'a basınca wizard" = `button_mark_done` girişine kendi wizard'ımızı
  koymak demektir. `qty_producing` alanı + iş emri ilerlemesi kapanış miktarını belirler.

## 2. Kararlar (kullanıcı, 2026-11-09)

1. Süre: iş emri başına ayrı süre (wizard'da WO listesi + süre kolonu). Birim Odoo
   native **dakika** (`mrp.workorder.duration`, inverse `_set_duration` ile timeline'a işler).
2. Lot: **mamul + tüketilen** ikisi de zorunlu (tracking'li ürünlerde).
3. Modül: yeni `matiamobility_manufacturing` (`depends: mrp, stock`).
4. Kısmi üretim serbest (her produce'da süre+lot istenir, backorder standard açılır);
   QC planı varsa `done+pass` check olmadan kapanış engellenir.
5. Tek MO'da 50 adet dahil her miktar aynı wizard ile üretilir (S5 çoklu-seri
   destekler). Liste-çoklu-seçim (birden fazla MO'yu tek tıkla kapatma) kapsam DIŞI:
   wizard tek MO'ludur, çoklu seçimde `UserError` ile teker teker yönlendirilir.
6. Stok yetersizse sert duruş: ihtiyaç > elde ise Confirm engellenir
   (hangi ürün/konum/miktar mesajda yazar). Nihai güvence `matiamobility_inventory`
   negatif-stok bloğudur (validate anında).
7. Seri/lot formatı (kullanıcı, 2026-11-09): TEKRMD mamullerde `26J16B01`
   deseni (YY + ay A-L + gün 01-31 + model A-H + sıra); diğer takipli
   ürünlerde 6 haneli `YYWWNN` (hafta 01-53). Uzunluk dışı giriş yasaktır.
   Wizard başında takip tipi + beklenen format banner ile gösterilir.

## 3. fields_get geçidi (2026-11-09, prod salt-okunur — GEÇER)

Script: `scratch/fg_produce_gate.py` (repo'ya girmez, scratch gitignore'da).

- `mrp.production` (120 alan): `lot_producing_ids` M2M stock.lot,
  `qty_producing` / `qty_produced` / `product_qty` float,
  `workorder_ids` O2M mrp.workorder, `product_tracking` selection,
  `state`, `duration` / `duration_expected` float (header = WO toplamı),
  `move_raw_ids` / `move_finished_ids` / `move_byproduct_ids` O2M,
  `show_produce` / `show_produce_all`, `production_group_id` M2O mevcut
  (not: `procurement.group` yok ama `mrp.production.group` VAR — karıştırma).
- `mrp.workorder` (59 alan): `duration` float (inverse var),
  `duration_expected`, `finished_lot_ids` M2M, `qty_produced` / `qty_producing` /
  `qty_production`, `state`, `product_tracking`.
- `mrp.production.backorder` + `backorder.line`, `mrp.consumption.warning` mevcut.
- `stock.move`: `picked` bool, `quantity` float, `product_uom` M2O (line değil);
  `stock.move.line`: `lot_id` M2O, `quantity`, `picked`.
- `product.product`: `tracking` selection (none/lot/serial).
- HOT dersleri uygulandı: `product_uom` line'da YOK, ezber alanla kod YOK.

## 4. Kapsanan senaryolar

| # | Senaryo | Wizard davranışı |
|---|---------|------------------|
| S1 | Basit MO (WO yok, takipsiz) | Miktar + tek "Süre (dk)" (özel MO alanına) + tüketim onayı |
| S2 | Rotalı MO (1..N WO) | WO satırları: operasyon, beklenen, **gerçekleşen dk** (zorunlu, >=0). WO `duration` inverse ile yazılır |
| S3 | Fason MO (`subcontractor_id` set) — KAPSAM DIŞI | Fason MO formunda Produce butonu YOK (header statusbar'a indirgenmiş, `mrp_subcontracting/views/mrp_production_views.xml` — canlı teyitli); kapanış giriş fişi (receipt) ile olur. Wizard override'ı `subcontractor_id` set ise wizard açmadan `super()`'a bırakır |
| S4 | Mamul lot takipli | `lot_producing_ids` zorunlu (mevcut seç veya yeni ad); 50 adet tek lot ile üretilebilir (standart `lot` davranışı: `action_generate_serial` lot'ta 1 lot yaratır) |
| S5 | Mamul seri takipli (1..50 adet) | `serial_text` her satıra 1 seri (N satır = N adet); `len(seriler) == qty_producing` zorunlu; mükerrer + mevcut-lot-reuse kontrolü standart `_parse_serial_numbers` deseniyle; `qty_producing` yazıldıktan sonra `set_qty_producing()` çağrılır |
| S6 | Tüketilen lot/seri | **Move-line bazında** satır (move değil): her line'da `lot_id` zorunlu; seri bileşende adet>1 ise birim başına ayrı line açılır; lotsuz line kapatılamaz |
| S7 | Yan ürün (byproduct) | Liste gösterilir, miktar düzenlenebilir (standart `_mark_byproducts_as_produced` öncesi) |
| S8 | Kısmi üretim | `qty_producing < kalan` serbest; her turda süre+lot istenir; standart backorder wizard'ı zincirlenir |
| S9 | Tüketim sapması | Wizard `picked/quantity` yazar; sapma varsa standart `consumption.warning` arkadan açılır (bypass YOK) |
| S10 | BOM'suz MO (`move_raw_ids` boş) | Standart confirm zaten sorar; wizard miktar+süre+mamul lot ile devam eder |
| S11 | QC planı var | `matiamobility.qc.check` `done` + `verdict=pass` yoksa Confirm engellenir (wizard'da durum + QC'ye link); backorder child MO kendi check'ini ister |
| S12 | Kilitli/draft/done/cancel | Wizard açılmaz (guard: state confirmed/progress/to_close, qty>0; `product_uom_id.compare` ile sıfır kontrolü) |
| S13 | Stok yetersiz (S1-S12 hepsi) | Confirm öncesi sert availability kontrolü: her `(ürün, konum)` için ihtiyaç vs `stock.quant.quantity` toplamı (`child_of`); yetersizse `ValidationError` + ürün/konum/elde/ihtiyaç detayı; nihai güvence inventory bloğu |
| S14 | Seri/lot formatı + erken uyarı | Wizard başlığı: takip tipi + beklenen format + örnek banner. TEKRMD mamul (`default_code` TEKRMD% — 4 ürün, hepsi serial, FG kategorisi; kod-bazlı kural, kategori değil): `^\d{2}[A-L]\d{2}[A-H]\d{2}$` (8 hane; gün 01-31, sıra 01-99). Diğer takipli mamul: `^\d{6}$` + hafta 01-53 (örn 264001). Mamul tarafında seçilen + yeni tüm girişler doğrulanır; uzunluk/dağılım dışı `ValidationError` (TR mesaj + beklenen desen). Tüketilen taraf format MUAF (tedarikçi lotları serbest, yalnız varlık zorunlu — S6) |

## 5. Mimari

- Yeni modül `matiamobility_manufacturing` 19.0.1.0.0, AGPL-3,
  `depends: mrp, stock` (+QC opsiyonel: `matiamobility_qc`'ye depends YOK —
  model varlık kontrolü `ir.model` ile, modül yoksa QC bölümü atlanır).
- `mrp.production` extend:
  - `manual_duration` float (WO'suz MO'ların el süresi, dk) + `_inherit` içinde
    `button_mark_done` override: `subcontractor_id` set ise veya context'te
    `skip_produce_wizard` varsa direkt `super()` (fason formda Produce butonu
    zaten yok — wizard yalnız normal MO'larda açılır); tek kayıtta wizard,
    çoklu seçimde `UserError`.
  - Bu desen Produce/Produce All/liste aksiyonu hepsini tek kapıdan geçirir;
    view xpath'e gerek kalmaz (19 `invisible` helper'larıyla oynamadan).
- Wizard `matiamobility.manufacturing.produce.wizard` (TransientModel):
  header `mo_id`, `qty_producing` (default kalan, her miktar; 50 dahil), ürün/birim;
  `line_ids` (WO: `wo_id`, `duration_expected` readonly, `duration` required —
  wizard anında WO'lar henüz `done` değildir; `super()` içindeki `button_finish()`
  kapatır. Bitmiş WO süresi de teknik olarak yazılabilir ama wizard akışında
  gerekmez. `duration` inverse'i Odoo native timeline mantığıdır: artışta yeni blok
  bitişi ≈ şimdi (çakışırsa son bloğun ucuna eklenir), azalışta en eski bloklardan
  kırpılır — başlangıç geriye kayar, bitiş korunur);
  `consumed_line_ids` (**move-line**: `move_line_id`, `product_id`, `qty`, `lot_id`,
  `new_lot_name`; seri bileşende birim başına satır);
  `lot_producing_ids` M2M + `new_lot_name` (lot tracking) + `serial_text` (serial,
  N satır = N adet); `byproduct_line_ids`; `qc_status` + `manual_duration` (S1)
  + availability özeti (S13).
- Confirm sırası (tek transaction):
  1. Guard (tek kayıt — çoklu seçimde `UserError`; state, `compare` ile qty>0,
     şirket) + QC kontrolü (`'matiamobility.qc.check' in self.env` ile modül
     yoksa atla; plan varsa `done+pass` şart).
  2. S13 availability: ihtiyaç vs quant; yetersizse `ValidationError`.
  3. `qty_producing` yaz → `mo.set_qty_producing()` (move-line üretir + seride
     miktarı lot sayısına zorlar) → WO süreleri (`done/cancel` hariç
     `wo.write({'duration': v})`) → mamul lotları (S14 format doğrulaması ÖNCE:
     TEKRMD regex / YYWWNN regex + aralıklar; `stock.lot` create'te
     `name+product_id` zorunlu, mükerrer standart desenle) → tüketim move-line
     lotları (format muaf, varlık zorunlu) → byproduct miktarları.
  4. `mo.with_context(skip_produce_wizard=True).button_mark_done()` çağrılır;
     dönen standart wizard (backorder/consumption/serial) aynen kullanıcıya gösterilir.
     Context bayrağı standart wizard'ların `dict(ctx)` kopyasıyla korunur
     (backorder `action_close/backorder`, consumption `action_confirm` — canlı
     kaynakla teyitli), döngü yapmaz.
- Güvenlik: TransientModel ACL (`ir.model.access.csv`), grupsuz (üretim yetkisi MO üzerinden).
- i18n: kaynak EN, el yazımı `.po` YOK (export ile sonra — HOT tr.po dersi).
- Deploy notu (HOT stored-alan): `manual_duration` stored alandır — kod restart ile
  upgrade arası pencerede kullanılmaz; push → panel Update now → Upgrade peş peşe yapılır.

## 6. Doğrulama (sırayla)

1. `py_compile` + XML parse + `odoo-reviewer` (kritik 0 hedefi).
2. Staging: panel Update now → Apps Update List → Install → senaryo matrisi:
   S1 takipsiz/WO'suz, S2 çok-WO süre, S4 lot, S5 seri **50 adet (N satır=N adet,
   mükerrer + count eşleşme)**, S6 tüketim lotsuz engel (seri bileşende birim-satır),
   S8 kısmi+backorder zinciri, S11 QC'siz engel + QC-pass geçiş, S3 fason form
   wizard'sız geçiş (Produce butonu yok — `super()`), **S13 stok-yetersiz engel** (bileşen kuantı düşürülmüş kopya MO ile),
   **S14 format**: TEKRMD geçerli `26J16B01` geçiş + ay-`M`/model-`Z`/gün-`32` blok + 7-hane blok;
   YYWWNN geçerli `264001` geçiş + 5-hane/harf blok; tedarikçi tüketim lotu kabul,
   çoklu-seçim `UserError` negatifi.
3. Negatif stok bloğu (`matiamobility_inventory`) ile çakışma teyidi
   (tüketim validate anında blok ayakta; wizard S13 ile aynı `(ürün, konum)` dili).
4. Prod kurulum + veri yazımı ayrı onaylı (proje kuralı).

## 7. Kalan açıklar (implementasyonda kapanacak)

- `manual_duration` raporu: ilk fazda MO formunda salt-okunur alan (canlı-arch
  xpath anchor'ı implementasyonda alınacak — HOT xml-ezber); maliyet etkisi YOK.
- Süre birimi UI'da "dk" (saat değil — Odoo native ile birebir).
- Manifest `data` sırası + ACL satırları + `<list>` kullanımı + `compare` kıyasları
  + chatter özeti (süre+lot+qty tek satır) implementasyonla birlikte review_checklist'e eklenecek.
- Test iskeleti: `tests/__init__.py` + `test_*.py` (TransactionCase), throwaway DB
  reçetesi `--test-enable --test-tags /matiamobility_manufacturing`, N>0 kapısı.

## 8. Staging sonuçları (2026-11-10, scratch DB `scratch_mfg` — prod YOK)

- Senaryo matrisi `scratch/mfg_scenarios.py` **11/11 PASS** (rollback'li, iz bırakmaz):
  S1 takipsiz 2-birim+manuel süre, S2 seri adet-uyumsuzluğu engel + düzeltme geçiş,
  S3 TEKRMD `26J16B01` geçiş + ay-`M` blok, S4 stok-yok sert duruş, S5 WO süresi
  sıfır-engeli + 45 dk yazımı, S6 kısmi üretim → backorder wizard zinciri + child
  MO kapanış, S7 lot-takipli mamul + kısa-lot blok, S8 rezerve seriler prefill +
  düşürme/değiştirme blokları, S9 boş hatta elle seri, S10 QC kapısı blok → check
  `done+pass` → geçiş, S11 EN/TR alan adları (`Üretilecek Miktar`, `Manuel Süre (dk)`).
- Modül testleri: `matiamobility_manufacturing: 9 tests` PASS, exit 0
  (kalan çeviri uyarıları QC modülünden, manufacturing temiz — validator `env._` dersi).
- S10 notu: scratch DB'de `matiamobility_qc` kurulu değildi (`KeyError`); scratch'e
  `-i matiamobility_qc` kuruldu (scratch-only, staging verisine dokunmaz).
- Prod kurulum + veri yazımı ayrı onay bekliyor.
