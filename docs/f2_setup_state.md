# F2 Master Veri — Durum Dosyası

> Bu dosyayı REHBER oturum yönetir. Her adımda güncelle. Kullanıcı eliyle değiştirme
> (sorular/cevaplar sohbette, kararlar burada).
> Şema: her adım = durum + kanıt + tarih. Eski satırları SİLME, üzerine yaz.
> F1 kapandı: `docs/f1_setup_state.md` arşivdir (salt-oku, değiştirme).

## Sabitler (değişmez)

- Site: `https://matia.cloudpepper.site` | DB: `matia.cloudpepper.site` | Odoo 19.0 CE
- Admin login: `admin` (parola `.env` + Kullanıcı-env'de, sohbete YAZILMAZ)
- Transport: `xmlrpc` (JSON-2 + parola test edilmedi, şimdilik dokunma)
- Repo: `ecanidemir/matiamobility` (main) → instance'a bağlı, webhook ON, auto-upgrade OFF
- Kaynak (salt-okunur): Odoo 15 (`MATIA_*` User-env, XML-RPC)
- İlke: MCP salt-okunur doğrulama; yazma öncesi onay; muhasebe kararı öncesi diğer model teyidi

## Fazlar ve durum

| # | Faz | Durum | Kanıt / Not | Tarih |
|---|---|---|---|---|
| M1 | Company/users/groups (8 kullanıcı, gruplar) | BAŞLAMADI | F1'den ertelenen kullanıcılar burada | — |
| M2 | UoM/kategori/ürün + supplierinfo + pricelist | BAŞLAMADI | 15 envanteri çekilecek: UoM 24, ürün 1174, supplierinfo 1563 | — |
| M3 | BOM + routing/workcenter | BAŞLAMADI | 15'ten çekilecek | — |
| M4 | Partner (müşteri/tedarikçi) | BAŞLAMADI | 15'ten çekilecek | — |

## Kararlar (kullanıcıdan gelen)

- 2026-11-05 (M2-1): 15'teki 8 UoM (cm, in³, fl oz US, qt US, ft³, m³, km, mi) 19'da AÇILMAYACAK — kullanıcı beyanı: bu birimler kullanılmıyor. `t`→`Ton` eşleşmesi de gereksiz (t kullanılmıyor). UoM işi kapandı; ürünlerde bu birim geçen kayıt varsa M2 ürün adımında görülecek.
- 2026-11-05 (N2TRAN06): Battery Box (T1336) ayrı ürün, yalnızca SLC/US üretiyor → 19'da Finished Goods, yalnızca US şirketine ait olacak. BOM'u (1716, US-only, 16 satır) ve 16 alt bileşeni → 19'da Raw-Critical, yalnızca US. TEKRMD kapsamıyla ortak ürün SIFIR. Bu 17 şablon BOM-dışı CSV'den çıkarıldı (155→138).
- 2026-11-05 (N2PGAN02): Packaging Kits 19'a yalnızca US BOM'uyla taşınacak. TR-BOM'a özel 25 ambalaj şablonu inceleme listesine eklendi (kullanıcı tek tek karar verecek).
- 2026-11-05 (inceleme listesi kararı): kullanıcı 146 satırı işaretledi — 19 AKTİF (8 Spare Parts: şarj cihazı, Cup holder, Foot Plates-Short, dış tekerlek rim/lastik/iç lastik, Remote Control, Tray; 11 Shop Supplies: 8 Akripol boya + Loctite + 2 Loxeal) + 127 ARŞİVLİ (84 Spare Parts: Standard Tail/Handle Arm aileleri dahil legacy zincirler, gaz yayları, fren telleri vb.; 43 Shop Supplies: TR-özel ambalaj 25 + sarf kimyasallar). Hedef kategoride değişiklik yapılmadı, öneri aynen kabul.
- 2026-11-05 (kit tam ağaç): 4 kitin 9 seviyelik patlatması 989 şablon/477 BOM (ilk 80 satırlık rapor yalnızca L2'ydi). Kırılım (985 alt): Manufactured 128 (126 make+altBOM), Purchased 507 (327 buy-yaprak + 154 fason-yaprak + 26 plansız), Subcontracted 350 (341 altBOM'lu fason ara-üretim + 9 yaprak). Tam tablo: `scratch/m2_raw_full.csv` (öneri sütunlu).
- 2026-11-05 (rota bulgusu): 15'te rotalar üründe (`route_ids`: 5=Buy, 6=Manufacture), kategorilerde rota YOK. Kitlerin rotası Buy ama BOM'lu (explicit MO ile üretiliyor). 19'da rota kategoriden gelecek → raw kategoriye konan alt-BOM'lu ürün Buy sayılır, MO doğmaz, alt-BOM atıl kalır ("karşılıksız kalır"ın mekanizması).
- 2026-11-05 (raw kuralı netleşti): lot/serial VEYA alt-BOM'u var → Raw-Critical; kalan → Raw-Commodity. Eski ayrım (611/262) şuydu: lot/serial + altBOM + fason-rota + (tek-satıcı VE fiyat≥$5) + 6 fonksiyon-kritik → Critical. Yeni kuralla 171 ürün (fason yapraklar, tek-satıcı pahalılar, BOM'suz fonksiyon parçaları) Commodity'ye geçti: Critical 440 / Commodity 433. TEKRMD01/04/05/08 arsivli (durum: aktif 1026 + arşivli 131 + taşınmaz 17 = 1174 ✓). Liste v2'de (`m2_master_1174_v2.csv`; v1 Excel'de açıkken kilitliydi, üzerine yazılamadı).
- 2026-11-05 (rota kuralı): 19'da rota kategoriye BAĞLANMAYACAK, 15'teki gibi ürün bazında taşınacak (Buy/Manufacture; fason satırlar M3'te ele alınacak).
- 2026-11-05 (master liste): `scratch/m2_master_1174.csv` — 1174 aktif şablonun tamamı tek tabloda (kapsam/hedef/rota/durum/not). Dağılım: FG 9 (8 cihaz adayı + N2TRAN06) / Semi 4 (kit) / Raw-Critical 704 / Raw-Commodity 294 / Spare 92 / Shop 54 / taşınmaz 17. Durum: aktif 1030 + arşivli 127 + taşınmaz 17 = 1174 ✓ (denklem tutuyor, açıkta ürün yok).
- 2026-11-05 (aktarım-dışı kuralları): All/Expenses ve All/Deliveries kategorileri HİÇ aktarılmayacak (hizmet/masraf/nakliye kalemleri). `default_code` boş olan ürünler HİÇ taşınmayacak. Bu iki kural master listeye uygulandı (17 satır `tasinmaz`).
- 2026-11-05 (D listesi): `scratch/m2_D_listesi.csv` — 22 ürün (cihaz-direkt kit-dışı = TEKRMD04-US düz BOM'unda satır, kit ağacında yok). B'den farkı: B hiçbir TEKRMD BOM'unda geçmez; D 04-US BOM'unda geçer (servis/yedek karakterli ekler). Kullanım: 16'sı yalnızca 04-US'te; 5'i ayrıca eski kodsuz "TekRMD Common Parts" BOM'unda (tarihi), N1FTNS81 ayrıca 4 TR kit-BOM'unda. Önerim: 20 Spare Parts (14 15-Spare + 5 kablo/kol/elcik/halka + ...), N1CARN03 Shop Supplies, N1FTNS81 Raw-Commodity. Kullanıcı incelemesinde (semi/raw yok).
- 2026-11-05 (D-altı temizliği): RPCKB030 B-inceleme listesine alındı (168 satır); D-altı etiketi kalktı, kurallar C/N/K/L1/B/L2/X. v6 açıkta 0.
- 2026-11-05 (M1WRRN04 reaktif): kullanıcı (a) dedi — B listesinden çıkarıldı (168→167), L2 kuralıyla Raw-Critical aktif (lot takipli). Dağılım: FG 9 / Semi 129 / Crit 421 / Com 432 / Spare 111 / Shop 55 / taşınmaz 17; durum aktif 1027 + arşivli 130 + taşınmaz 17 = 1174 ✓.
- 2026-11-05 (v8 final): kullanıcı 14 US-stoklu ürünü aktife aldı. BAZ kilitli (Crit 126 / Com 726 / Spare 113 / Shop 54 / FG 9 / Semi 129 / taşınmaz 17; aktif 1049 + arşivli 108).
- 2026-11-05 (M2 staging yazma): 1157 ürün test-matia'ya yazıldı, 0 fail (1045 aktif + 108 arşivli + 4 kodsuz kit). Maliyet 1308 şirket-bazlı yazıldı, çapraz doğrulamalı.
- 2026-11-05 (M4 staging partner): 420 kayıttan 417 aktarıldı (3 sistem kaydı taşınmaz), 0 fail. Temizlik: ilk yarım deneme 38 mükerrer bıraktı → silindi; şirket kopyaları (kendi şirketlerimizin 4 kopyası) silindi, gerçek şirket kartlarına vergi dairesi yazıldı (TR=SARIGAZİ). Doğrulama: 421 partner, vergi dairesi 32/32, mükerrer çiftler arşivli/aktif doğru.
- 2026-11-05 (M2 staging maliyet): 1308 şirket-maliyeti yazıldı, 0 fail; çapraz doğrulama OK (E3PCM203: TR 6951.2 / US 195.0). Dersler: execute_kw vals her zaman args içinde; force_company XML-RPC'de şirket değiştirmedi → res.users company_id yöntemi kullanıldı; 15 auth artık 4 argüman istiyor. Hepsi errors-log + Mem0'da.
- 2026-11-05 (staging): prod klonu `test-matia.cloudpepper.site` açıldı (id 01a1ac89, parent=prod 01a1a84c; klon otomatik neutralize). M2 yazma önce staging'de test edilecek, sonra prod'a.
- 2026-11-05 (3rd-party politikası): OCA/l10n-turkey 19.0 boş + 15'teki vergi dairesi Projetgrup'tan geliyormuş → OCA'da alınacak modül yok. Kural güncellendi (AGENTS.md + rules.md + docs/thirdparty.md): önce OCA/kaynak taraması, uygun pinli kopya (prosedür docs'ta), yoksa matiamobility_*; Projetgrup kapsam dışı.
- 2026-11-05 (matiamobility_base v2): vergi dairesi seçim listesi — `l10n.tr.tax.office` modeli (UNIQUE code) + 1053 GIB-kodlu seed + partner Many2one + ACL + tr.po; reviewer ONAY (bloklayan yok, 4 uyarı düzeltildi); push edildi (`da30243`+`142fe1b`). Staging kurulumu panelde bekleniyor (Update now + Apps'ten install).
- 2026-11-05 (M4 partner dry-run): 420 partner eşleşti (ülke/il OK, 1 hatalı il boş geçilecek, 13 daire modül kurulumundan sonra eşleşecek). Vergi dairesi alanı için modül kurulumu şart.
- 2026-11-05 (S2P prod eşitleme): staging→prod doğrudan kopya (15'ten değil; staging düzenlemeleri korunur). Sıra: yedek → base+tema kurulumu → ürün → kontak → maliyet. Supplierinfo/pricelist kapsam dışı (iki tarafta 0). TCMB stash'te.

## Açık sorular / engeller

- M2 staging yazma onayı: ürün (1157, dry-run temiz) + maliyet (1308, çapraz doğrulamalı) staging'e yazılsın mı? (Pazartesi/karar bekleniyor)
- M4 partner import: 420 partner dry-run temiz (ülke/il eşleşti, 1 hatalı il boş geçilecek); modül kurulumu panelde (Update now + matiamobility_base install staging) bekleniyor.

- M2-2 kategori eşleşmesi: Manufactured 145 → FG/Semi ayrımı (cihaz: 4 TEKRMD0x=FG, kit 4 ürün=Semi; alt parçalar raw — kullanıcı); Purchased 575 → Raw-Com/Raw-Crit ayrımı; Subcontracted 364 → hedef kategori (kullanıcıda).
- Liste-dışı evet'lerin hedefi (öneri sunuldu, karar kullanıcıda): Spare 51→Spare Parts; Purchased-consu 53→Shop Supplies; Purchased-product 17→Spare Parts (lazer saclar Standard Tail ailesiyle); Standard Tail mini-ailesi (~15) + Handle Arm ailesi (6) + tekiller (Cup holder, Tray, Remote Control, Foot Plates-Short)→ soru: üretim sürecekse FG/Semi, durduysa Spare Parts; TR-özel ambalaj 25→Shop Supplies önerisi.
- BOM-dışı 138 ürün + 25 TR-özel ambalaj = 163 satırlık inceleme listesi (`scratch/m2_bom_disi_urunler.csv`) kullanıcıda — `karar_evet_hayir` sütunu doldurulacak (evet=aktif, hayır=arşivli aktarım).
- 4 TEKRMD cihazın hangileri olduğu teyidi (kod~tekrmd 8 şablon bulundu: TEKRMD01-08; BOM'lu olanlar 02/03/04/06/07).

## Doğrulama logu (her "yaptım" sonrası)

| Tarih | Adım | Kontrol (MCP/SSH) | Sonuç |
|---|---|---|---|
| 2026-11-05 | M2 envanter (15 salt-okunur XML-RPC) | `scratch/m2_inv15.py` | TUTTU: UoM 24 aktif; kategori 8; template 1174 aktif (+9 arşiv); tracking none 1022/lot 139/serial 13; type storable 1096/consu 68/service 10; supplierinfo 1563 (şirket1 1393/şirket2 109/şirketsiz 61); pricelist 2 (TRY 2 item, USD 121 item) |
| 2026-11-05 | M2 19 karşı taraf (MCP salt-okunur + fields_get) | MCP search_records + `scratch/m2_fields19.py` | TUTTU: şirket 2 doğru; kategori 10 (All+9); ürün/supplierinfo/pricelist 0 (henüz taşınmadı); UoM 20 (15'ten 8 eksik); BULGU: 19'da `uom.category` modeli YOK + `uom.uom` alanları değişmiş (`category_id/uom_type` yok; `factor/relative_factor/relative_uom_id` var) |
| 2026-11-05 | M2-1 kapanış (UoM onayı) | kullanıcı kararı + 15 UoM-kullanım sayımı | TUTTU: 8 birim açılmayacak (kullanıcı). Doğrulama: 1174 aktif şablonda kullanılan UoM'ler yalnızca Units 1030 / mm 108 / m 16 / kg 10 / g 5 / L 3 / in 2 — hepsi 19'da mevcut, açılması reddedilen 8 birimi kullanan ürün SIFIR |
| 2026-11-05 | N2TRAN06 ağacı + TR/US BOM farkı | `scratch/m2_n2_us_tr_diff.py` | TUTTU: N2TRAN06 (US BOM 1716, 16 satır) ağacı 17 şablon, TEKRMD ile ortak 0. CSV 155→138 güncellendi. TR+US BOMu olan 6 şablondan yalnızca Packaging Kits (N2PGAN02) farklı: TR 29 satır / US 6 satır (ambalaj malzemeleri ülkesel); diğer 5 çift birebir aynı |
| 2026-11-05 | İnceleme listesi v2 (163 satır) | `scratch/m2_review_list.py` | TUTTU: 138 BOM-dışı + 25 N2PGAN02-TR-özel ambalaj. Sütunlar: kod/ad/kategori/tip/tracking + kullanıldığı BOM'lar (44 üründe 50 kullanım) + kaynak_not + boş `karar_evet_hayir` (kullanıcı dolduracak) |
| 2026-11-05 | Aktarım-dışı kurallar uygulandı | CSV filtre (Expenses/Deliveries + kodsuz) | TUTTU: 17 satır düştü (163→146). Düşenler: Arge Hizmet/Malzeme, Hizmet, Ofis Malzeme, Delivery charges, GÜMRÜK MASRAFI/VERGİSİ, KDV, NAVLUN + kodsuz 8 (2×Gift Card, Service, TekRMD Common Parts-eski, adı kod-görünümlü 3: P3CPIN23/29, RSCNB10, n1bxrn20) |
| 2026-11-05 | S2P kod (prod) | yedek `01a1adcf` complete + Apps List + base install + OCA attach | TUTTU: prod 79→81 modül; base 1.2.0 (1053 daire) + web_responsive 19.0.1.1.1 staging ile aynı sürüm; servis active |
| 2026-11-05 | S2P ürün (staging→prod) | `s2p_products.py` --write + kod-eşleşme rebuild | TUTTU: 1157/1157 (1049 aktif + 108 arşiv), 0 fail; kategori/UoM/vergi/rota tam eşleşti |
| 2026-11-05 | S2P kontak (staging→prod) | `s2p_partners.py` --write (6 klon-orijinal atlandı) | TUTTU: 415/415, 0 fail; prod toplam 421 (404 aktif + 17 arşiv) staging ile birebir |
| 2026-11-05 | S2P maliyet (staging→prod) | `s2p_costs.py` --write + E3PCM203 spot-check | TUTTU: 1329 fiyat (TR 1087 + US 242), 0 fail; E3PCM203 TR 6951.2 / US 195.0 iki tarafta OK |
| 2026-11-06 | TCMB staging test (base 2.0.0) | upgrade + cron kaydı + canlı çekme + 4-gün backfill + EUR | TUTTU: cron aktif/günlük; USD 0.02001645; backfill 3 created + 1 skipped + 0 error; EUR 0.01780903 |
| 2026-11-06 | TCMB prod (base 2.0.0) | yedek `01a1aff0` sonrası upgrade + canlı çekme | TUTTU: cron aktif; USD kuru staging ile aynı; günlük işleyecek |
| 2026-11-06 | Supp+fiyat staging (15→staging) | `m2_supp_price.py` --write + onarım | TUTTU: supp 1549 (127 fail→tamir+retry 0 fail; 1363 şirket onarımı); PL 2 liste + 123 item; dağılım 15 ile tutarlı (-14 ✓) |
| 2026-11-06 | Supp+fiyat prod (15→prod) | yedek `01a1b04f` + `--prod --write` | TUTTU: supp 1549 + 2 liste/123 item, 0 fail; dağılım staging ile birebir |
| 2026-11-06 | M3 BOM staging (15→staging) | `m3_bom.py` --write (İş Emirleri açıldı) | TUTTU: 6 WC (TR 750TL) + 504 BOM + 1456 satır + 146 op, 0 fail; M3M2MN10 normal teyitli |
| 2026-11-06 | M3 BOM prod (staging→prod) | yedek + İş Emirleri + rota + `m3_bom --prod` | TUTTU: 6 WC + 504 BOM (487 aktif) + 1456 satır + 146 op + kullanıcının 2 op'u = 148, 0 fail |
