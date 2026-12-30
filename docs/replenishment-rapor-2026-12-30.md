# Prod Replenishment Denetim Raporu — 2026-12-30

Kaynak: prod (matia.cloudpepper.site), salt-okunur canlı sorgu.
Kapsam: `stock.warehouse.orderpoint` aktif 152 kayıttan `qty_to_order > 0` olanlar.

## Yönetici özeti

- Kullanıcının replenishment ekranında gördüğü **143 ürün = IST deposu (WHTR/Stock)**.
  Denetim anındaki toplam ihtiyaç listesi **144 ürün**: 143 IST + 1 SLC (WHUS/Stock, ABD şirketi:
  TEKRMD06, 1 adet). SLC kayıt ekran bağlamında (TR şirketi) görünmez.
- **Otomatik satınalma/üretim bu yüzden açılmıyor:** 152 aktif orderpoint'in **tamamı
  `trigger = manual`**. "Procurement: run scheduler" cron'u aktif, ancak scheduler yalnızca
  `auto` trigger'lı kuralları işler; manuel kurallar yalnızca ekranda öneri üretir, tıklanmadan
  PO/MO oluşmaz. Route (133 Buy / 11 Manufacture) yalnızca önerinin tipini belirler.
- **Min/max çalışmıyor:** 144 ürünün tamamında min = max = 0. Liste, klasik "minimum altına
  düşünce sipariş" listesi değil; **forecast açığı listesi**:
  `qty_to_order ≈ -(elde + gelecek giriş - gelecek çıkış)` (forecast negatifse).
  Yani ürüne olan gelecek talep (aşağıda), eldeki + açık tedarikten büyük olduğu için listede.
- Kategori: Raw-Commodity 125, Raw-Critical 15, Semi-Finished 3, Finished Goods 1 (SLC).

## Neden bu ürünler listede? (talep kaynağı)

301 açık stok hareketi üzerinden (ürün başına birden çok kaynak olabilir; 81 üründe MO bileşen
tüketimi, 100 üründe diğer hareket —bunun 124'ü fason ikmal—, 37 üründe ikisi de var; kaynaksız ürün yok):

| Kaynak | Hareket | Açıklama |
|---|---|---|
| MO bileşen tüketimi | 146 | Açık üretim emirlerinin komponent rezervasyon/talep hareketleri (IST/SLC Manufacturing + Subcontracting) |
| Fason ikmal (Resupply Subcontractor) | 124 | Fason PO'ların bileşenlerini şirketteki stoktan fasoncuya gönderme transferleri (örn. PO/26-00146 MAKSAN) |
| Açık PO kabulü | 18 | Satınalma siparişinden gelen giriş hareketleri |
| MO mamul girişi | 12 | Açık MO'ların üreteceği yarı/mamul girişi |
| Satış teslimatı | 1 | TEKRMD06 (SLC) |

Fason ikmal kaynaklı ürünlerde miktar, fason işin bileşen ihtiyacı kadardır: şirket bileşeni
tedarik ediyorsa satın alma gerçek ihtiyaçtır; bileşeni fasoncu alıyorsa bu hareketlerin stok
talebinde görünmesi yanıltıcı olur. Bu, iş modeli kararı gerektirir (bkz. Öneriler).

## Tedarik durumu

- **103 üründe kalan açık tedarik yok**: ne kalanı olan açık PO ne de üreten açık MO var.
- 18 üründe kalanı olan açık PO, 12 üründe ürünü üreten açık MO var (kesişim mevcut).
- 75 üründe açık durumda PO satırı var ancak çoğunda `qty_received = product_qty`
  (kalan 0): sipariş miktarı gelmiş görünüyor, talep yine de daha büyük.
- 21 ürün **"istenmeyen replenishment"** işaretli; miktarları forecast açığından yuvarlanmış
  (örn. RSCNB012: forecast -39.312, to-order 40.000). Bu işaretlilere rağmen liste kaydı olarak duruyorlar.
- 24 üründe orderpoint'in etkin tedarikçisi boş; ancak örneklemde (RBCNB014) üründe tedarikçi
  kaydı (BİLGİN BAKIR, vendor_ids dolu) mevcut olmasına rağmen `effective_vendor` boş dönüyor —
  varsayılan tedarikçi çözümlemesinin takıldığı ayrıca incelenmeli.

## Sınıflandırma (birincil sınıf, ürün sayısı)


### İstenmeyen işaretli (21) — kullanıcı reddetmiş; miktarlar yuvarlanmış/şişik

| Kod | Ürün | Kategori | Elde (OP) | Forecast | Sipariş önerisi | PO kalan | MO üretim kalan | MO tüketim | Diğer hareket | Rota | Etiketler |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1CBRN26 | Flat Cable, 26Pin, 1,27mm | Raw-Commodity | 4340 | -70 | 1000 | 2250 | 0 | 4410 | 0 | Buy | ISTENMEYEN_ISARETLI; ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(1 hareket) |
| RAC7K038 | Aluminium Bar Ø38 mm (7075-T6) | Raw-Commodity | 0 | -9225 | 10000 | 1.78 | 0 | 1420 | 11005 | Buy | ISTENMEYEN_ISARETLI; ACIK_PO_VAR(Counter({'purchase': 1})); MO_BILESEN_TALEBI(1 hareket) |
| RCLNK260 | Steel Flat (1040) 20x60 mm | Raw-Commodity | 10 | -7370 | 8000 | 0 | 0 | 0 | 7380 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RCLNK435 | Steel Flat (1040) 40x35 mm | Raw-Commodity | 5 | -7220 | 8000 | 0 | 0 | 7225 | 7225 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| RCLNK515 | Steel Flat (1040) 50x15 mm | Raw-Commodity | 38 | -2230 | 3000 | 0 | 0 | 0 | 2268 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RCLNK625 | Steel Flat (1040) 60x25 mm | Raw-Commodity | 768 | -7184 | 8000 | 0 | 0 | 0 | 7952 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RCLNK665 | Steel Flat (1040) 60x65 mm | Raw-Commodity | 125 | -4125 | 5000 | 0 | 0 | 0 | 4250 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RCLNK770 | Steel Flat (1040) 70x70 mm | Raw-Commodity | 50 | -2050 | 3000 | 0 | 0 | 0 | 2100 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RICNK012 | Ø12 Induction Chromium Plated Steel Rod | Raw-Commodity | 0 | -266 | 1000 | 0 | 0 | 0 | 266 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RPCSB050 | Plastic Bar (Black Derlin) Ø50 mm | Raw-Commodity | 10 | -2038 | 3000 | 0 | 0 | 0 | 2048 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RSBNB048 | Stainless Pipe (303) Ø48.3x5 mm | Raw-Commodity | 2590 | -10850 | 11000 | 0 | 0 | 0 | 13440 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RSCNB012 | Stainless Bar (303) Ø12 mm | Raw-Commodity | 0 | -39312 | 40000 | 0 | 0 | 0 | 39312 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RSCNK038 | Stainless Bar (303) Ø38 mm | Raw-Commodity | 0 | -1400 | 2000 | 0 | 0 | 0 | 1400 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| RSCOB016 | Stainless Bar (431) Ø16 mm | Raw-Commodity | 0 | -238 | 1000 | 0 | 0 | 0 | 238 | Buy | ISTENMEYEN_ISARETLI; TEDARIK_YOK |
| T1HLRB10 | Velcro Band-Soft-100 mm | Raw-Commodity | 0 | -21.2 | 22 | 0 | 0 | 45.5 | 21.2 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| T1HLRB20 | Velcro Band - Soft - 20mm | Raw-Commodity | 0 | -31.56 | 32 | 0 | 0 | 50.4 | 31.56 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| T1HLRB21 | Velcro Band - Hard - 20mm | Raw-Commodity | 0 | -49.48 | 50 | 0 | 0 | 70.7 | 49.48 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| T1LTRB02 | Artificial Leather-Black | Raw-Critical | 0 | -16820 | 17000 | 0 | 0 | 27800 | 16820 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(5 hareket); TEDARIK_YOK |
| T1SPRW30 | Foam-White (3 cm) | Raw-Commodity | 0 | -5.8 | 6 | 0 | 0 | 7 | 5.8 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| T1TRRN01 | Sewing Yarn | Raw-Commodity | 0 | -1.14 | 2 | 0 | 0 | 2.44 | 1.14 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(5 hareket); TEDARIK_YOK |
| T1TRRN04 | Fiber | Raw-Commodity | 0 | -6960 | 7000 | 0 | 0 | 13490 | 6960 | Buy | ISTENMEYEN_ISARETLI; MO_BILESEN_TALEBI(5 hareket); TEDARIK_YOK |

### Kısmen karşılanıyor (22) — açık PO/MO var ama forecast hâlâ negatif (bazılarında ürün globalinde tedarik yeterli, konum/zamanlama farkı; kalan açık küçük: 1-8 adet örnekleri mevcut)

| Kod | Ürün | Kategori | Elde (OP) | Forecast | Sipariş önerisi | PO kalan | MO üretim kalan | MO tüketim | Diğer hareket | Rota | Etiketler |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1TRRN11 | Antenna Plastic Distance | Raw-Commodity | 21 | -1 | 1 | 9 | 0 | 31 | 0 | Buy | ACIK_PO_VAR(Counter({'draft': 1})); MO_BILESEN_TALEBI(1 hareket) |
| E2CBAN03 | MB Cable Group | Raw-Commodity | 4 | -1 | 1 | 0 | 26 | 31 | 0 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| E3PCM201 | UP PCB Bottom | Raw-Critical | 0 | -2 | 2 | 72 | 0 | 49 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1, 'draft': 1})); MO_BILESEN_TALEBI(1 hareket) |
| E3PCM202 | UP PCB Top | Raw-Critical | 0 | -7 | 7 | 67 | 0 | 49 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1, 'draft': 1})); MO_BILESEN_TALEBI(1 hareket) |
| E3TRTN01 | Hexagon Distance User Panel | Raw-Commodity | 176 | -69 | 69 | 125 | 0 | 245 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})); MO_BILESEN_TALEBI(1 hareket) |
| M2CHWN02 | Chain Ring - Welded | Raw-Commodity | 57 | -127 | 127 | 0 | 11 | 184 | 112 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(2 hareket) |
| M2T2WN02 | Outdoor Tail 3 Welding | Raw-Commodity | 0 | -9 | 9 | 0 | 20 | 14 | 29 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| M3CHEN02 | Chain Ring - Pressed | Raw-Commodity | 43 | -51 | 51 | 12 | 112 | 38 | 56 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(2 hareket) |
| M3E2PB23 | Lifting Jack 1 Paint | Raw-Critical | 13 | -1 | 1 | 18 | 18 | 32 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| M3H2LN65 | Pipe Hold Sheet -Laser | Raw-Commodity | 0 | -8 | 8 | 52 | 0 | 0 | 60 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})) |
| M3MTMN07 | Linear Motor 8-Mill | Raw-Commodity | 21 | -3 | 3 | 1 | 1 | 25 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| M3TRRN09 | Shaft Key (Wheel) Mill | Raw-Commodity | 36 | -8 | 8 | 34 | 4 | 48 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| M3U1PB04 | Upper Body-Cataphoresis | Raw-Commodity | 0 | -1 | 1 | 25 | 25 | 26 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| N1FTBS41 | M4X16 DIN7991 Stainless | Raw-Commodity | 148 | -97 | 97 | 125 | 0 | 245 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(1 hareket) |
| N1FTDS31 | M3X10 DIN965 Stainless | Raw-Commodity | 0 | -613 | 613 | 100 | 0 | 844 | 329 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(5 hareket) |
| N1FTRS41 | M4 DIN127 Stainless | Semi-Finished | 707 | -87 | 87 | 200 | 0 | 895 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(21 hareket) |
| P3CPIN04 | User Panel Upper Cover | Raw-Commodity | 29 | -20 | 20 | 25 | 0 | 49 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(1 hareket) |
| P3CPPB05 | User Panel Lower Cover | Raw-Critical | 33 | -16 | 16 | 25 | 0 | 49 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 2})); MO_BILESEN_TALEBI(1 hareket) |
| P3CPPB29 | Front Lower Cover-Paint | Raw-Critical | 3 | -3 | 3 | 3 | 3 | 9 | 0 | Buy | ACIK_PO_VAR(Counter({'purchase': 1})); ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| T2HSCB01 | Velcro Band Set-Handle Arm | Raw-Commodity | 10 | -16 | 16 | 0 | 16 | 26 | 0 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| T2HSCB02 | Velcro Band Set-Main Box Kit | Raw-Commodity | 0 | -1 | 1 | 0 | 30 | 31 | 0 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |
| T2HSCB03 | Velcro Band Set-Foot Front Cover | Raw-Commodity | 15 | -7 | 7 | 0 | 14 | 36 | 0 | Manufacture | ACIK_MO_URETIYOR(1 MO); MO_BILESEN_TALEBI(1 hareket) |

### MO talebi, tedariksiz (50) — açık MO bileşen talebi var, tedarik yok; miktarlar gerçek MO ihtiyacı

| Kod | Ürün | Kategori | Elde (OP) | Forecast | Sipariş önerisi | PO kalan | MO üretim kalan | MO tüketim | Diğer hareket | Rota | Etiketler |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M1BBRN01 | Bearing (625-2Z) | Raw-Commodity | 0 | -4 | 4 | 0 | 0 | 4 | 0 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M1BBRN03 | Bearing (30/8-B-TVH) | Raw-Commodity | 23 | -2 | 2 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M1BBRN04 | Linear Bearing Ø12 | Raw-Commodity | 38 | -4 | 4 | 0 | 0 | 42 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M1MTRN01 | Lineer Motor Carriage | Raw-Critical | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M1MTRN02 | Threaded Rod-Linear Motor | Raw-Critical | 0 | -33 | 33 | 0 | 0 | 33 | 33 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M1TRRN01 | D Metal (6X50 mm) | Raw-Commodity | 0 | -20 | 20 | 0 | 0 | 70 | 20 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M2F2HN02 | Foot Cover Support Sheet 2-Countersink | Raw-Commodity | 0 | -15 | 15 | -15 | 0 | 1 | 15 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| M2M2HN01 | Bridge Supporter Metal-Countersink | Raw-Commodity | 0 | -3 | 3 | 0 | 0 | 1 | 3 | Manufacture | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M2MTHN01 | Linear Motor 6-Countersink | Raw-Commodity | 0 | -5 | 5 | 0 | 0 | 1 | 5 | Manufacture | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M2S1WN03 | Hip Adjustment Bar Left-Weld | Raw-Commodity | 18 | -6 | 6 | 0 | 0 | 29 | 24 | Manufacture | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M2TRSN01 | Seat Cushion Ring Metal Inside-Thread | Raw-Commodity | 0 | -43 | 43 | 0 | 0 | 70 | 43 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M3C2LN09 | Transfer Board Metal 3 Laser | Raw-Commodity | 0 | -38 | 38 | 0 | 0 | 1 | 38 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3C2LN11 | Transfer Board Metal 6 Laser | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 1 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3E2LN06 | Lifting Jack B Laser | Raw-Commodity | 1 | -3 | 3 | 0 | 0 | 8 | 4 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M3E2MN04 | Lifting Jack 17 Milling | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 1 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3H2TN02 | Handle Arm Support 3-Lathe | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 2 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3K2LN12 | Knee Support Right -Left 1 Laser | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 1 | 1 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3K2MN01 | Knee Support Right-Left- 5-Mill | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 2 | 1 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3L2LN32 | Profile Tampon 2-Laser | Raw-Commodity | 1 | -1 | 1 | 0 | 0 | 4 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3L2PB40 | Front Cover Metal Frame-Cataphoresis | Raw-Commodity | 6 | -3 | 3 | 0 | 0 | 9 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3M2LN10 | Main Arm Kit 4-Laser | Raw-Commodity | 0 | -76 | 76 | 0 | 0 | 76 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3M2LN29 | Ana Kol Kit 9-Laser | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 1 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| M3M2TN03 | Main Arm Lower Group 10-Lathe | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 24 | 2 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M3MTMN08 | Linear Motor 10-Mill | Raw-Commodity | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3MTPB05 | Linear Sensor Case-Cataphoresis | Raw-Commodity | 19 | -1 | 1 | 0 | 0 | 20 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3MTTN04 | Linear Motor 8-Lathe | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 1 | 1 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| M3MTTN08 | Linear Motor 12-Lathe | Raw-Commodity | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3MTTN09 | Linear Motor 13-Lathe | Raw-Commodity | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3PNMN01 | Pin-Linear Motor Mill | Raw-Commodity | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3PNMN02 | Top Pin-Linear Motor Mill | Raw-Commodity | 24 | -1 | 1 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3PNTN12 | Bearing Blocker Pin-Linear Motor | Raw-Commodity | 22 | -3 | 3 | 0 | 0 | 25 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3T2BN04 | Outdoor Tail 3.1 Bending | Raw-Commodity | 19 | -1 | 1 | 0 | 0 | 20 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3T2LN10 | Outdoor Tail 3.2 Laser | Raw-Commodity | 39 | -1 | 1 | 0 | 0 | 40 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3T2LN11 | Outdoor Tail 3.3 Laser | Raw-Commodity | 39 | -1 | 1 | 0 | 0 | 40 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3T2MN09 | Outdoor Tail Fork Milling | Raw-Commodity | 37 | -2 | 2 | 0 | 0 | 40 | 39 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3T2PB05 | Tail Guide 2 Cataphoresis | Raw-Commodity | 0 | -19 | 19 | 0 | 0 | 19 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3TLTN02 | Wheel Tool 2 Lathe | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 1 | 1 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| M3TRPN01 | Seat Cushion Ring Metal-Outside | Raw-Commodity | 0 | -43 | 43 | 0 | 0 | 70 | 43 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| M3U2MN14 | Handle Arm Support Guide 2-Mill | Raw-Commodity | 2 | -1 | 1 | 0 | 0 | 3 | 3 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3WHPB01 | Outdoor Front Whell 1 Paint | Raw-Critical | 0 | -48 | 48 | 0 | 0 | 48 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3WHPB02 | Outdoor Front Whell 2 Paint | Raw-Critical | 2 | -46 | 46 | 0 | 0 | 48 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| M3WHTN01 | Outdoor Front Whell 1 Lathe | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 46 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| M3WHTN02 | Outdoor Front Whell 2 Lathe | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 48 | 2 | Buy | MO_BILESEN_TALEBI(1 hareket) |
| N1LBRN14 | Warning Label | Raw-Critical | 55 | -1 | 1 | 0 | 0 | 56 | 0 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| N3FTAB82 | M8X20 DIN912 Black | Raw-Commodity | 7 | -105 | 105 | 0 | 0 | 112 | 0 | Buy | MO_BILESEN_TALEBI(2 hareket); TEDARIK_YOK |
| N3FTEB42 | M4X8 DIN7985H Black | Semi-Finished | 19 | -15 | 15 | 0 | 0 | 188 | 0 | Buy | MO_BILESEN_TALEBI(12 hareket); TEDARIK_YOK |
| N3FTHB83 | M8X25 DIN7380 Black | Semi-Finished | 43 | -85 | 85 | 0 | 0 | 144 | 0 | Buy | MO_BILESEN_TALEBI(5 hareket); TEDARIK_YOK |
| P3CPIN18 | Side Cover Right -Unpaint | Raw-Commodity | 0 | -3 | 3 | 0 | 0 | 3 | 3 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| P3CPPB16 | Side Cover Left -Paint | Raw-Critical | 19 | -9 | 9 | 0 | 0 | 28 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |
| P3CPPS30 | Front Upper Cover-Paint | Raw-Critical | 2 | -7 | 7 | 0 | 0 | 9 | 0 | Buy | MO_BILESEN_TALEBI(1 hareket); TEDARIK_YOK |

### Diğer talep, tedariksiz (51) — tamamına yakını fason ikmal (Resupply Subcontractor) kaynaklı; tedarik yok

| Kod | Ürün | Kategori | Elde (OP) | Forecast | Sipariş önerisi | PO kalan | MO üretim kalan | MO tüketim | Diğer hareket | Rota | Etiketler |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1BXRN05 | Aluminum MB Box, 170x190x90mm | Raw-Critical | 0 | -9 | 9 | 0 | 0 | 0 | 9 | Buy | TEDARIK_YOK |
| E1BXRN06 | Aluminum RF Box, 80x80x60mm | Raw-Critical | 0 | -10 | 10 | 0 | 0 | 0 | 10 | Buy | TEDARIK_YOK |
| M2F2SN04 | Foot Plate Sheet Bar-Thread | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 0 | 1 | Buy | TEDARIK_YOK |
| M2M2SN14 | Ana Kol Kit 8-Thread | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 0 | 2 | Buy | TEDARIK_YOK |
| M2U2SN08 | On-Off Metal Sheet-Thread | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 0 | 1 | Manufacture | TEDARIK_YOK |
| M3C2LN10 | Transfer Board Metal 4 Laser | Raw-Commodity | 0 | -38 | 38 | 0 | 0 | 0 | 38 | Buy | TEDARIK_YOK |
| M3C2LN12 | Transfer Board Metal 7 Laser | Raw-Commodity | 0 | -37 | 37 | 0 | 0 | 0 | 37 | Buy | TEDARIK_YOK |
| M3C2MN01 | Transfer Board Metal 2 Milling | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 0 | 1 | Buy |  |
| M3C2MN08 | Transfer Board Metal 8 Milling | Raw-Commodity | 0 | -8 | 8 | 0 | 0 | 0 | 8 | Buy | TEDARIK_YOK |
| M3C2TN02 | Transfer Board Arm 5 Lathe | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 0 | 2 | Buy | TEDARIK_YOK |
| M3E2LN04 | Lifting Jack 4 Laser | Raw-Commodity | 0 | -3 | 3 | 0 | 0 | 0 | 3 | Buy | TEDARIK_YOK |
| M3E2LN07 | Lifting Jack 14 Laser | Raw-Commodity | 0 | -7 | 7 | 0 | 0 | 0 | 7 | Buy | TEDARIK_YOK |
| M3E2MN06 | Lifting Jack 22 Milling | Raw-Commodity | 0 | -12 | 12 | 0 | 0 | 0 | 12 | Buy | TEDARIK_YOK |
| M3E2MN07 | Lifting Jack 24 Milling | Raw-Commodity | 0 | -9 | 9 | 0 | 0 | 0 | 9 | Buy | TEDARIK_YOK |
| M3E2MN08 | Lifting Jack 5 Mill | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 0 | 2 | Buy |  |
| M3K2LN03 | Knee Support Lama-Laser | Raw-Commodity | 0 | -3 | 3 | 0 | 0 | 0 | 3 | Buy | TEDARIK_YOK |
| M3K2MN06 | Knee Support T Metal-Mill | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 0 | 1 | Buy |  |
| M3M2LN07 | Main Arm Kit 1.2-Laser | Raw-Commodity | 0 | -65 | 65 | 0 | 0 | 0 | 65 | Buy | TEDARIK_YOK |
| M3M2LN20 | Ana Kol Kit 7-Laser | Raw-Commodity | 0 | -4 | 4 | -3 | 0 | 0 | 4 | Buy |  |
| M3M2LN34 | Main Arm Lower Group 7.4-Laser | Raw-Commodity | 0 | -69 | 69 | 0 | 0 | 0 | 69 | Buy | TEDARIK_YOK |
| M3M2MN09 | Main Arm Kit 3-Mill | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 0 | 1 | Buy |  |
| M3MTMN04 | Linear Motor 4-Mill | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 0 | 1 | Buy |  |
| M3MTMN05 | Linear Sensor Case-Mill | Raw-Commodity | 0 | -1 | 1 | -1 | 0 | 0 | 1 | Buy |  |
| M3MTMN09 | Linear Motor 2-Mill | Raw-Commodity | 0 | -8 | 8 | -8 | 0 | 0 | 8 | Buy |  |
| M3PNTN13 | Pin-Linear Motor Switch Lathe | Raw-Commodity | 0 | -81 | 81 | 0 | 0 | 0 | 81 | Buy | TEDARIK_YOK |
| M3S2BN04 | UP Cable Holder Metal Sheet-Bend | Raw-Commodity | 0 | -3 | 3 | 0 | 0 | 0 | 3 | Buy | TEDARIK_YOK |
| M3SWBN01 | Linear Motor Switch 1-Bend | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 0 | 2 | Buy | TEDARIK_YOK |
| M3SWBN02 | Linear Motor Switch 2-Bend | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 0 | 1 | Buy | TEDARIK_YOK |
| M3SWLN09 | Handle Fixing Part Laser | Raw-Commodity | 0 | -50 | 50 | -9 | 0 | 0 | 50 | Buy |  |
| M3T2LN06 | Indoor Tail 1.1 Laser | Raw-Commodity | 0 | -34 | 34 | 0 | 0 | 0 | 34 | Buy | TEDARIK_YOK |
| M3T2LN09 | Outdoor Tail 3.1 Laser | Raw-Commodity | 0 | -32 | 32 | 0 | 0 | 0 | 32 | Buy | TEDARIK_YOK |
| M3T2MN07 | Indoor Tail 3 Milling | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 0 | 2 | Buy |  |
| M3T2MN10 | Outdoor Tail 4 Milling | Raw-Commodity | 0 | -2 | 2 | -2 | 0 | 0 | 2 | Buy |  |
| M3U2MN13 | Handle Arm Support Guide 1-Mill | Raw-Commodity | 0 | -5 | 5 | 0 | 0 | 0 | 5 | Buy | TEDARIK_YOK |
| M3U2MN15 | Handle Arm Support Guide 3-Mill | Raw-Commodity | 0 | -1 | 1 | 0 | 0 | 0 | 1 | Buy | TEDARIK_YOK |
| M3U2MN17 | Handle Arm Support Guide 5-Mill | Raw-Commodity | 0 | -2 | 2 | 0 | 0 | 0 | 2 | Buy | TEDARIK_YOK |
| RAC7K020 | Aluminium Bar Ø20 mm (7075-T6) | Raw-Commodity | 625 | -16035 | 16035 | 0 | 0 | 0 | 16660 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RAC7K030 | Aluminium Bar Ø30 mm (7075-T6) | Raw-Commodity | 69828 | -13548 | 13548 | 0 | 0 | 0 | 83376 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RAC7K062 | Aluminium Bar Ø62 mm (7075-T6) | Raw-Commodity | 5 | -190 | 190 | 0 | 0 | 0 | 195 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RAL5K115 | Aluminium Flat 10x15 mm (5754) | Raw-Commodity | 0 | -360 | 360 | 0 | 0 | 0 | 360 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RAL6K770 | Aluminium Flat 70x70 mm (6082) | Raw-Commodity | 0 | -10202 | 10202 | 0 | 0 | 0 | 10202 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB014 | A. Bronze Bar Ø14 mm (CuAl10Ni) | Raw-Commodity | 0 | -4590 | 4590 | 0 | 0 | 0 | 4590 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB018 | A. Bronze Bar Ø18 mm (CuAl10Ni) | Raw-Commodity | 330 | -15 | 15 | 0 | 0 | 0 | 345 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB020 | A. Bronze Bar Ø20 mm (CuAl10Ni) | Raw-Commodity | 0 | -3198 | 3198 | 0 | 0 | 0 | 3198 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB022 | A. Bronze Bar Ø22 mm (CuAl10Ni) | Raw-Commodity | 0 | -1120 | 1120 | 0 | 0 | 0 | 1120 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB024 | A. Bronze Bar Ø24 mm (CuAl10Ni) | Raw-Commodity | 0 | -2876 | 2876 | 0 | 0 | 0 | 2876 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB030 | A. Bronze Bar Ø30 mm (CuAl10Ni) | Raw-Commodity | 450 | -150 | 150 | 0 | 0 | 0 | 600 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RBCNB042 | A. Bronze Bar Ø42 mm (CuAl10Ni) | Raw-Commodity | 0 | -2320 | 2320 | 0 | 0 | 0 | 2320 | Buy | TEDARIK_YOK |
| RPCSB035 | Plastic Bar (Black Derlin) Ø35 mm | Raw-Commodity | 0 | -4236 | 4236 | 0 | 0 | 0 | 4236 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| RPLSB115 | Plastic Flat (Black Derlin) 15x15 mm | Raw-Commodity | 0 | -5070 | 5070 | 0 | 0 | 0 | 5070 | Buy | TEDARIK_YOK; ROTA_SATIN_ALMA_AMA_TEDARIKCI_YOK |
| TEKRMD06 | TekRMD with Transfer Board | Finished Goods | 0 | -1 | 1 | 0 | 0 | 0 | 1 | Manufacture | TEDARIK_YOK |

## SLC (WHUS) kaydı — ekran dışında

| Kod | Ürün | Elde | Forecast | Öneri | Not |
|---|---|---|---|---|---|
| TEKRMD06 | TekRMD with Transfer Board | 0 | -1 | 1 | Manufacture route, seri takipli; 1 adet satış teslimat talebi; açık MO yok |

## Öneriler (karar gerektirir, bu raporda uygulanmadı)

1. **Trigger kararı:** Gerçekten otomatik PO/MO isteniyorsa ilgili orderpoint'lerin `trigger`
   değeri `auto` yapılmalı (scheduler zaten aktif). Ancak forecast-negatif her talep anında
   siparişe döner; özellikle fason ikmal kaynaklı 51+ ürün hemen PO doğurur — iş modeli netleşmeden riskli.
2. **Min/max tanımlama:** 0/0 yerine ürün bazında gerçek min/max girilirse liste "açık miktarı"
   değil "yeniden sipariş noktasını" göstersin; forecast açığı ayrıca izlenir.
3. **İstenmeyen 21:** Ürünler gerçekten istenmiyorsa snooze/istenmeyen akışı tamamlanmalı;
   miktarların yuvarlanmış olması ayrıca gözden geçirilmeli.
4. **Fason bileşen tedariki:** Resupply Subcontractor hareketlerinin bileşenini şirket mi
   tedarik ediyor, fasoncu mu? Şirket ise bu ürünler için satın alma planı (24 üründeki
   etkin tedarikçi boşluğu dahil) netleştirilmeli; fasoncu ise talep stok forecast'inde
   şirket stoğundan düşmemeli.
5. **Etkin tedarikçi çözümlemesi:** vendor_ids dolu iken effective_vendor boş dönen örnekler
   (örn. RBCNB014/BİLGİN BAKIR) incelenmeli.

## Yöntem notları

- Domain ile `qty_to_order > 0` sorgusu sonuç vermediği için (stored olmayan computed alan)
  tüm aktif orderpoint'ler çekilip istemci tarafında filtrelendi; sayılar bu anlık görüntüdür,
  gün içinde MO/PO hareketleri listeyi değiştirir.
- Ürün global stok alanları (qty_available vb.) ile orderpoint konum bazlı alanlar birebir
  aynı olmayabilir; tabloda orderpoint (konum) değerleri esas alınmıştır.
- Kanıt CSV: `scratch/replenishment_143.csv` (144 satır, ürün bazında tüm alanlar).
