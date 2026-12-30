# NCR sadeleştirme — "sıradaki iş nerede?" (öneri, kod yazılmadı)

> Durum: taslak öneri (kullanıcı onayı ile `orchestrator`'a devredilir). Kod/view değişikliği YOK.
> Kapsam: `matiamobility_qc` NCR formu + Repair iş formu. Yeni state/model/workflow YOK.

## İhtiyaç (kanıt)

- Kullanıcı bulgusu (26-00069, staging): tamir `done` olduktan sonra ne yapılacağı belirsiz. Kayıt `decided/rework`, hüküm `fail`, `rework_verified_by/date` boş — Kapat hem eksik alan hem `fail` yüzünden bloklu, ama form bunu tek yerde söylemiyor.
- Form kanıtı (`views/ncr_views.xml`):
  - 6 sekme: Affected Products, Description & Evidence, Containment & Segregation, Evaluation & Decision, Repair, Closure & Traceability + header'da 7 buton (Submit, Split, Record Decision, Start Next Repair Round, Record New Decision, Close, Cancel) + `statusbar` + `execution_status` rozeti.
  - Evaluation sekmesi tek ekranda ~20 koşullu alan (risk, decision, concession üçlüsü, rework talimat/etki, CAPA, dağıtım/advisory/müşteri/tedarikçi bildirimleri). Hepsi ISO için server'da zorunlu, ama görsel olarak aynı ağırlıkta.
  - Repair sekmesi: iş listesi + doğrulama dörtlüsü (`rework_verification`, `rework_verdict`, `rework_verified_by`, `rework_verify_date`) + `conditional` ise ek taviz üçlüsü. Evaluation'da aynı `verdict` gizli gösterge olarak duruyor (çift yer hissi).
  - `matia_ncr_gate` JS eksik alanları `danger` bildirimde sayıyor, ama hangi sekmede olduklarını söylemiyor.
- Sonuç: kullanıcı "hangi rol, hangi sekmede, hangi alanı" sorusuna cevap bulamıyor.

## Amaçlanan sonuç

- NCR'yi açan kişi 10 saniyede şunu görür: **sıradaki iş kimde, hangi sekmede, hangi alan/buton**.
- ISO kapıları aynen kalır (server `_check_*` değişmez); sadeleşme yalnız görünüm + yönlendirmedir.
- TR/EN aynen (`_` + `tr.po`); stored alan eklenmez (deploy penceresi riski yok).

## Kapsam

- İçinde: NCR form banner + bağlamsal buton + açılış tek sekme + Evaluation'da "gerekirse" grubuna toplama + karar/doğrulama mini-formları (Kaydet + Submit) + Closure kontrol listesi görünümü.
- Dışında: yeni state, yeni model, e-imza, CAPA modülü, advisory otomasyonu, rapor değişikliği, yetki matrisi değişikliği, mobil tema.

## Gözlenebilir başarı

- 26-00069 benzeri kayıtta (tamir `done`, doğrulama eksik) formun üstünde tek cümle: rol + eylem + sekme adı (TR/EN).
- Draft → Submit → Decide → Repair Finish → Verify → Close yolu staging'de TR ve EN kullanıcıda tıklamayla bulunur, soru sorulmaz.
- `lint_i18n --strict` 0/0, XML parse temiz, `-u matiamobility_qc` sonrası manuel teyit.

## Öneri (4 parça, hepsi geri alınabilir)

### 0. Karar: bağlamsal buton + pencereden giriş, form rapor (2026-11-20, kullanıcı önerisi — KABUL, kademeli)
- Kullanıcı önerisi: üstte yalnız sırası gelen işin butonu görünür (Start Next Repair Round / Record New Decision gibi), tıklayınca açılan pencereden girilir; formda girilen veriler rapor gibi görünür; sırası gelmeyen/ilgisiz buton görünmez; her buton yalnız ilgili kişinin görebileceği şekilde.
- Hüküm: mantıklı, mevcut mimariyle uyumlu. Zaten `split/redecide/create/consume/evidence` wizard (`target="new"`), form `submitted` sonrası büyük ölçüde `readonly` — öneri bunu tamamlar, tersine çevirmez.
- Kademeli sınır (YAGNI): form bir anda tamamen salt-okunur yapılmaz. Draft'ta muhabir inline yazar (ek + düzeltme gerekir); `submitted` sonrası form rapor gibidir (zaten readonly), girişler buton/wizard ile. Karar-wizard'ı bu fazda YOK (karar inline kalır; doğrulanmış ihtiyaç olursa ayrı bilet).
- Buton görünürlüğü `state` bazlıdan adım bazlıya geçer: `Close` yalnız doğrulama tam + hüküm `pass/conditional` (+ transfer/hurda hazır) iken; `Start Next Repair Round` / `Record New Decision` yalnız hüküm `fail` iken; `Record Decision` yalnız değerlendirme eksiği yokken. Teknik not: `invisible` client'ta değerlendirilir, görünürlük için gereken hesap alan view'da taşınır (`store=False` hedefi); server `_check_*` aynen kalır (güvenlik wizard'a taşınmaz).

### 1. Tek "Sıradaki" bandı + bağlamsal buton (en yüksek değer, en düşük risk)
- Mevcut `execution_status` + `state/decision/verdict`ten türetilen `store=False` tek cümle, formun en üstünde `alert`:
  - Örnek: `Sıradaki: Doğrulamayı kaydet (Tamir) — Yapabilir: Elif, Enes`.
- Rol adı yerine isim (2026-11-20, kullanıcı kararı — KABUL): kullanıcı az, bantta `Müdür/Depo` yerine o adımı yapabilecek kişilerin isimleri yazılır. Teknik: `x_next_step` anahtarı sabit kalır (çeviri Selection), yanına `store=False` `x_next_step_actors` (isim listesi, grup üyelerinden; çeviri yok) eklenir; bant iki parçayı birlikte gösterir. Butonlardaki `groups=` aynen (güvenlik gruptan, isimler bilgilendirir).
- İsim listesinde sistem yöneticisi görünmez (2026-11-20, kullanıcı kararı): `base.group_system` üyeleri (Administrator dahil) listeye yazılmaz — bant sorumlu kişileri gösterir, `Administrator` kalabalığı olmaz. Admin bantı görür (bant grup kısıtlı değil) ve admin tüm yetkilere sahiptir (ayrı bilet `ncr-ux-06`).
- Aynı çözümleyici buton `invisible` koşullarını da besler (bant metni ile buton görünürlüğü aynı kaynaktan): sırası gelmeyen buton gizlenir, ilgili rolün butonu görünür. Yeni workflow yok, mevcut `_check_*` mantığının okunabilir özeti.
- Varsayım: rol adları mevcut gruplarla eşleşir (reporter/manager/technician/warehouse); warehouse ayrı grup değilse "Depo" metni `stock` yetkisine işaret eder.

### 1b. Buton + pencere matrisi — tüm karar tipleri (2026-11-20, kullanıcı isteği)
Butonlar ve pencereler tüm akışı kapsar; her satırda yalnız sırası gelen ve yetkili kişinin butonu görünür (isim bantta):

| Adım | Buton (pencere) | Kim (isim bantta) | Pencere |
|---|---|---|---|
| Taslak | Submit for Review | Raporlayan (+ manager) | penceresiz (kapı kontrolü) |
| Taslak | Cancel | Raporlayan | confirm |
| İncelemede | Record Decision | NCR Manager'ları (isim) | karar mini-formu `05`: 5 karar tipi — Accept Under Concession (taviz üçlüsü), Scrap, Vendor Return (`return_type` + vendor), Repair (talimat + olumsuz etki), Split (çocuk NCR wizard'ı mevcut) |
| İncelemede | Split by Decision | NCR Manager'ları | mevcut split wizard |
| Kararlı-tamir | Repair işi Start/Finish | Teknisyen/manager (isim) | iş formu + consume wizard (mevcut) |
| Kararlı-tamir | Doğrulamayı Kaydet | NCR Manager'ları (kararı verenden farklı) | doğrulama wizard `03` (Kaydet + Submit) |
| Kararlı-tamir/hüküm Kaldı | Start Next Round / Record New Decision | NCR Manager'ları | mevcut akışlar (round direkt, new-decision wizard mevcut) |
| Kararlı (tümü) | Close | NCR Manager'ları | penceresiz (depoda biten belge + doğrulama kontrolü) |
| Kapanış | — | Depo (Envanter'de transfer/hurda yürütür; NCR'da butonu yok, iş Envanter'de) | bant `Depo: Belgeleri tamamla (isimler)` + Closure listesi `04` |

- Art arda tamir + son yol ayrımı (2026-11-20, kullanıcı şartı): tamir turları tekrarlanabilir (`Start Next Round` her `fail` sonrası yeni tur açar, tur sayacı artar, biten turlar geçmişte kalır); tur sınırı yok. Tamir bitince yol ayrımı `Record New Decision` ile olur: stoğa iade / hurda / tedarikçiye iade / yeni tamir turu (`_REDECIDE_TARGETS` dördü de açık). `pass` hükmünde kapanış karar transferiyle stoğa döndürür. Tasarım tek-tamir-tek-kapanışa zorlamaz; bant her turda sıradaki adımı gösterir.

- Karar mini-formu `05` 5 tipi de kapsar (koşullu alanlar tip seçimine göre açılır); Split tipi mevcut split wizard'a yönlendirir (çift pencere yok).
- İsim listesi: manager adımları `group_ncr_manager` üyeleri; tamir `technician`/iş atananı + manager; depo adımı stok yetkisi (grup yoksa metin genel kalır — uygulamada netleşir).

### 2. Açılış tek sekme + "gerekirse" grubu (görsel gürültü azaltma)
- Açılış için ayrı buton YOK (öneri kabul): standart Create yeterli. `Affected Products` + `Description & Evidence` tek sekmede birleşir (`1. Bildir` gibi fiil adı; teknik page korunur ya da tek page'e iner — uygulamaya bırakılır): üstte ürün satırları, altta description bölümü, en altta kanıt resimleri/ek alanı. Draft'ta hepsi bu sekmede biter. Geçmiş kayıtlar için aynı sekme rapor gibi okunur.
- Sekme adları fiil: `1. Bildir`, `2. Ayır`, `3. Karar Ver`, `4. Tamir Et`, `5. Kapat` (mevcut teknik adlar korunur, yalnız `string` değişir; TR/EN). Pencere modeli gelince sekme adının önemi azalır ama tek-sekme açılış kalır.
- Evaluation içindeki CAPA + dağıtım/advisory + müşteri/tedarikçi bildirimleri tek collapsible grup: `Etki ve bildirim (gerekirse)`. Server guard aynen; `invisible` koşulları değişmez, yalnız görsel toplanır.
- Karar ve doğrulama girişleri mini-form (wizard) ile yapılır (detay §2b ve `ncr-ux-03/05`): formdaki ilgili sekmeler rapor gibi salt-okunur görünür. Server guard aynen (wizard kısayol, kapı değil).
- Tekrar yok, link var (2026-11-20, kullanıcı kuralı): aynı bilgi formda iki kez yazılmaz. Tamir işi, hurda emri, transfer, MO, alt NCR — her biri kendi formunda durur, NCR'dan linkle açılır (Many2one link / satıra tıklama / stat butonu). Kapanış sekmesi bu linklerin hub'ıdır; faz sekmelerindeki listeler salt-okunur ve en az sütunlu olur. Aynı alan iki sekmede birden düzenlenemez (giriş yalnız wizard'dadır).
- Reddedilen alternatif: alan silmek/kaldırmak. ISO denetiminde (8.3.2/8.3.3/8.3.4) gerekçe + onaylayan + bildirim kayıtları istendiği için alanlar kalmalı, yalnız gizlenmeli.

### 2b. Mini-form deseni: Kaydet + Submit (2026-11-20, kullanıcı önerisi — KABUL, pilotla)- Desen: sıradaki işin butonu popup mini-form açar; pencerede iki çıkış olur — `Kaydet` (kısmi yazım, kapı çalıştırmaz; yazılanlar ilgili sekmede rapor gibi görünür) ve `Submit/Onayla` (zorunlu alanlar eksikse ilerlemez, aynı `_check_*` mesajları). Aynı butona tekrar basınca popup kayıtlı bilgilerle açılır, kullanıcı kaldığı yerden devam eder. Böylece kullanıcı sekme/alan arasında kaybolmaz.
- Kapsam sınırı (YAGNI): desen önce karar adımında pilotlanır (`ncr-ux-05`), sonra doğrulamaya aynen uygulanır (`ncr-ux-03`). Muhafaza/teslim-sonrası adımları bu fazda wizard'a taşınmaz.
- Kural (2026-11-20 denetimi): pencere, Submit'in istedigi TUM girdileri icerir (`ncr-ux-15`: risk + CAPA + etki/bildirim kumesi de pencerede, ayni alanlara yazar). Form rapor, pencere tek giris.
- Teknik notlar (uygulamaya): wizard `default_get` kayıtlı değerlerle açılır; `Kaydet` yalnız alan yazar (state değiştirmez, faz kilitlerine + yetkiye uyar); `Submit` önce eksiksizliği denetler sonra geçişi yapar. `invisible`/`readonly` mantığı forma değil wizard'a taşınır; formdaki karşılıklar salt-okunur rapora döner. Yeni stored alan hedeflenmez.

### 2c. Not akışı iki yönlü (2026-11-20, kullanıcı şartı — KABUL)
- Karar→iş yönü hazır (kod-kanıtlı): iş formundaki `rework_instructions`, NCR'dan related (`ncr_id.rework_instructions`); karar anında yazılan talimat işte salt-okunur görünür. `05` uygulamasında bu zincirin çalıştığı teyit edilir.
- İş→karar yönü eklenecek: iş bitirirken yazılan `work_note` (örn. "başarısız oldu, hurdaya verilsin") sonraki karar penceresinde salt-okunur görünür, karar verici nota göre yol ayrımını seçer:
  - `Record New Decision` (mevcut redecide wizard): turların iş notları + hüküm geçmişi listesi.
  - Doğrulama wizard (`03`): ilgili turun iş notları görünür; doğrulayan bulguyu nota bakarak yazar.
- Kural: geçmiş notlar raporlanır, düzenlenemez (wizard'larda readonly); server kapıları aynen.

### 3. Kapanış kontrol listesi (salt-okunur, `_check_*` yansıması)
- Closure sekmesinin üstüne 4 satırlık liste (yeşil/kırmızı değil, metin): transfer `done` mu, hurda `done` mu, doğrulama tam mı, çocuklar kapalı mı. Mevcut `_check_close_*` mesajlarının kısa hali; tıklayınca ilgili alana/sekme gider.
- Stok oynatmaz (kural aynen); sadece "neden kapanmıyor" cevabı görünür olur.

## Bilerek yapılmayanlar
- Yeni durum/buton/workflow motoru yok. `decided → closed` aynen.
- Yetki değişikliği yok (`x_is_ncr_manager` + `decider != verifier` aynen).
- Rapor/değişiklik yok.

## Açık kararlar (kullanıcıya)
1. ~~Sekme adları fiil olsun mu (`1. Tanımla...`), yoksa mevcut adlar kalsın mı? (Pencere modeli gelince sekme adının önemi azalır.)~~ → Karar verildi (2026-11-20): açılış tek sekme (`Affected + Description + kanıt`), adlar fiil (`1. Bildir...` taslak; uygulamada netleşir).
2. Bitmiş tamir işleri liste altında gizlensin mi (geçmiş ayrı grup), yoksa aynen mi kalsın?
3. ~~Doğrulama ayrı wizard (modal) mı olsun, yoksa Repair sekmesinde toplu grup mu yeterli?~~ → Karar verildi (2026-11-20): wizard olsun (`ncr-ux-03`), Kaydet + Submit desenli.
4. ~~Karar girişi de wizard'a taşınsın mı, yoksa inline mı kalsın? (Öneri: bu fazda inline kalsın; ihtiyaç kanıtlanırsa ayrı bilet.)~~ → Karar verildi (2026-11-20): karar da wizard olsun (`ncr-ux-05`), Kaydet + Submit desenli pilot oradadır.

## Backlog (uygulama `orchestrator`'da, sıra önemli)
- `ncr-ux-01` Sıradaki bandı + bağlamsal buton görünürlüğü (aynı çözümleyici; view + `store=False` compute, EN+TR) — önce.
- `ncr-ux-02` Açılış tek sekme + sekme fiil adları + Evaluation "gerekirse" grubu (yalnız view + `tr.po`).
- `ncr-ux-05` Karar mini-formu pilotu (Kaydet + Submit; `default_get` kayıtlı değer; server aynen) — desen burada kanıtlanır.
- `ncr-ux-03` Doğrulama wizard'ı (`05` deseninin aynısı; popup giriş, formda salt-okunur rapor; server aynen).
- `ncr-ux-04` Closure kontrol listesi (compute + view, `_check_*` mesajlarını yeniden kullanır).
- Uzak/kaba: rol bazlı `My work` filtreleri + baskı sadeleştirme (bu fazda açılmayacak).

## El verme (`orchestrator`'a)
- Kapsam: yukarıdaki 5 bilet, sıra `01 → 02 → 05 → 03 → 04`. Bağımlılık: `04`, `01`'deki durum-çözümleyicisini yeniden kullanır; `03`, `05`'teki Kaydet/Submit desenini kopyalar (iki ayrı wizard, ortak desen).
- Kriter: her bilet staging `-u` sonrası TR/EN tıklama teyidi + `lint_i18n --strict` 0/0 + XML parse.
- Uzak/kaba: rol bazlı `My work` filtreleri + baskı sadeleştirme (bu fazda açılmayacak).

## El verme (`orchestrator`'a)
- Kapsam: yukarıdaki 4 bilet, sıra `01 → 04`. Bağımlılık: `04`, `01`'deki durum-çözümleyicisini yeniden kullanır.
- Kriter: her bilet staging `-u` sonrası TR/EN tıklama teyidi + `lint_i18n --strict` 0/0 + XML parse.
- Risk: stored alan yok hedefi; eğer compute `store=True` gerekirse manifest bump + deploy penceresi kuralı işletilir.
