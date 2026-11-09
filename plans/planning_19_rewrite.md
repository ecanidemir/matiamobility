# planning_19_rewrite — matiamobility_planning (Odoo 19)

> Kaynak: `C:\work\20-projects\odoo\matia\matia_stock_planning` (Odoo 15, salt-okunur).
> Hedef: `matiamobility_planning` (Odoo 19 CE), bu worktree'de izole (`planning-19` branch).
> Kural: **push YOK**, main'e merge YOK, prod taşıma oturumuyla temas YOK.

## Kapsam (kullanıcı kararı 2026-11-08)

- Tümü: capacity + procurement plan + product cost + web quote + count/capacity sheet + export.
- Yeni modül adı: `matiamobility_planning`.

## Kaynak envanter (ölçüldü)

- `models/stock_planning.py` 1046 satır — `matia.stock.planning` (AbstractModel, stored field yok).
- `models/matia_procurement_plan.py` + `_rfq.py` + `_release.py` + `mpp_release_common.py` — plan/RFQ/release.
- `models/matia_product_cost.py` — costs (AbstractModel).
- `models/purchase_*.py`, `stock_picking_batch_docno.py`, `price_override.py` — küçük inherit'ler.
- `controllers/`: `main.py` 73 + `count_sheet.py` 157 + `capacity_sheet.py` 271 (saf stdlib) + `product_cost_export.py` 346 + `procurement_export.py` 2019 (xlsxwriter) + `web_quote.py` (public).
- `static/src/js/stock_planning.js` 1334 (Owl1 AbstractAction) + `product_cost.js` + `procurement_plan.js` + `export_popup.js` 187 + 3 QWeb xml + 2 scss.
- `views/`: 3 client action + menüler; `security/ir.model.access.csv` 12 satır.

## 19 farkları (HOT + skill)

- `tree` YOK (`list`), `attrs/states` YOK, `web.assets_qweb` YOK (Owl2 component), `ir.access.csv` YOK (`ir.model.access.csv`), `_sql_constraints` YASAK (`models.Constraint`), Owl1 YOK (Owl2 + `registry.category('actions')`), `uom.category`/`category_id`/`uom_type` YOK (19'da `factor`+`relative_*`), `product.template.type` = `consu/service/combo`.
- Hardcoded `company 1/2`, BOM `preferred_id` (1766/1737/1738/1736), `WHTR/WHUS` string eşleşmesi 19'da çözülecek (isimle çözüm, ID gömme yok).
- Stored alan yok (capacity/cost AbstractModel) → deploy-penceresi riski yok. Stored alan eklenirse HOT kuralı işletilir.
- `xlsxwriter` manifestte `external_dependencies` olarak deklare edilecek (kaynakta yoktu, fallback CSV vardı).

## Model adı kararı

- Yeni teknik adlar (`matiamobility.*`), eski adlar taşınmaz (JS zaten Owl2'den yazılıyor):
  - `matiamobility.planning.capacity` (eski `matia.stock.planning`)
  - `matiamobility.procurement.plan` / `.line` / `.price.override`
  - `matiamobility.product.cost` (eski `matia.product.cost`)
- Controller route'ları aynı path'le korunur (`/matia_stock_planning/...` → `/matiamobility_planning/...` yeni path; eski path'e gerek yok).

## Fazlar

- [x] Faz 0: plan + iskelet (manifest, security, menu, capacity.py saf helper'lar). Bu commit.
- [x] Faz 1: capacity backend portu (2026-11-08, worktree): `get_capacity_planning_data`, `get_sub_bom_details`, `get_count_sheet`, `search_tree` + `_cap_*` helper'lar; isimle BOM cozumu, dinamik sirket cozumu; `py_compile` temiz.
- [x] Faz 2a: kucuk modeller (2026-11-08, worktree): price_override (`models.Constraint`), release_common (saf), purchase_watcher (`@api.ondelete`), subcontract_auto, batch_docno; `py_compile` + release_common davranis testi temiz.
- [x] Faz 2b-helpers: `procurement_helpers.py` (2026-11-08): 30 helper portu (isimle BOM, dinamik sirket, `category_id` yok, 6'li load_pools); saf-fonksiyon testleri 15'le birebir.
- [x] Faz 2b-plan/1: alanlar + kopya + compute + giris/create + slot + line (2026-11-08).
- [x] Faz 2b-plan/4: full tree + search + supplier + MO + fiyat/override (2026-11-08): `procurement_fulfill.py` + `procurement_prices.py`; `py_compile` temiz. Plan backend TAMAM (RFQ/release/cost kaldi).
- [x] Faz 2c-RFQ/release (2026-11-08): `procurement_rfq.py` + `procurement_release.py`; `py_compile` temiz; `subtype_xmlid` kaldirildi, cleanup helper tasinmadi.
- [x] Faz 2c-cost: product cost (2026-11-09): `product_cost.py`; sirket dinamik, property/kur fail-safe; staging rev isareti yok; `py_compile` temiz. BACKEND TAMAM.
- [x] Faz 3a: kucuk controller'lar (2026-11-09): `capacity_sheet.py` (birebir) + `capacity_export.py` + `count_sheet.py` + `cost_export.py`; route'lar 19 adiyla; `py_compile` + csv smoke temiz.
- [x] Faz 3b: birlesik procurement export (2026-11-09): `plan_export.py` (2019 satir, birebir port); `py_compile` + saf-fonksiyon testleri temiz.
- [x] Faz 3c: web_quote IPTAL (2026-11-09, kullanici karari) — public fiyat sayfasi 19'a tasinmayacak; dosya silindi, import kaldirildi. FAZ 3 TAMAM.
- [x] Faz 4a: capacity Owl2 (2026-11-09): `capacity.js` + `capacity.xml` (state-driven expand/search/sort/export, orm+notification servisleri); scss birebir; `node --check` + XML temiz. Export simdilik capacity-only direkt POST (popup 4d'de).
- [x] Faz 4b: cost Owl2 (2026-11-09): `cost.js` + `cost.xml` (Cost sekmeli agac + Prices sekmeli CRUD/filtre/CSV roundtrip, confirm diyalogu); `node --check` + XML temiz. Action/menu kaydi Faz 5'te.
- [x] Faz 4d: export popup + scss (2026-11-09): `export_dialog.js` + `export_dialog.xml` (Dialog servisi, 3 sayfaya bagli: capacity/cost/plan tum modlar + slot toplama/restore); procurement scss eklendi; 4x `node --check` + XML temiz. FAZ 4 TAMAM.
- [x] Faz 5: view/menü/security + reviewer (2026-11-09): 3 client action + Planning menüsü, count sheet şablonu (route'lar 19), 12 satır ACL; odoo-reviewer 4 kritik buldu → düzeltildi (controllers importu, route çakışması, `matia.stock.planning` artığı, JS modül başlığı) + slot mesajı. `py_compile` + 7 XML + 4 JS temiz.
- KALAN (ayrı onay gerekir): staging kurulum + `fields_get` teyitleri (`uom_po_id`, `product_uom`, `qty_produced`, `ir.property.fields_id`, `res.currency.rate.company_id`, `move_type`, `message_post` varsayılan subtype, XML otomatik-yükleme), tr.po üretimi, canlı `fields_get` + smoke.
- [x] Derin denetim turu-2 (2026-11-09, 5 subagent): guvenlik (K1 bilincli ret — 15 kullanici kurali + menu notu; K2/K3/U1 bilincli ret — 15 parity; K4 fix, K5 write-guard genisletildi, S-U3 chatter yazari, S-U4 fail-closed, S-U6 browse yardimcisi), frontend (F-K1 token threading, F-K2 expanding/generation guard'lari, F-K3 slot kilidi, F-K4 cost guard, F-K5 error+retry, F-K6 bos-cocuk guard, F-U1 unmount, F-U3 index'li t-key, F-U4 cache cap, F-U5 _loading, F-U6 await), matematik (M-K1/K2 parse yardimcisi, M-K3/M-K4 USD guard'lari, M-K5 eps birligi, M-U1 None/0 ayrimi, M-U4 float parse, M-U7 order/company tercihi), girdi-dogrulama (dict/isinstance guard'lari + 400'ler + row cap'ler) ve hata-yonetimi (rollback'li UserError'lar, PO/MO link guard'lari, export restore+failed, FX log'lu 0) uygulandi. `py_compile` + 4x `node --check` + 7x XML temiz.
- ACIK KARAR cozuldu (2026-11-09, kullanici): fiyat duzenleme + plan rebuild tum ic kullanicilara ACIK kalacak (15 kurali). Guard eklenmedi.
- [x] Derin denetim turu-5 (2026-11-09, 6 subagent, sayfa bazli yeni mercekler): state-makinesi (H1 search re-apply, H2 recursive sort, H3 orphan cozumu, H4 export keep-map, H5 expandAll guard, H6 EN etiketler; U1 cache-key, U2 timeout temizligi, U3 expanding kilidi, U4 no-match mesaji; P1 chunk, P2 nodeIndex, P3 qty>0, P4 loc memo, P5 walk-kisaltma), cost veri-akisi (H1 refresh, H2 `_po` adlandirma + docstring, H4 `_t` importu, O1/O3/O4 temizlik; H5 canli corr, H6/H7 invalid/save bildirimi), plan yolculuklari (H1 release_state, H2 dirty bandi, H3 slot onay, H4 canli sort, H5 collapse-filtre, H6 Math.max, H7 tooltip; T-O4 showChildren birlestirme; P1 bulk read, P3 ovr aktarma, P5 scoped override), tab2/3 yetki matrisi (H1 yanlis metin, H2 guard+notify, H3 admin gizleme, H4 no-currency, H6 M2M kilit, H7 iptal disi, H8 rozet+route+H12 No-order, H9 isimli toast, H10 updatable listesi, H11 via-RFQ, U5 cancel; O1/O2/O3/O4/O5/O6 temizlik), export esdegerlik (H1 grup adi, H2 CSV format, H4 bos-hucre, H5 `_fmt_last2`, H6 canon union, H7 cap, H8 NaN, H10 skipped, H11/H12/H13 doc+fallback, O1/O2/O4 temizlik), altyapi (H1 xlsxwriter karari: beyan TUTULDU, kurulum oncesi `pip show xlsxwriter` teyit edilecek; O1/O2/O4 temizlik). Bilincli tutulanlar: K1/K2 fiyat+rebuild acikligi (kullanici karari), coverage make-satirlari dahil, H3 para-birimi etiketi, combined-tekli format farki (15 parity), P1-P2 agir union + `_last_buys` limit + toplu write + liste sanallastirma (davranis riski, staging olcumu). `py_compile` + 4x `node --check` + 7x XML temiz. Push yok, canli temas yok.
- [x] Derin denetim turu-3 (2026-11-09, 6 subagent, sayfa bazli): ~70 bulgu uygulandi.
  Kritik (davranis bozan): capacity export route yanlisi (cost_only/cost_slots birlesik route'a yonlendirildi), plan Planned/Est sutunlari (rowNet/rowEst), expandAll derinlik kaybi (recursive attach), slot-degisim search sizintisi, H3/H4 currency guard'lari, No-order etiketi, save double-check, NaN guard'lari.
  Guvenlik: release write guard genisletildi (M2M dahil), confirm/release `try/except` + anlamli hata, intent-dogrulama merkezi yardimci, coverage domain daraltma.
  Saglamlik: token threading (3 dosya), expanding/generation guard'lari, slot kilidi, error+retry, bos-cocuk guard, unmount temizligi, t-key index, subCache cap, _loading guard'lari, dialog await.
  Matematik: parse yardimcisi, FX/try, USD yoksa raise, eps birligi, create float, order/company tercihi, copy M2M sifirlama.
  Girdi: isinstance guard'lari, 400 mesajlari, 5000 cap'ler, bulk id dogrulama.
  Performans: sirket/UoM/FX cache'ler, needs_per_top + explode bulk okuma, override aktarma, coverage product filtresi, deque, findNode index, chunk'li expandAll, tekli lookup yerine bulk read.
  Bilincli birakilanlar (15 parity / not): H2 t-model (mevcut desen calisiyor), H3 unknown-currency sablonu, H5 make-coverage (15 ile ayni), H13 product_id onceligi (kod ustun), P1/P2 union (riskli refactor, staging olcumu gerekli), capacity `total_stock_qty` kaldirildi, `_np_txt`/`fields` importu silindi.
  Erteelenen agir isler (davranis riski, staging olcumu sart): cost_slots union patlatma, `_last_buys` limit/sayfalama, toplu write, liste sanallastirma, cost expandAll'a tek bulk endpoint. `py_compile` + 4x `node --check` + 7x XML temiz. Push yok, canli temas yok.
- [x] Derin denetim turu-6 (2026-11-09, 5 subagent, daha once bakilmayan mercekler) + staging smoke (20/25 -> duzeltmeler):
  Kablolama: TAMAM (9 dosya/9 desen, 6 template/6 t-name + 3 t-call, 3 action/3 tag/4 menu, render id + 7 route eslesmesi, 5 model/5 ACL, depends eksiksiz, data sirasi + scss `**` genisletildi).
  Kontrat (4 HATA duzeltildi): capacity `notify` helper eksikti (crash maskeleme); tree export Est sutunu sifirdi (`rowEst` ile dolduruldu); capacity_only/cost_only zarfi yanlisti (live tabloya dusuyordu, `capacity_payload` eklendi); startup `release_state`/`can_create_docs` uretmiyordu (summary'e eklendi). 3 olu metot silindi.
  Guvenlik (2 HATA): 400'e `mode` yansimasi (text/plain statik metin); portal'a tum sudo metotlar acikti (`_planning_require_internal` tek noktada). Uyarilar: slot sahipligi yok (not), sinirsiz plan (dusuk risk, not), str(exc) generic yapildi, XLSX formula self-only (not).
  Upgrade (2 HATA): `ir.sequence` kaydi YOKTU (MPP fallback + isim cakismasi; data/sequence.xml eklendi); copy() ismi sifirlamiyordu (sequence + '(copy)' fallback); price.override copy guard eklendi.
  Canli sema (19): `uom_po_id` YOK + `product_uom`->`product_uom_id` (supplierinfo/PO-line/BOM-line/production) tum okuma/yazma siteleri duzeltildi; `procurement.group` YOK (MO grubu kaldirildi, origin baglar); `ir.property` YOK (std artik with_company/allowed_company_ids ile okunuyor, canli dogrulandi); `mrp.bom.code` VAR (yanlis alarm), route_ids/purchase_ok/seller_ids VAR (yanlis alarm), `move_type` stock.move'da VAR (fulfill'deki procurement.group'indi, kaldirildi).
  Staging tam yesil (2026-11-09, smoke3 26/26 + MO 109/109): rebuild/explode/supplier-assign/RFQ(1 created)/override/slot/release-preview/exportlar + MO create(109, WHTR/MO/26-00529+ bicimli) + tumu silindi, iz yok. Ek duzeltmeler: `stock.location.route`->`stock.route`, supplierinfo `name`->`partner_id`, `_plan_summary` override imza esitligi (2-arg/3-arg flaky TypeError), MO `date_planned_start`->`date_start`, kaldirilan `_onchange_*` cagrilari silindi + yarim MO cleanup, fail-closed canAdmin. Tum loglar mem0+errors-log'da.
  Dogrulama: `py_compile` + 4x `node --check` + 7x XML temiz. Push yok, canli temas yok.

## Doğrulama (her faz)

- `py_compile` + XML parse (HOT ihlali erken yakalama).
- Şüpheli alan: `fields_get` ile doğrula (ezber yasak).
- Review: `@odoo-reviewer` salt-okunur denetim (büyük diff'lerde).
- Staging kurulum + push: SADECE kullanıcı onayıyla, bu worktree'den değil main'den planlanır.
