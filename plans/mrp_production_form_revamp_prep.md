# Üretim Emri Formu Revamp — Hazırlık (2026-11-13)

Durum: istek toplama aşaması, kod YOK. Amaç: "neredeyse her yer" değişikliğini dağınık istekler yerine tek kararlı plana indirmek.

## 1. Mevcut durum envanteri (repo-only, canlı doğrulama bekliyor)

MO formuna 3 modül dokunuyor:

- `matiamobility_manufacturing` (`views/mrp_production_views.xml`):
  - header: `button_unplan`, `button_plan`, `action_start` gizli (`invisible=True`).
  - `components_availability` sonrası `manual_duration` (WO'suz emir süresi).
  - `lot_producing_ids` context + generate/clear davranışı (`models/mrp_production.py`).
  - Components: `move_raw_ids` list `limit=200`, `can_edit_components` (yalnız mrp manager) readonly guard.
  - `lot_ids` sütunu `Lot/Serial` başlıklı (components + byproducts).
  - Work Orders sekmesi salt-okunur: liste `editable=bottom create=0 delete=0`, Start/Pending/Finish gizli, `workorder_ids` readonly.
  - `button_mark_done` → Kontrollü Üret wizard (süre + lot/seri + availability guard).
- `matiamobility_purchase` (`views/mrp_production_views.xml`): header'da `Convert to Subcontract` (x_convertible_to_sub).
- `matiamobility_qc` (`views/production_views.xml`): header'da `QC Check` + `Open NCR`.

Standart çekirdek (önceki canlı geçit `plans/mfg_sade_form.md` §Canlı geçit): header'da confirm/assign/unreserve/Produce x4/cancel, sheet'te `lot_producing_ids` + Generate/Clear, sekmeler Components / Finished Products / Operations / Misc. Şüpheli her alan implementasyondan önce staging `fields_get` ile doğrulanır (ezber YOK).

## 2. İstek toplama şablonu (kullanıcıdan beklenen)

Her istek tek satır, şu kolonlarla (örnek 2-3 MO üzerinde ekran turu ile doldurulur):

| # | Bölge (header / genel bilgi / Components / Finished / Operations / Misc / chatter) | Mevcut | İstenen (ekle / çıkar / taşı / büyüt / gizle) | Neden (hız / hata engeli / sadeleşme) | Kim görür (operatör / yönetici / hepsi) | Öncelik (şart / iyi olur) |
|---|----|----|----|----|----|----|

Punto/büyüklük istekleri için ayrıca: hangi alan, hangi ekranda (masaüstü / tablet / telefon), normalden ne kadar büyük (örn. "mamul miktarı 2x").

## 3. Teknik karşılıklar (beklenti hizalama)

- **Çıkarma** genelde `invisible` + gerekirse grup/rol koşulu; gerçekten silmek nadiren gerekir. Kaldırılan standart buton/alan geri istenirse tek satırla geri gelir.
- **Yeni bilgi** iki tiptir: (a) zaten modelde var, forma eklenir (ucuz); (b) yok, yeni alan gerekir — stored ise deploy penceresi kuralı işler (push→Update→Upgrade peş peşe, araya kullanım girmez; bkz. HOT deploy-penceresi). Stored gerçekten şart mı, compute/related yeter mi, planda netleşir.
- **Punto/renk/vurgu**: Odoo XML'de per-field font-size YOK. Yol: `decoration-*`, `class`, veya özel SCSS + asset bundle (manifest `assets` + wiring kontrolü). "Kırmızı/sarı satır" gibi kurallar wizard'da var, forma taşınabilir ama kural cümlesi gerekir ("ne zaman kırmızı").
- **Rol bazlı görünürlük**: view `groups=` kozmetiktir; gerçek guard sunucu tarafında olur. Operatör/yönetici farkı istenen her yerde ikisi de yazılır.
- **Çift dil**: ekranda görünen HER metin kaynakta İngilizce + `i18n/tr.po` Türkçe. `lint_i18n.py --strict` 0 olmadan push yok.

## 4. Kapılar (implementasyondan önce)

1. Staging `fields_get` çıktısı plana eklenir (`mrp.production`, `stock.move`, `mrp.workorder`, `stock.move.line`).
2. Her xpath canlı arch ile doğrulanır (id 846 form, WO liste, lot sütunu).
3. `py_compile` + XML parse + `lint_i18n --strict` 0 + reviewer kritik 0.
4. Staging Upgrade + rol x dil matrisi (operatör/yönetici x EN/TR) + ekran görüntüleri.
5. Prod Upgrade ayrı onaylı.

## 5. Sıradaki adım (kullanıcıya)

Seçenek A (önerilir): 20 dakikalık ekran turu — 2-3 gerçek MO açılır, her istek yukarıdaki tabloya bir satır olarak yazılır.
Seçenek B: işaretli ekran görüntüleri (hangi alan gitsin/kalsın/büyüsün, okla göster).
Seçenek C: yazıyla liste ("Components'ta X kolonu kalksın, header'a Y eklensin").

## 6. 15 örnek PDF incelemesi (2026-11-13, 15 salt-okunur + 19 çekirdek)

- Örnek (WHTR/MO/26-00015-008, 2 sayfa): başlık + Source/Responsible + Finished/Qty/Lot/Date + Operations Planned + Reserved Products + Not Reserved Products.
- 15 kodu: `ir.ui.view` 2482 `mrp.report_mrporder` TEK kayıt, inherit 0, `Not Reserved Products` araması aynı kayda çıkıyor → **15 baskısı standart çekirdek, Matia custom'u YOK** (`matia_stock_planning` raporu etkilemiyor, `mrp_ux` ayrı rapor).
- 19 çekirdek (odoo/19.0 `mrp_production_templates.xml`) FARKLI: Operations (barkodlu) + Components (Consumed/To Consume, barkodlu); Reserved/From/Lot/Not-Reserved bölmesi YOK. Yani 15 düzenini istemek = 19'da custom QWeb override demektir (view işi değil).
- Not: G kararı "ÜE 2024 baskı düzenlemeleri taşınmayacak" bu örneğe ENGEL DEĞİL (örnek 2024 custom'u değil, 15 standardı). Yine de karar teyidi alınacak.

## 7. Rapor hedefi (2026-11-13, kullanıcı kararları)

- Hedef: **PDF baskı** (ekran formu değil). 15 düzeni baz alınıp değiştirilecek.
- Sayfa hedefi: 130 satırlı TEKRMD reçetede 3. sayfaya taşma YOK (2 sayfa kabul).
- Çift dil ZORUNLU (KİLİTLİ 2026-11-13): baskıdaki HER sabit metin (başlık, tablo kolonları, notlar) kaynakta İngilizce + `i18n/tr.po` Türkçe; `lint_i18n.py --strict` 0 olmadan push yok. Test: aynı belgenin EN + TR baskısı.
- Sayfa matematiği (A4 dikey varsayımı): tabloya ~240mm kalır; 130 satır + başlık 2 sayfaya sığması için satır ≤3.5mm → bileşen satırları ~7.5-8pt, padding 1-2px. Başlık blokları kompakt tutulur (şirket bloğu tek satırlaştırılır).

Öneriler (rapor tasarım notlarına uygun):
1. Başlık küçültülür: MO no tek satır (barkod YOK — karar), Source/Responsible/Finished/Qty/Lot/Date tek kompakt grid (2 satır).
2. Operations tek satır/bileşen gibi ince tablo (Operasyon + WorkCenter + süre).
3. Bileşenler: `thead` tekrarlar, satır bölünmesine izin verilir (yasak = ekstra sayfa), uzun ürün adları tek satırda kesilmez ama kod öne alınır `[KOD] Ad`.
4. Lot/Serial kolonu koşullu: takipsiz üründe gizlenir (yer kazanır).
5. UoM sayıyla aynı hücrede inline (`90.00 mm`), ayrı satır YOK (örnekte Done altında ikinci satır sayfayı şişiriyor).
6. From kısaltılır (depo kökü tekrarsız, örn. `OTS/7E`).
7. TEK tablo (KİLİTLİ 2026-11-13): kolonlar Ürün / From / Lot / Rezerve / Tüketilecek / Açık. Sıra: üstte tam rezerve satırlar, altta açık bırakanlar (grup içi BOM sırası korunur). Açık = Tüketilecek − Rezerve.
8. Barkod YOK (KİLİTLİ 2026-11-13): 19'un MO/operasyon/ürün barkodları çıkarılır.

Teknik yol: `matiamobility_manufacturing` içinde `reports/mrp_production_report.xml` (15 şablonunun 19'ya uyarlanmış kompakt hali, inherit yerine override + `t-call` alt şablon), gerekirse özel `paperformat` (dar marj), rapor CSS'i rapor asset bundle'ında, tüm başlıklar EN + `tr.po` TR. Test seti: 9 satırlık + 130 satırlık TEKRMD + TR/EN baskı, sayfa sayısı ölçülür.

Tablo dolmadan implementasyon başlamaz; yarım istekle başlanan iş geri sökülür.
