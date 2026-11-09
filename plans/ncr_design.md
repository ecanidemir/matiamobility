# NCR Tasarım (`matiamobility_ncr`) — v2 ISO 13485 uyumlu (ONAY BEKLİYOR, kod yazılmadı)

> Rev2 (2026-11-07): İlk tasarım + web araştırması (ISO 13485 §8.3/4.2.5/7.5.9/8.5.2, FDA QMSR §820.90, MDR FSCA/FSN) ile güçlendirildi.
> Girdi teyidi: `AGENTS.md` + `rules.md` + `HOT.md` + `plans/ncr_module.md` okundu.
> İlkeler: OCA/3rd-party YOK; infra-as-code (`noupdate="0"`); Odoo 15 kalıpları yasak; 19 API ezberden yazılmaz (`fields_get` şart); iki dilli TR+EN arayüz (kaynak string EN, `tr.po` tam çeviri, tüm kullanıcı metinleri `_()`); `res.config/settings` şişirme YOK; önce staging, sonra prod.

## 1. Kullanıcı kararları (v1'den taşınan, geçerli)

- Yaşam döngüsü: Taslak → İncelemede → Karar → Kapalı (+ sadece taslaktan İptal, ters transferli). Karar sonrası iptal yok.
- 5 karar: stoğa iade / tavizli kabul / hurda / tedarikçiye iade / yeniden işleme.
- Yetki: herkes raporlar, karar sadece NCR Manager.
- Kaynak: hareketin olduğu her yer + kaynaksız (sayım). Gelen + üretim öncelikli.
- Transfer: otomatik internal + kısmi + lot/seri. Depo başına sabit NCR alanı.
- Buton uyarısı + taslakta iptal; karar aşamasında iptal yok.
- Migrasyon: HTML parse + ham saklama + 193 ek.

## 2. ISO 13485 eşlemesi — v1'de eksik olanlar (web bulgusu)

| Madde | Şart (özet) | v1 gap | v2 karşılığı |
|---|---|---|---|
| 8.3.1 | Prosedür + tespit/belgeleme/ayırma/değerlendirme/bertaraf; değerlendirmede **soruşturma ihtiyacı + harici sorumlu tarafa bildirim**; kayıt: uygunsuzluğun niteliği + **değerlendirme + soruşturma + karar gerekçesi** (4.2.5) | Soruşturma/harici bildirim yok | §5.3 değerlendirme bloğu zorunlu |
| 8.3.2 (teslim öncesi) | 3 yol: **giderme / özgün kullanımı engelle / tavizle kabul** (gerekçe + yetkili onayı + mevzuat şartı; taviz kaydı + **onaylayan kimliği**) | Taviz gevşek ("etiketli iade") | §5.4 resmi taviz (gerekçe + onaylayan + müşteri/mevzuat kontrolü) |
| 8.3.3 (teslim sonrası) | Etkiye uygun aksiyon + kayıt; **her an devreye alınabilir advisory notice prosedürü** + kayıt | Teslim-sonrası dal yok | §9 teslim-sonrası dalı (müşteri/advisory/FSCA tetikleme) |
| 8.3.4 (yeniden işleme) | Dokümante prosedüre göre, **olumsuz etki değerlendirmeli**, **orijinal ile aynı onay**, sonra **kabul kriterine göre tekrar doğrulama**, kayıt (DHR'ye işlenir) | "Internal + talimat" denetimde düşer | §8 yeniden işleme alt-akışı (talimat + olumsuz etki + tekrar doğrulama + DHR linki) |
| 4.2.5 / 7.5.9 | Kayıt kontrolü + **çift yönlü izlenebilirlik** (hammadde→cihaz, cihaz→bileşen/koşul), UDI/parti/seri, dağıtım kaydı, saklama süresi | UDI/DHR/dağıtım linki yok | §5.6 izlenebilirlik + §11 saklama |
| 8.5.2/8.5.3 | Düzeltici/önleyici: kök neden, ihtiyaca göre orantılı aksiyon, **olumsuz etki doğrulaması**, **etkinlik gözden geçirme** | NCR→CAPA eşiği yok | §10 CAPA adaylık + referans alan (modül v2) |
| Denetim bulguları | Zayıf use-as-is gerekçesi, kayıp saha etkisi analizi, kayıtsız taviz, advisory yok, NCR-CAPA kopukluğu = sık 483/major | — | Aşağıdaki zorunlu alanlar + raporlar |

Kaynaklar: ISOFAC §8.3 özeti, KelseyQMS 8.3.1–8.3.4 metni, MedDeviceGuide NCR şablon §§1–9, Advisera 8.3.3 advisory, Normgrid/ISO13485Expert UDI+DHR, Tecurat 8.5.2 altı şart.

## 3. Yaşam döngüsü (v1 + değerlendirme kapısı)

```
draft → submitted ──► decided ──► closed
  │         │             │
  │         └─► draft     └─► (hareket hatası: decided'da kal)
  └─► cancelled   (geri gönderme, sadece manager)
```

- State aynı (kullanıcı onayı korunur). **Değişiklik:** `submitted`'ta karar butonu, §5.3 değerlendirme bloğu tamamlanmadan açılmaz (şiddet + risk + soruşturma kararı + harici bildirim kontrolü + dağıtım etkisi). Denetçiye "değerlendirmesiz karar yok" kanıtı.
- Durum geçişleri + duruma göre zorunlu alanlar **server-side** denetlenir (`write` override / constrains; arayüz `readonly` tek başına yetmez — API/import bypass önlemi). `unlink` kapalı kayıtta engelli; silme yok, arşiv `active=False`.
- `submitted`'a düşünce NCR Manager grubuna otomatik aktivite atanır (`mail.activity.mixin`; karar kuyruğu beklemez).
- `decided`: karar + gerekçe + onaylayan dolu, hareket icra edilmemiş.
- `closed`: hareket/link + kapanış onayı; kayıt kilitli (manager dahil). Düzeltme yeni NCR ile.
- Fiziksel ayırma kanıtı: NCR konumu + NCR etiket basımı (NCR no'lu) — ayırma prosedürün parçası.

## 4. Yetki (v1 + imza kimliği)

- v1 matrisi aynen. Ek: her karar/değerlendirme/kapanışta **ad + unvan + tarih** (onaylayan kimliği §8.3.2/4.2.5 şartı). Odoo'da `decider_id` + `decide_date` + chatter tracking = imza karşılığı (e-imza modülü yok, v2 dışı).
- Taviz + hurda + tedarikçi iade + yeniden işleme kararını sadece manager verir; raporlayan `submitted` sonrası salt-okunur.

## 5. Model (genişletilmiş — sekmeli form)

### 5.1 `matiamobility.ncr` başlık — Sekme A: Tanımlama
- `name` (sekans `NCR/2026/0001`), `state`, `decision` (5 + boş), `company_id`, `warehouse_id`, `ncr_location_id`, `source_location_id`, `source_type`, `picking_id`, `production_id`, `move_id`/`move_line_id` (fields_get ile doğrulanacak).
- `reporter_id`, `report_date`, `detected_at_location` (gelen/iç/üretim/son/final/saha — MedDeviceGuide §2).
- `spec_not_met` (karşılanmayan şart/çizim/paragraf — örn. "çapaksızlık"), `defect_description` (Html, nesnel), `corrective_proposal` (opsiyonel).
- **Kanıt (raporlayan yükler, karar verici bakar):** NCR başına sınırsız `ir.attachment` (fotoğraf/PDF/ölçüm/test dosyası). Formda Sekme A'da "Kanıtlar" bölümü (resim önizlemeli liste + chatter eki); karar verici kararı vermeden önce yazı + tüm kanıtları aynı ekranda görür. Karar sonrası kanıt ekleme kapanır (kilit); sonradan gerekirse yeni NCR açılır. 15'ten gelen 193 ek de aynı yapıya taşınır (`res_model/res_id` ile NCR'ye bağlı, inline resimler `legacy_html` içinde korunur).

### 5.2 Sekme B: Muhafaza (containment)
- Otomatik transfer bilgisi (kaynak→NCR, miktar/lot), `segregated` (bool, NCR konumu kanıtı), `containment_actions` (dağıtımı önleme notu).
- `distributed_affected` (dağıtılmış ürün etkilendi mi? E/H + kapsam) — Evet ise §9 dalı zorunlu.

### 5.3 Sekme C: Değerlendirme (manager, karar öncesi zorunlu) — ISO çekirdeği
- `severity`: kritik / majör / minör (ölçek onayı §16'da).
- `risk_assessment`: güvenlik/performans/mevzuat etkisi metni + risk düzeyi (ISO 14971'e atıf; ayrıntılı risk modülü yok — metin + düzey yeterli).
- `scope_batches`: etkilenen parti/miktar + 15'teki gibi üst/alt BOM where-used notu.
- `investigation_required` (E/H + gerekçe), `external_party` (tedarikçi/sorumlu + bildirim yapıldı mı, tarih).
- `capa_candidate` (E/H + gerekçe — eşik §10), `regulatory_reporting` (E/H + referans — MDR/vijilans şüphesinde).
- `customer_notification_required` (teslim-sonrası Evet ise §9).

### 5.4 Sekme D: Karar (bertaraf)
- `decision`, `decision_note` (gerekçe — use-as-is'te teknik gerekçe zorunlu), `decider_id`, `decide_date`.
- Tavizde ek zorunlu: `concession_justification` + `concession_approved_by` (kimlik) + `customer_regulatory_ok` (müşteri/mevzuat engeli yok onayı).
- Yeniden işlemede: `rework_instructions` + `rework_adverse_effect` (olumsuz etki değerlendirmesi) + `rework_verification` (tekrar doğrulama kriteri/sonucu) + `rework_verified_by` / `rework_verify_date` (doğrulayan kimliği + tarih, karardan ayrı kayıt) + `linked_mo_id` (opsiyonel izlenebilirlik).
- **Paralel NCR kuralı (2026-11-07, KİLİTLİ):** aynı ürün/lot'a birden çok NCR açılabilir (aynı veya farklı hata; örn. 10 NCR: 3 stoğa dönüş, 2 tamir, 5 tedarikçi iade). Her NCR kendi miktarını/hareketini/kararını bağımsız taşır; mükerrer engeli YOK. Wizard her açılışta kaynak lokasyondaki güncel bakiyeyi kontrol eder (yetersizse hata). Liste görünümünde ürün+lot'a göre gruplama ile kardeş NCR'ler birlikte görülür.

### 5.5 Sekme E: Kapanış + izler
- `closing_move_id`, `scrap_id`, `return_picking_id`, `rework_verification_done`, `close_date`, `closed_by`.
- Migrasyon: `legacy_id`, `legacy_html`, `legacy_note_parsed`; 15 kayıtlarında 5.3 bloğu "tarihsel olarak yapılmadı" olarak işaretlenir (denetimde şeffaflık).
- `active`, chatter (`mail.thread`, tüm geçişler tracking; kritik alanlarda `tracking=True`). QWeb NCR formu kanıt listesini (dosya adı + ekleyen + tarih) içerir; resimler PDF'te küçük önizleme olarak basılır.
- Yönetim gözden geçirme metrikleri: `days_open` (açılıştan bugüne), `days_to_decide` (açılıştan karara) — hesaplı, stored=False (deploy penceresi riski yok); raporda yaşlanan NCR filtresi.
- **Çeviri stratejisi (TR+US):** kod içi tüm label/help/selection/button metinleri EN kaynak + `_()`; `i18n/tr.po` tam Türkçe karşılık (TR kullanıcı TR, US kullanıcı EN görür). Selection değerleri (`severity`, `decision`, `state`) iki dilde etiketlenir; rapor başlıkları da çift dil kontrolünden geçer (staging'de iki dille smoke).

### 5.6 `matiamobility.ncr.line`
- v1 aynen + `lot_id`/`serial` zorunlulukları tracking'e göre + `udi_pi` (mümkünse lot/seri üzerinden türetme, 19'da UDI alanı yoksa metin; kod öncesi doğrulanacak) + `dhr_ref` (MO/üretim partisi linki).
- Kısıt: `models.Constraint` miktar>0; satırsız kapatma yok.

## 6. Buton / wizard (v1 + etiket + validasyon kilidi)

- Yerleşim v1 aynen (picking + MO + kaynaksız).
- Ek: NCR açılınca **NCR etiketi bas** (NCR no + ürün + lot + miktar — fiziksel ayırma kanıtı).
- Kural (prosedür notu): NCR miktarı ayrılmadan kaynak picking/MO'nun o satırı kapatılmaz; wizard kısmi miktar ile uyumlu. 19'da picking validasyonunu teknik olarak kilitlemek v2 (kullanıcı eğitimi + prosedür yeterli ilk fazda).

## 7. Transfer (v1 tablosu geçerli + kanıt)

- v1 §6 tablosu aynen. Ek: her transfer `origin=NCR no` taşır; taslak iptalde ters transfer otomatik; şirket çaprazı yasak.

## 8. Kapanış hareketleri (revize — yeniden işleme 13485 uyumlu)

| Karar | Hareket + kayıt |
|---|---|
| Stoğa iade | Internal NCR→stok (lot/seri korunur) + `closing_move_id` |
| Tavizli kabul | Aynı + `concession_justification` + onaylayan kimliği + müşteri/mevzuat engeli yok kaydı; lot notuna taviz şartı |
| Hurda | `stock.scrap` (NCR lokasyonundan) + `scrap_id` |
| Tedarikçiye iade | Resmi iade irsaliyesi + `return_picking_id`; harici tarafa bildirim kaydı (§5.3) ile eşleşir |
| Yeniden işleme | 3 adımlı: (1) talimat + olumsuz etki değerlendirmesi (zorunlu), (2) internal (NCR→üretim besleme/stok) + varsa `linked_mo_id`, (3) **tekrar doğrulama** (kabul kriteri + sonuç + tarih, zorunlu) → kapanış. Doğrulamasız kapanış yok. DHR referansı MO'ya işlenir. |

- Kullanıcı kuralı korunur: eski MO'ya dönüş yok, MO diğer stokla devam eder; yeniden işleme sonucu stoğa döner — ama artık denetlenebilir (talimat + etki + doğrulama).

## 9. Teslim-sonrası dal (yeni — 8.3.3)

- `distributed_affected=Evet` veya kaynak=saha/müşteri iadesi ise zorunlu blok: etki değerlendirmesi (etkilenen müşteri/parti/UDI listesi — dağıtım kaydından), müşteri bildirimi (E/H + tarih), advisory notice (E/H), FSCA/FSN gereklilik değerlendirmesi (E/H + gerekçe — MDR m.2(68)/(69)), vijilans/MDR bildirimi (E/H + referans).
- Prosedür "her an devreye alınabilir" olacak: NCR'den advisory kaydı (en az metin + tarih + sorumlu; ayrı modül yok ilk fazda).
- Şikayet (complaint) linki: `complaint_ref` metin alan (şikayet modülü yok; referans + ek yeterli ilk fazda).

## 10. NCR→CAPA (yeni — eşik + referans, modül yok)

- Adaylık kriteri (karar öncesi işaretlenir): kritik şiddet VEYA tekrarlayan (aynı ürün/tedarikçi/hata) VEYA saha etkili VEYA tedarikçi sistemik. Eşik onayı §16'da.
- İlk fazda CAPA modülü YOK: `capa_ref` (metin: CAPA no/link) + `capa_required` + gerekçe + etkinlik gözden geçirme notu (CAPA kapanınca NCR'ye işlenir). Aşırı CAPA açmayı önlemek için orantılılık notu (8.5.2).

## 11. Raporlar + kayıt düzeni (denetim hazır)

- v1 filtreler + yeniler: Kritik NCR'ler, Tavizli kabuller (onaylayanlı), Yeniden işlemeler (doğrulamalı/doğrulamasız), Saha etkili, CAPA adayları, Tedarikçi NCR'leri, Danışma bildirimi gerekenler.
- NCR Log (sekans + durum + karar + onaylayan) + trend (ürün/tedarikçi/tekrar) — pivot; `__count` Fault'una dikkat (HOT).
- Baskı: NCR formu (tüm sekmeler + imzalar + ek listesi) + NCR etiketi. Saklama: ürün sınıfının MDR süresine göre (varsayılan: cihaz ömrü + mevzuat süresi; süre onayı §16'da) — Odoo'da `active=False` arşiv, silme yok.

## 12. 15 migrasyonu (2026-11-08 revizyonu — parse YOK, KİLİTLİ)

- Kaynak: 206 transfer (203 done, 2 cancel, 1 assigned) + 274 satır + 193 ek (147 kayıtta) + 206/206 HTML not.
- Kural: done→`closed`, cancel→`cancelled`, assigned→`submitted` (karar öncesi tek canlı kayıt).
- HTML parse YOK: satırlar mekanik kopyalanır (ürün + miktar + lot → `ncr.line`, karar/stok bağı kurulmaz, kapanış hareketi yeniden icra edilmez — stok 15'te zaten düşmüş). Anlatı, eski NCR'nin PDF çıktısı + `legacy_html` (ham) + 193 ek olarak NCR'ye iliştirilir.
- Karar açık kayıttan itibaren yeni akışta verilir; kapalılar tarihçedir (şiddet/karar tipine göre filtrelenemez — bilinçli kabul).
- Doğrulama: 206/206 başlık, 274/274 satır, 193/193 ek sayımı; `ncr_migration` context flag'i create kilidini aşar (kodda hazır).

## 13. Dosya iskeleti (güncel)

```
matiamobility_ncr/
  __manifest__.py            # depends: stock, mrp, purchase, mail
  __init__.py
  models/__init__.py, ncr.py (sekmeler + kapılar), ncr_line.py
  wizards/__init__.py, ncr_create_wizard.py
  views/ncr_views.xml (sekmeler A–E, list invisible), ncr_line_views.xml
  views/picking_views.xml, production_views.xml (xpath //sheet teyitli)
  views/menu.xml
  security/ncr_groups.xml (CSV'den ÖNCE), ir.model.access.csv, ncr_rules.xml (company)
  data/ncr_sequence.xml (noupdate=0)
  reports/ncr_report.xml + ncr_templates.xml (form + etiket)
  i18n/tr.po (TAM çeviri — kaynak dil EN zaten, US kullanıcı EN görür)
  README.rst (prosedür özeti + saklama)
scripts/migrate_from_15/m4_ncr.py (parse + legacy işaretleme)
```

## 14. Kod öncesi doğrulama (skill-first)

- `fields_get`: picking/move/move.line/scrap/location/production/product(tracking)/quant + UDI/DHR benzeri alan var mı (yoksa metin).
- XPath `//sheet`, scrap + iade akışı 19 CE'de canlı, purchase-return tipi, lot/seri zorunlulukları, multi-company rule örneği.
- Ek: `ir.attachment` görünürlüğü (US/TR şirket filtresi), hurda lokasyonu (depo bazında), aktivite ataması (manager grubu), `days_open` non-stored compute.
- Deploy penceresi kuralı (stored alan: push→Update→Upgrade peş peşe).

## 14b. Uygulama notları (kod yazılırken doğrulananlar, 2026-11-07)

- 19 DB'de NCR lokasyonu YOKTU (15'teki "NCR Alanı/NCR Storage" 19'a taşınmamış) → `post_init_hook` depo başına `lot_stock_id` altında `NCR` (internal) oluşturur (idempotent; XML ile imkânsız çünkü depoların XMLID'si yok).
- MO'da `lot_producing_id` YOK (19 CE) → mamul NCR bağı `move_finished_ids` satırlarından kurulur.
- Ayırma/iade/yeniden işleme kapanışları doğrudan `stock.move` + `_action_done` (çekirdek scrap deseni); picking tipine bağımlılık yok (SLC internal tipi arşivli olsa da çalışır).
- Tedarikçi iadesi: depo outgoing (Delivery, iki depoda da aktif) tipi + `property_stock_supplier`/Vendors hedefli picking; `action_confirm → action_assign → button_validate` (canlı kaynakta teyitli).
- `stock.scrap`: `action_validate`/`do_scrap` (canlı `stock_scrap.py`'dan teyitli); hurda hedefi şirketin `usage=inventory` lokasyonu (otomatik).
- NCR'ler prosedür gereği wizard'dan açılır; doğrudan RPC kayıtları kapanışta stok yetersizliğinden güvenli şekilde hata verir.
- Denetim (odoo-reviewer, salt-okunur): kritik bulgu yok; satır parent-state koruması + wizard hata sarmalama + menü grubu + birim dönüşümü + çeviri eksikleri kapatıldı.

## 15. Onay + timeline

1. Bu v2 onayı → kod. 2. Staging (5 karar + değerlendirme kapısı + rework doğrulama + saha dalı + M4 dry-run). 3. Prod (yedek → kurulum → M4 write hareketsiz → smoke). V2 dışı: CAPA modülü, advisory otomasyonu, picking validasyon kilidi, UDI barkod.

## 17. QC eklentisi (2026-11-07, kullanıcı onayı — KİLİTLİ)

- Tek modül `matiamobility_qc` (NCR bunun parçası; ayrı modül yok). Menü: Kalite → Kontroller / Planlar / Uygunsuzluklar.
- `qc.plan` (şablon başına, versiyonlu): HTML talimat + PDF teknik resim (chatter eki) + serbest kriter satırları; şablon başına tek aktif plan; pasifte kriter değişmez; revizyon dondurulur (eski kontroller eski revizyonda kalır).
- `qc.check` (gelen + final; MO başına bir kez — bölünmüş seri MO'lar ayrı kayıt olduğundan her biri kendi kontrolünü alır; irsaliyede satır/ürün/lot başına bir kez): plan HTML'i ekranda + kriterlere geçti/kaldı + not; hüküm otomatik (bir kaldı = kaldı); bitince kilit.
- Kalan satırdan tek tuşla NCR (ürün + miktar + lot + QC referansı taşınır; NCR'de `qc_check_id` bağı). Kontrolde plan yoksa net hata ("aktif plan yok"), kriterisiz plandan kontrol açılmaz.
- Yetki: aynı iki grup (raporlayan kontrol açar, manager NCR kararı verir); QC butonları grup kısıtlı.
- Bilinçli esneklikler: geçen/bekleyen kontrol de NCR açabilir (denetçi takdiri; verdict tavsiye); submitted NCR önce taslağa alınır sonra iptal edilir; NCR kopyalama yok; create hep taslak (15 migrasyonu `ncr_migration` flag'iyle istisna); taslak segregate edildiyse silmeden önce Cancel şart; kapanış/iptal öncesi NCR lokasyon stoğu tekrar doğrulanır.
- Plan dosya formatı (kolay + hızlı + temiz): `qc_plans/<ŞABLON_KODU>/plan.md` (Markdown talimat; `## Kriterler` altındaki `- Ad | Yönlendirme` satırları kriter) + opsiyonel `cizim.pdf`. `scripts/qc_plans_import.py` yükler (`--dry-run` varsayılan, `--write` yazar, `--export` geri döker, `--only KOD`, `--prod` prod): değişiklikte eski plan pasif + yeni revizyon; kaynak md + PDF ekte saklanır. Atölye kâğıdı için planda "Inspection Plan" PDF baskısı (revizyon damgalı).

## 16. Kapatılan noktalar (2026-11-07, kullanıcı onayı — KİLİTLİ)

1. Şiddet: kritik/majör/minör + risk metni. 2. CAPA eşiği §10 aynen. 3. Saklama cihaz ömrü + mevzuat süresi (silme yok) + tavizde engel kontrolü zorunlu. 4. Sekans `NCR/2026/0001`, iade=resmi irsaliye, rework kararda kapanır + doğrulamalı. Kod bu kilitlerle yazılacak.
5. (2026-11-07, KİLİTLİ) İki dilli TR+EN + kanıt: tüm metinler `_()` EN kaynak/TR çeviri; raporlayan resim/dosya yükler, karar verici yazı + kanıtı aynı ekranda görür, karar sonrası ekleme kilitli.
6. (2026-11-07, KİLİTLİ) Paralel NCR serbest (aynı ürün/lot'a N adet, bağımsız miktar/karar); mükerrer engeli yok, wizard bakiye kontrollü. + Server-side geçiş/zorunluluk denetimi, kapalıda `unlink` engeli, submitte manager aktivitesi, `days_open`/`days_to_decide`, rework doğrulayan kimliği. `en.po` yok (`tr.po` yeterli).
