# MO Sadeleştirme — Kilitli Plan (2026-11-12)

Durum: tasarım kilitli, implementasyon bekliyor. Kapsam: `matiamobility_manufacturing` (+ gerekirse küçük `mrp` view override). İki buton (Produce + Produce All) aynı kapıdan geçer.

## Kilitli kararlar (6/6)

1. **Planla/Başla gizli, akış Üret-merkezli.** Butonlar kullanılmıyor. Üret'e basınca arkada otomatik `action_confirm + button_start` çalışır; WO bitince `duration` geriye doğru yazılır (bitiş=şimdi, başlangıç=şimdi-süre). Planlama fazı sonra ele alınacak.
2. **Seri üretimi iki tip.** YYWWNN: o yıl+haftada 01'den başlar, doluysa bir üstü. TEKRMD mamul seri harfi ürün modelinden türetilir (örn. ürün kodundaki model eki). `lot_producing_ids` + `serial_text` validasyonları (`26J16B01`, `YYWWNN`) korunur, erken uyarı `@api.onchange` ile forma taşınır.
3. **Seçim formda kalıcı, rezerv Üret'te.** Lot/seri seçimi MO formundaki hamle satırına yazılır (Kaydet ile kalıcı, kapatıp dönünce devam). Stok rezervasyonu Üret'te toplu yapılır. Kural: kullanıcı seçimleri korunur; Uygunluk Kontrolü yalnız boş satırları doldurur, doluyu ezmez. Rezervasyonu Kaldır yalnız seçilileri çözer.
4. **WO sekmesi rol ayrımı.** Normal kullanıcıda Başlat + süre girişi pasif (readonly/gizli); yönetici kısıtsız. Süre girişi yalnızca Üret sonrası pencerede yapılır.
5. **Süre kuralı: her WO > 1 dk zorunlu.** WO'suz emirdeki manuel süre de aynı kurala tabi (tek alan > 1).
6. **Üret sıralı sert kontrol.** Sıra: rezerve eksik → mamul seri/lot eksik → standart Odoo uyarıları (eksik/fazla tüketim, backorder) → hepsi geçerse süre penceresi açılır. İlki takılan durdurur.

## Mimari (özet)

- `mrp.production` form override: Planla/Başla `invisible="1"`; Components list `limit` büyütülür (sayfalama fiilen kalkar); Lot/Seri sütunu `optional` olmadan hep görünür; hamle satırında lot dropdown `available_lot_ids` domaini + miktar-kadar seçim (mevcut wizard mantığı forma taşınır).
- `button_mark_done` override korunur ama küçülür: guard → standart uyarı zinciri → süre penceresi (WO satırları, her satır > 1). Tüketim lot yazımı + availability kontrolü Üret anında (`_check_availability`, `_assign_consumed_lots`Reuse).
- WO başlat/bitir+süre geri-yazımı: `wo.button_start()` → `button_finish()` → `write({'duration': v})` (native inverse timeline; azalışta en eski bloktan kırpılır — bitiş korunur).
- i18n: kaynak EN + `tr.po`; `lint_i18n.py` 0 hata olmadan push yok.
- Deploy: stored alan eklenirse push→Update→Upgrade peş peşe (HOT deploy-penceresi).

## Canlı geçit (2026-11-12, prod salt-okunur — GEÇER)

- `mrp.production` (id 846 `mrp.production.form`): header'da `button_plan` (`invisible="state not in ('confirmed','progress','to_close') or not workorder_ids or is_planned"`), `action_start` (`invisible="state != 'confirmed'"`), `action_confirm` (draft), `button_mark_done` x4 (Produce/Produce All, hammadeli/hammaddesiz), `action_assign` (Check availability), `do_unreserve`. Alanlar VAR: `lot_producing_ids` M2M stock.lot, `qty_producing`, `move_raw_ids` O2M, `workorder_ids` O2M, `product_tracking`, `show_produce(_all)`, `reservation_state`, `manual_duration` (custom, VAR).
- Components page anchor: `//page[@name='components']//field[@name='move_raw_ids']` → iç `<list editable="bottom">`. Lot sütunu: `<field name="lot_ids" widget="many2many_tags" optional="hide" ... column_invisible="not parent.show_lot_ids or parent.state == 'draft'" invisible="not show_details_visible" groups="stock.group_production_lot">` + iki `action_show_details` butonu (Details). Mamul lot anchor: `//field[@name='lot_producing_ids']` + `action_generate_serial` butonları (Generate Serial/Lot) + `action_clear_lot_producing_ids` (Clear).
- WO page anchor: `//page[@name='operations']//field[@name='workorder_ids']` (`context list_view_ref=mrp.mrp_production_workorder_tree_editable_view_mo_form`). WO form (id 815): header statusbar `blocked,ready,progress,done`; Time Tracking page `groups="mrp.group_mrp_manager"` zaten yöneticiye kapalı.
- `mrp.workorder`: `duration`, `duration_expected`, `state`, `working_state`, `is_user_working`, `date_start/date_finished`, `qty_producing/produced/remaining` VAR. `stock.move`: `quantity`, `picked`, `product_uom`, `move_line_ids`, `lot_ids`, `has_tracking`, `is_storable`, `show_details_visible`, `display_assign_serial`, `next_serial` VAR. `stock.move.line`: `lot_id`, `lot_name`, `quantity`, `picked`, `tracking`, `lots_visible` VAR. `stock.lot`: `name`, `product_id`, `company_id`, `product_qty`, `location_id` VAR (`active` YOK — domainsiz yaz).
- Kural: implementasyonda yeni model import'u YOK (yalnız mevcut + transient wizard sadeleşir); yine de şüpheli her alan yukarıdaki listeden seçilir, ezber alan YOK.

## Detay (uygulanacak iş)

### D1 — Header: Planla/Başla gizle (view-only)
- `views/mrp_production_views.xml`: `inherit_id=mrp.mrp_production_form_view` (id 846).
  - `<xpath expr="//button[@name='button_plan']" position="attributes"><attribute name="invisible">1</attribute></xpath>`
  - `<xpath expr="//button[@name='action_start']" position="attributes"><attribute name="invisible">1</attribute></xpath>`
  - Dokunulmaz: `action_confirm`, `action_assign`, `do_unreserve`, `button_mark_done` x4, `action_cancel`.
- Etki: kullanıcı akışı draft→(Üret'te oto-confirm)→confirmed/progress→done. `button_mark_done` guard'ı draft'ta `super()` yerine önce oto-confirm deneyecek (D6).

### D2 — Mamul seri: Oluştur + erken uyarı
- Mevcut `action_generate_serial` standart davranışı bizim formata UYMAZ → override edilir (`models/mrp_production.py`):
  - YYWWNN (TEKRMD-dışı takipli ürünler): `YY=str(year)[2:]`, `WW=iso_week` → prefix `YYWW`. LOT ise son iki hane sabit `00` (o hafta üründe genelde tek lot) → `YYWW00`; çakışırsa UserError (otomatik artmaz). SERİ ise `01`'den başlar, AYNI ÜRÜN + AYNI ŞİRKETTE o hafta max+1 (`01`..`99`; `99` doluysa UserError). Arşivli lotlar max'a DAHİL (isim çakışmasın).
  - TEKRMD (default_code TEKRMD% + serial tracking): `YY + ay-harfi(A-L) + gün + model-harfi + seq(01-99)`. Model harfi ürün kodunun son iki hanesinden: `01→A ... 08→H` (`chr(ord('A')+int(suffix)-1)`); suffix 01-08 dışıysa UserError (manuel istenir). Gün/seq o günkü AYNI ÜRÜN + AYNI ŞİRKET max'ından +1; `99` doluysa UserError.
- Erken uyarı: `lot_producing_ids` / `serial_text` yerine artık form alanı doğrudan kullanıldığından `@api.onchange` + mevcut `_validate_tekrmd_serial/_validate_ywwnn` reuse; uymayan girişte warning popup (kaydet engellenmez, Üret engellenir).
- i18n: tüm yeni metin EN + `tr.po`.

### D3 — Components: limitsiz liste + hep-görünür lot + kalıcı seçim
- Liste: `//page[@name='components']//field[@name='move_raw_ids']/list` → `limit="200"` (100 satır tek sayfa; 200 üstü MO yok denecek kadar az, performans kabul).
- Lot sütunu hep görünür: `//field[@name='lot_ids']` xpath ile `optional` kaldır + `column_invisible="not parent.show_lot_ids"` sadeleştir (draft'ta da görünür istenir → `parent.state == 'draft'` koşulu ATILIR) + `invisible="0"` + `readonly="0"` (seçim forma yazılır). `groups="stock.group_production_lot"` KALIR (lot grubuna kapalı kullanıcıda sütun zaten yok — "herkes" = lot yetkisi olan herkes).
- Kalıcı seçim: kullanıcı `lot_ids` (many2many_tags) + Details popup'ındaki `lot_id/lot_name` satırlarına yazar → standart Kaydet ile `stock.move.line`'a persist eder. Wizard'daki `available_lot_ids` domain mantığı Details popup'ında zaten var; form tarafına taşınmaz (kapsam freni). Kural kilitli (2026-11-12): `action_assign` (Uygunluk Kontrolü) dolu satırı ATLAR, yalnız boşu standart doldurur; `do_unreserve` standart + seçimi de KALDIRIR (lotlar boşaltılır). Üret hata önceliği: önce rezerve-eksik, sonra lot-eksik.
- Not: `product_uom` satırda değil `stock.move`'da (HOT); miktar kıyasları `compare` ile.

### D4 — WO sekmesi rol ayrımı
- `workorder_ids` listesi kullanıcıya readonly: `//page[@name='operations']` içine `groups` konmaz (sekme kalsın) ama Start/duration girişi için WO formundaki başlat butonları `groups="mrp.group_mrp_manager"` ile yöneticiye kapatılır (Time Tracking page zaten öyle — desen aynı).
- Süre girişi tek yer: Üret sonrası pencere (D6). WO sekmesinde kullanıcı süre yazamaz; yönetici yazabilir.

### D5 — Süre kuralı >1
- Slim wizard'daki her WO satırı `duration > 1` zorunlu (`float_compare(duration, 1.0) <= 0` → UserError). WO'suz MO'da `manual_duration > 1` aynı kural. Mesaj EN+TR.

### D6 — Üret: oto-confirm/start + sıralı guard + süre penceresi (DÜZELTİLDİ: slim önce, standart zincir sonra)
- `button_mark_done` yeni sırası (tek kayıt; çoklu `super()`):
  1. `state=='draft'` → `action_confirm()` (BOM'suz confirm sorusu standart kalır).
  2. Sıralı sert guard (hafif, kayıt yazmaz): rezerve görünürlüğü → mamul lot/seri doluluğu. Takılan burada UserError verir, wizard açılmaz.
  3. Slim wizard açılır (yalnızca `qty_producing` + WO satırları + `manual_duration`; Components/Byproduct input'u YOK — lotlar formda zaten seçili). QC banner + Open QC + `done+pass` kapısı KALKTI (kullanıcı kararı, 2026-11-12; QC kurulu olsa da Üret engellemez).
  4. Slim Confirm: ağır kontroller (`_check_availability`, rezerve-vs-lot, format) → `qty_producing` yaz + `set_qty_producing()` → açık WO'lar `button_start()` (ready ise) → süreler → `button_finish()` → `duration` write → mamul lot/seri + tüketim lot yazımı → SONRA `skip_produce_wizard` ile `super().button_mark_done()` (standart consumption/backorder/serial zinciri aynen kullanıcıya gösterilir).
  - Kısmi üretim notu (kilitli): 10 adetlik emirde 3 üretilirse ebeveyn WO üretilen 3 için kapanır (standart `button_finish`), kalan 7 backorder yavru MO'ya kendi WO'larıyla gider. WO-finish yasağı YOK; sıra `start→süre→finish` (süre yazılmadan bitirme yok).
- Fason (`subcontractor_id` set) bypass korunur. `skip_produce_wizard` context korunur.

### D7 — Test/doğrulama (staging)
- `py_compile` + XML parse + reviewer kritik-0 + `lint_i18n --strict` 0.
- Matris: 100-satır MO'da 5-10 lot seç→Kaydet→kapat→dön (duruyor mu) → Check availability (kullanıcınınki ezilmedi mi) → Üret draft'tan (oto-confirm çalıştı mı) → süre penceresi (0/1 blok, 2 geçiş) → WO `time_ids` geriye doğru mu → standart fazla-tüketim uyarısı hâlâ açılıyor mu → normal kullanıcıda Start/süre pasif mi.
- Prod Upgrade ayrı onaylı.

## Riskler ve açıklar (odoo-reviewer denetimi, 2026-11-12)

MUST-FIX (hepsi KAPANDI 2026-11-12):
1. D6 sırası düzeltildi: slim önce, standart zincir sonra. [KAPANDI]
2. TEKRMD: son-iki-hane 01→A...08→H; YYWWNN lot=YYWW00 sabit, seri=ürün+şirket bazında o hafta max+1. [KAPANDI]
3. WO sırası `start→süre→finish`; kısmi üretimde ebeveyn WO üretilen için kapanır, yavru kendi WO'suyla devam (yasak yok). [KAPANDI]
4. QC kapısı KALKTI (kullanıcı kararı). [KAPANDI]
5. Assign doluyu atlar/boşu doldurur; unreserve seçimi de kaldırır; hata önceliği rezerve→lot. [KAPANDI]

Öneriler: D1 `invisible="True"`; D3'te 100-satırlı MO'da render/Kaydet ölçümü + done'da readonly kapatma; D4'e server-side grup guard'ı veya "kozmetik" kabul notu; D5 `precision_digits=2`; D7 matrisine çift-tık/multi-select/backorder/iki-rol/iki-dil satırları. Kod/CE/ORM/güvenlik yönünden bulgu yok.
