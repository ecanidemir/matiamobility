---
id: qc-electronic-flow-design
title: Elektronik MO zinciri: talimat + üretim takip formu + kalite kontrol tasarımı
kind: design
status: done
---

## Objective
Elektronik ürünlerdeki MO akışını Odoo'ya taşımak:
talimat (PDF) -> üretim takip formu (üretici, MO boyunca) ->
kalite kontrol (depo girişi). Klasör: Desktop\gkk\elektronik
(Forms 14 takip formu + Work_Instructions 16 talimat).

## Evidence (2026-12-22)
- Takip formu yapısı (MTRFR1406 Main Box 5sf, MTRFR1402 kablo 2sf):
  başlıkta Seri/Lot No, Üretim Emri No, üretim tarihleri, üretici/imza,
  kullanılan talimat no+rev, bileşen seri/firmware bilgileri (Main Box),
  rework/açıklama alanı; test tablosu (Test No, İsmi, Yöntem, Kabul
  Kriteri, Kabul/Ret); footerda Kontrol Yapan + Onaylayan imzaları,
  kontrol tekrar no (rework döngüsü: ret -> tamir -> tüm testler tekrar).
- 14/14 ürün kodu prod'da var; hepsi manufactured, **hiçbirinde plan yok**,
  E2SWAN02 hariç talimatları da yok (kit talimatı MTRWI1319 rev01 mevcut -
  elektronik MTRWI1412 ile aynı üründe çift kayıt riski).
- Tracking: E2UPAN02+E2MBAN03 serial; 5 ürün lot; E2SWAN02/E2CBAN03/05/06/07 none.
- 2 genel talimat (MTRWI1403 PCB temizleme, MTRWI1406 kumanda eşleştirme) kodsuz.
- qc.check modeli production_id+lot_id destekliyor; tracked üründe lot zorunlu.

## Proposal (kullanıcı kararına sunuldu)
1. Talimatlar: 14 kodlu PDF -> product.document(instruction) (hazır desen).
   E2SWAN02 çifti ve 2 genel talimatın bağlanacağı yer soruldu.
2. Üretim takip formu = qc.plan'e ikinci tip: plan_type
   incoming|production_tracking; tek aktif plan kısıtı (template,type)'a göre.
   Test satırları plan kriterleri (İsim/Yöntem-not/Hedef). İthalatı:
   PDF tablo parse denemesi vs elle giriş (karar soruldu).
3. Takip kaydı: qc.check (MO+lot/seri bağıyla), başlık alanları:
   traceability_info (bileşen serileri), rework_note; üretici doldurur,
   kontrolcü onaylar. MO done kapısı: tracking planı olan üründe onaysız/
   eksik takip ile bitirme yok. Ret durumunda tekrar kaydı (tekrar no).
4. Depo kalite kontrol: bu ürünlerde şu an plan yok; takip formundaki
   kontrolcü onayı kapı ise Adım 3 yeterli; ayrıca giriş kontrolü
   istenirse mevcut incoming plan tipiyle ayrıca kurulur. (Soruldu.)

## Kapsam düzeltmesi (kullanıcı, 2026-12-22)
- Üç halkalı zincir TÜM ürünlerde değil; yalnız elektronik iş merkezindeki
  MO'lar için. Diğer ürünler (kaynak/kit montaj vb.) talimat + mevcut
  kontrol planı düzeninde kalır.
- Kanıt: 14 form ürününün 13'ü qc_workcenter_id=Elektronik Alanı (id2);
  E2SWAN02 Montaj Alanı (id1) olmasına rağmen takip formu var.
- Sonuç: production_tracking planı yalnız bu 14 ürüne tanımlanır; MO
  kapısı da bu ürünlerle sınırlı (kapsam ölçütü tracking planı varlığı).

## Uygulama faz 1+2 (2026-12-22)
- Talimatlar: 14 kodlu elektronik talimatı staging+prod'a product.document
  (instruction) olarak aktarıldı (toplam instruction dokümanı 56:
  kaynak 19 + kit 23 + elektronik 14; E2SWAN02'de elektronik ikinci kayıt).
  2 genel talimat atlandı (kullanıcı kararı).
- Kod (commit 0ae71b1, 19.0.1.3.408): plan_type (incoming/
  production_tracking), tek-aktif kısıtı tip bazlı, UNIQUE(template,
  type, version) migration'ı, plan.line.description (Yöntem),
  check.line.description snapshot, check'te traceability_info +
  rework_note + plan_type related. Freeze: MO kaynaklı kontrol tracking
  planını, diğerleri incoming'i dondurur (_expected_active_plan).
- Veri: 14 takip formu PDF'i tablo geometrisiyle ayrıştırılıp staging'de
  production_tracking planları oluşturuldu (scratch/create_tracking_plans.py;
  orijinal PDF plana ir.attachment). Satır sayıları: 12/6/14/9/7/20/13/14/
  4/11/61/5/5/5. Bilinen eksikler: Main Box test 19 (sayfa 4 numarasız
  satırlar), MB kablo 58-60; E2CBAN05/07 kriterleri "Uygun" olarak yamalandı.
- Prod: talimatlar aktarıldı; tracking planları prod upgrade'i (19.0.1.3.408,
  Apps) SONRASI oluşturulacak (plan_type alanı gerekli).
- AÇIK: MO kapısı davranışı (tracking onayı olmadan kapatma), rework'te
  tekrar testi (mevcut tek-kontrol kısıtı + concession NCR deseni),
  elektronik ürünlerin incoming planları (depocu GKK).

## Veri temizliği (2026-12-22)
- Yöntem metni kriter metnine birleştirildi (186 satır: "Test Adı – Yöntem");
  ayrı Method alanı/sütunu kaldırıldı (19.0.1.3.410, commit 095a404).
- Temizlik: Main Box bölüm başlığı tekrarı 17 satırdan söküldü, sona
  sızan "Uygun" kriter artıkları temizlendi, "emin olunulur->olunur".
  İlk temizlik turunda MB kablo setinde 33 satır yanlışlıkla kırpıldı;
  kaynaktan yeniden ayrıştırılarak onarıldı (scratch/repair_mb_cable_lines.py).
- BİRLEŞTİRİLMEDİ: MB kablo setindeki 29 tekrar — her kabloya ayrı test
  (formun yapısı bu), birleştirme per-cable işaretlemeyi bozar.
- Parser (scratch/create_tracking_plans.py) aynı kurallarla güncellendi:
  bölüm ön eki yok, Uygun sızıntısı temizliği, yazım düzeltmesi.
  Prod planları upgrade sonrası bu parserla temiz oluşacak.
- Kalan bilinen eksikler: Main Box test 19, MB kablo 58-60 (PDF sayfa
  kırılımı ayrıştırma boşlukları; orijinal PDF'ler planlarda ekli).

## Detaylı plan (kullanıcı cevaplarıyla, 2026-12-22)
Kararlar: başlatmayı operatörün kendisi yapar; süre MANUEL dakika
(mevcut manual_duration + produce wizard); tek operatör (devretme yok);
form birimi ürünün takip tipine göre (seri/lot/MO); ret durumunda AYNI
kaytta rework + tekrar test; son onay ÜRETİM SORUMLUSU; talimat ilk fazda
PDF olarak gösterilir.

### Faz A — Operatör sayfası (MO formu üzerinde sayfa)
- Elektronik iş merkezi MO'larında formda "Operatör" sayfası +
  Başlat/Bitir butonları; Başlat: x_operator_id + x_operator_start
  damgası (mrp.production'a yeni alanlar). Bitir: tracking check
  tamamlanmışsa manuel_duration yazılır, bitiş damgalanır.
  Başlatan≠bitiren kilidi (yönetici istisnası audit notuyla).
- Talimat PDF'i sayfada popup/embed; adımlar sonraki faz.
- Tracking check'te repeat_no (Kontrol Tekrar No) + rework_note:
  ret durumunda kayıt draft kalır, rework açıklaması yazılır, tüm
  testler tekrar işaretlenir, repeat_no artar; bitirme yalnız pass
  (veya concession NCR) ile. Mevcut immutable-done kuralı korunur.

### Faz B — Depo GKK halkası + üretim sorumlusu onayı
- Tek-kontrol kısıtı tipe göre gevşetilir: MO başına tip başına tek
  kontrol (tracking + incoming aynı MO'da yan yana).
- MO kapısı tip-bilinçli olur: tracking planı varsa tracking pass,
  incoming planı varsa incoming pass; ikisi de zorunlu (olan için).
- Depo kontrolü bitince üretim sorumlusuna (mrp manager grubu)
  aktivite/bildirim; sorumlu iki formu da inceler, MO'yu kapatır.
  Stok, mevcut akışta MO kapanışında ana lokasyona girer; fiziksel
  bekleme ayrı lokasyon gerektirmez (ürün operatörden depoya fiilen
  geçer, sistemde stok kapanışla girer — tutarlılık notu plana işlendi).
- Fail senaryosu: mevcut concession NCR köprüsü aynen çalışır.

### Faz C — Talimat sıralı adım dönüşümü
- instruction plan tipi; adımlar satır (metin+görsel alanları),
  revizyon yaşam döngüsü planlardaki gibi. Önce elektronik 14,
  sonra kit/kaynak. PDF'ler referans olarak kalır.

### Senaryolar
- Unutulan başlat: süre manuel girildiği için veri bozulmaz; başlat
  damgası audit için durur, fark büyükse uyarı düşünülebilir.
- Kısmi üretim: mevcut find-or-create + kapama miktarı mantığıyla
  tranche bazlı tracking kayıtları.
- Seri split MO: her seri ayrı MO = ayrı takip kaydı (mevcut desen).
- Vardiya: kapsam dışı (tek operatör kararı).

## Faz A uygulama kanıtı (2026-12-23, staging)
- Commit e522296: qc 19.0.1.3.424 + manufacturing 19.0.1.2.76.
  mrp.bom x_operator_tracking + Ayarlar sayfası; mrp.workorder operatör
  damgaları/durum/aksiyonlar; yeni/bağımsız Operator Page (WO listesi +
  sade detay); check repeat_no + attempt modeli + action_retest;
  produce wizard sole_duration operatör dakikasından ön-doldurulur.
- Smoke (scratch/smoke_operator_flow.py): E2CBAN04 BoM işaretlendi,
  test MO (WHTR/MO/26-01891) -> Başlat (damga+tracking check QC/2026-0002
  auto-create 0/6) -> 1 fail + rework -> action_retest (attempt snapshot,
  repeat_no=1) -> tüm pass -> check finish -> 25dk -> operator finish.
  MO sonra iptal edildi; done check audit olarak staging'de kaldı.
- Pilot işareti staging'de E2CBAN04 BoM'unda aktif (1 flagged).
  Prod: önce kullanıcının Apps upgrade'i (2 modül), sonra işaret.

## Süreç haritası v3 (kullanıcı saha akışı, 2026-12-23)
Gerçek akış: Sorumlu MO'ları inceler -> üretilecek miktarı seçer
(qty 10/40) + uygunluk kontrolü + MO formu çıktısı -> depo bileşenleri
çeker (kısmi olabilir, eksik sonradan elle forma işlenir) -> sorumlu
operatöre "başla" der -> operatör talimat+takip formlarıyla üretir
(fire/süre forma yazılır) -> kaliteciye teslim -> kalite formu ->
tüm çıktılar sorumluya -> süre/fire/lot bilgileri MO'ya işlenip kapatılır.
Hedef: çıktı devirleri Odoo içine; ana çıktı (MO formu) kalabilir.

Tasarım karşılıkları:
- Serbest bırakma halkası YOKTU, eklenecek: x_release_dt/by
  (mrp.production), yalnız sorumlu (mrp manager) veya MO user_id
 _release eder; operatör listesi yalnız release edilmiş işleri gösterir.
- Miktar seçimi = mevcut qty_producing alanı (sorumlu girer).
- Uygunluk = mevcut komponent uygunluk/rezervasyon görünümü.
- Fire: operatör sayfasında beyan alanı (bitmiş fire adedi + not);
  resmi scrap kaydı kapatışta yöneticide (mevcut scrap akışı).
- Süre: operatör dakikası bilgilendirme; resmi süre wizard'da
  (ön-doldurma mevcut).
- Lot/seri: operatör sayfası salt-okunur gösterir; seçim/kayıt
  kapatma wizard'ında (sonradan gelen lot elle yazılır -> wizard).

Konum düzeltmeleri:
- Operatör sayfası Kalite'den Manufacturing > Operations altına taşınır;
  klasik Work Orders menüsü (mrp.menu_mrp_workorder_todo) pasife alınır,
  yerine özel operatör iş emirleri sayfası geçer.
- Açılış bug'ı: action views eval formatı yanlıştı (view_mode anahtarı),
  klasik form açılıyordu; doğru format view_id+view_mode_id ile düzeltilecek.

## MO üzerinde yönetici inceleme sayfası (2026-12-23, kullanıcı önerisiyle)
- MO formuna "Operatör & Takip" sayfası: release bilgileri, operatör
  damgaları+süre, tracking check özeti (durum/verdict/tekrar no +
  forma link), deneme geçmişi özeti, bileşen fire/not satırları
  (salt-okunur), üretilen lot/seri. Sorumlu buradan inceler, sonra
  mevcut Produce ile kapatır (wizard süre/lotları buradaki beyanla doldurur).
- Ayrı QWeb özet raporu şimdilik yok; istenirse Faz D'de imzalı
  çıktı olarak eklenir (mevcut MO/takip çıktıları zaten var).

## Geliştirme politikası (kullanıcı, 2026-12-23)
Prod'a geçiş ERTELENDİ. Tüm geliştirme, bug yakalama ve iyileştirme
staging'de yapılır; her şeyden %100 emin olunmadan prod'a geçilmez.
Prod'daki mevcut GKK planları/talimatlar olduğu gibi durur, Faz A
kodları prod'a ancak ayrı onayla girer.

## Detaylı plan v2 (2. tur kararlarıyla, 2026-12-22)
Kararlar: depo halkası A akışı (MO kapanmadan 2. kontrol, sorumlu
kapatınca stok girer); tracking formunu OPERATÖR bitirir, giriş
kontrolünü BAŞKA biri (kaliteci) yapar; deneme geçmişi tutulur;
süre operatör sayfasında girilir, yönetici kapatırken wizard'a bakar/
girilir; başlat zorunlu, sıfırlama yönetici; bildirim MO sorumlusuna
(user_id); operatör sayfası MO formundan ayrı YENİ sayfa, kapsam ilk
fazda tracking planı olan ürünler (sayfa genel tasarlanır).

### Faz A — Operatör sayfası (yeni, bağımsız sayfa, WO bazlı)
- MO formu İÇİNDE sayfa YOK; tamamen yeni sayfa. Liste birimi MO değil
  **workorder (iş emri operasyonu)**: tıklayınca MO formu DEĞİL operatör
  detay sayfası açılır. Sade tasarım — yalnız operatörün işi için gerekli bilgi.
- Liste (mrp.workorder): tracking planlı ürünlerin bekleyen/başlamış
  operasyonları; sütunlar: İş Emri, Ürün [kod] ad, Miktar,
  Durum (Başlamadı/Devam Ediyor/Bitti), Talimat linki, Takip linki.
- Kapsam işareti: BoM'a "Operatör sayfasında takip et" alanı (mrp.bom
  üzerinde durur), yönetimi Kalite > Ayarlar altında YENİ SAYFADAN
  (BoM formu değil): reçete listesinde toplu işaretleme (inline
  checkbox), ürün/tip filtresi, tracking planı var/yok göstergesi.
  Bilgisayarsız atölye işleri (örn. talaşlı imalat) işaretsiz kalır;
  mevcut düzenle MO'dan yönetici yürütür, talimat + boş form çıktısı
  operatöre verilir, dönüşte kayıt MO'dan girilir. Aynı ürünün
  fason/üretim reçeteleri ayrı işaretlenebilir.
- Detay (workorder'a özel sade form): ürün + miktar, MO referansı (düz
  metin), talimat PDF popup, bileşen özeti (BoM'dan, salt-okunur),
  Başlat (operatör+datetime, WO üzerinde alanlar), tracking forma
  git/bağlantı durumu, süre girişi (WO'da), Bitir (tracking pass şartı).
  Fazla bilgi (fiyat, stok durumu vb.) gösterilmez.
- Tracking check: repeat_no alanı + attempt geçmişi modeli
  (deneme no, kalan testler snapshot, rework notu, tarih/kullanıcı).
  Ret -> "Tekrar Test Et": attempt snapshot'lanır, sonuçlar sıfırlanır,
  repeat_no artar, aynı kayıt devam eder. Bitirme yalnız tüm pass
  (veya fail + concession NCR akışı).
- Süre: operatör dakikası MO'da saklanır; produce wizard default'u bu
  değerden beslenir, yönetici onaylayıp kapatır (resmi süre wizard'da).

### Faz A kesinleşen kararlar (3. tur, 2026-12-22)
- Sayaç YOK: çekirdek WO sayaç kullanılmaz; Başlat yalnız durum
  damgası (kim/zaman). Süre: operatör sayfada dakika girer (WO'da
  saklanır), yönetici kapatma wizard'ına bakarak girer — wizard
  bu değerle ön-doldurulur, resmi süre yine wizard'da yazılır.
- Kullanıcılar kişisel; pilot tek ürün: E2CBAN04.
- Lot/seri seçimi mevcut wizard'da kalır; operatör sayfası lot/seri
  bilgisini salt-okunur GÖSTERİR (bileşen rezervasyon lotları +
  üretilecek lot/seri varsa).
- Başlat zorunlu; yanlış başlatmayı yalnız yönetici sıfırlar.

### Faz B — Depo halkası (incoming) + sorumlu onayı
- İkinci kontrol: aynı MO'da incoming tipinde (freeze tip seçimi
  aksiyon context'iyle: operatör=tracking, depo=incoming;
  _check_single_check tip bazlı gevşetilir).
- Görev ayrımı kuralı YOK (kullanıcı kararı, 2026-12-24): personel az
  olduğu için işi yapan operatör ile kalite kontrolünü yapan kişi aynı
  olabilir. Blokaj/kıyaslama yapılmaz; yalnız kim/zaman damgaları
  audit izi olarak durur (operatör damgası ≠ inspector olabilir, ama
  eşitliği engellenmez). Dört-göz plan onayındaki preparer≠reviewer
  kuralı bundan ayrıdır ve kalır (plan revizyonlarında mevcut).
- MO kapısı tip-bilinçli: var olan her tip pass olmadan kapanmaz.
- Depo kontrolü bitince MO sorumlusuna (user_id) mail.activity;
  sorumlu formları inceler, MO'yu kapatır -> stok ana lokasyona girer.

### Faz C — Talimat sıralı adımları
- instruction plan tipi, adım satırları (metin+görsel), revizyon
  yaşam döngüsü mevcut plan deseniyle. Önce elektronik 14.
- Görünüm: adım adım tek ekran (görsel üstte, metin altta, İleri/Geri,
  ilerleme), yanında "tam PDF" geçişi. Faz A'da PDF tam ekran popup.

### Operatör detay sayfası akışı (Faz A)
- Talimat: tam ekran PDF görüntüleyici (kaydır/zoom), popup deseni mevcut.
- Takip formu: detayda özet (tamamlanan test sayısı, durum) + "Forma Git"
  ile check formu açılır; satırlarda Pass/Fail + Not, ret durumunda
  rework alanı ve Tekrar Test Et. Bitir yalnız form pass ise aktif.
- Tablet ergonomisi: büyük dokunmatik butonlar, tek kolon akış.

## Open questions — cevaplar/kanıt (2026-12-22)
- E2SWAN02: iki dosya FARKLI dokümanlar (kit MTRWI1319: 4sf/749 kelime
  "Montaj Talimatı"; elektronik MTRWI1412: 16sf/2054 kelime "Üretim
  Talimatı"; benzerlik %31). İkisi de eklenebilir; popup en yeni kaydı
  (elektronik) açar. Öneri: ikisi de kalsın, elektronik talimatı da ekle.
- Genel talimatlar (PCB temizleme, kumanda eşleştirme): KULLANICI KARARI
  şimdilik aktarılmasın, sonra düşünülür.
- Zincir: takip formu (üretici kontrolleri) SONRASI depoda GKK var
  (depocu yapar) — incoming plan tipiyle ayrıca kurulacak, bugün
  eksik liste Doküman Takibi'nden çıkarılacak.
- Test satırları: elle giriş İSTENMİYOR, parse denendi ve uygulanabilir:
  PyMuPDF find_tables tabloyu buluyor; hücre metni boşlukları yutuyor ama
  kelime-koordinat (words) çıkarımı boşlukları koruyor — başlık x
  konumlarından sütun dilimleme ile satırlar (No/İsim/Yöntem/Kabul
  Kriteri) yeniden kurulabiliyor (Main Box + kablo örneklerinde doğrulandı;
  scratch/try_parse_words.py, table_dump_mainbox/cable.txt).


## Canli test kapanisi (2026-12-28)
- Ters fallback CANLI kanitlandi: yalniz production_control plani olan urune PO irsaliyesi acildi, action_open_qc_checks production_control planini dondurdu (plan 541, check plan_type=production_control). Test PO'lari temizlendi.
- Approve cift-plan guard'i CANLI kanitlandi: gecici urunde production_control onaylandi, ardindan incoming taslaginin onayi cift engeliyle reddedildi ('already approved and active ... Deactivate it first'). Test verisi ve gecici grup uyeligi geri alindi.
- Kalan tek madde: prod pilot verisi (kullanicinin %100 emin olma kosulu; staging Faz A/B/C + karantina motoru devrede dogrulandi).


## Mutabakat notu (2026-12-29, ana oturum)
- Prod'a pasif aktarim tamamlandi (336 plan, tumu pasif; 0 aktif, 0 check). Prod modulu su an .581 (giris kontrol oturumu upgrade'leri dahil).
- KRITIK baglanti: prod'da loc7/loc21 inactive+bos. Herhangi bir incoming/production_control plani aktiflestirilmeden once mutlaka aktiflestirilmeli (bkz. qc-incoming-form-ux-audit kapanis notu).
- Kalan: kullanicinin staging'de 62 taslak talimat planini gozden gecirip onaylamasi, prod'da plan aktivasyon kararlari, urunu Odoo'da olmayan 15 kodun formlari (urun tanimi gerekli), kodsuz genel dokumanlarin baglama karari.


## Prod pasif+onaysiz politikasi (2026-12-29, kullanici karari)
- Staging->prod delta senkronu tamam (330 plan guncellendi, 6 onayli kopya icerigi birebir oldugu icin atlandi, 3 kodsuz/test urunu atladi).
- KULLANICI KARARI: prod'da tum planlar/talepler PASIF ve ONAYSIZ olacak. Prod'da reviewed_by/review_date SQL ile temizlendi (6 plan), kalan aktif 1 plan (E1BXRN07 Rev0, ilk delta denemesinde kilitte kalmis) RPC ile pasife alindi. Dogrulama: prod aktif=0, onayli=0.
- QC lokasyonlari QC olarak yeniden adlandirildi: staging loc7/1612/21, prod loc7/21 (kod .582, QC_LOCATION_NAMES QC+eski adlar; resolve iki ortamda da olculdu: staging WHTR stocked 1612, WHUS 21; prod 7/21).
- Staging refresh oncesi delta senkronu yapildi; refresh'te kaybolacaklar: staging chatter gecmisi, test stoklari/check'leri (QC-AUDIT serisi), kodsuz 1 incoming plan (3 satir). Prod kopyalari guncel.


## Kapatma turu (2026-12-29, ana oturum)
- Prod QC lokasyonlari QC adiyla yeniden adlandirildi ve aktiflestirildi (loc7 WHTR/QC, loc21 WHUS/QC; kanit RPC + resolve olcumu iki ortamda).
- Prod politikasi (kullanici): tum planlar/talepler PASIF + ONAYSIZ. Dogrulandi: aktif 0, onayli 0. Aktivasyon karari kullanicida (pilot sonraki turda birlikte secilecek).
- Staging delta senkronu prod'a islenip kiyaslama yapildi (336 plan anahtari birebir; kodsuz 1 plan hariç).
- Staging kriter mukerrerleri (10 cift) birlestirildi (dusukler pasif, satir kaybi yok); denetim test urunlerinin 3 satiri kanonik kritere baglandi. Aktif pair planlarinda kütüphanesiz satir kalmadi.
- WHTR staging dedupe (loc1612->loc7) kullanici karariyla ATLANTI: refresh sonrasi staging prod'dan tek loc7 ile gelir.
- Kalan (kullanici): 62 taslak talimat plani incelemesi/onayi, urunu olmayan 15 kod icin urun tanimlari, kodsuz genel dokuman baglama karari, prod plan aktivasyonlari (pilot secimi).

## Kapatma (2026-12-30, kullanici karari)
- Tasarim + uygulama bu bilet altinda tamamlandi: Faz A (operator sayfasi), Faz B (depo GKK halkasi + sorumlu onayi), Faz C (talimat adimlari), karantina motoru, prod'a pasif aktarim (336 plan, kullanici politikasiyla pasif+onaysiz), QC lokasyonlari QC adiyla aktif. Canli kanitlar yukaridaki kapanis turlarinda.
- Kalan maddeler kod/tasarim iski degil, kullanici kararlari; bilgi kaybolmasin diye burada birakilip bilaistek ayri biletlerle takip edilecek:
  1. 62 taslak talimat planinin staging'de incelenip onaylanmasi
  2. Urunu Odoo'da olmayan 15 kod icin urun tanimlari (formlari baglanacak)
  3. Kodsuz genel dokumanlarin (2 genel talimat) baglama karari
  4. Prod'da plan aktivasyonlari ve pilot urun secimi (lokasyonlar hazir: loc7/loc21 aktif)
- Bilet kullanici talimatiyla done kapatildi; maddeler istenirse yeni bilet(ler) acilir.
