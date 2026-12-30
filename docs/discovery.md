# Discovery - matiamobility Odoo 19 (temiz proje)

> Her seans bu dosyayı OKU, kalıcı bulguyu SONA ekle (overwrite YOK).

> **ARSIV:** Onceki kayitlar -> [docs/discovery/archive-2026-11-04_2026-11-19.md](discovery/archive-2026-11-04_2026-11-19.md)

> Yeni kalici bulgu bu dosyanin SONUNA eklenir (overwrite YOK).

## QC Users ekrani yetki ayrimi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, onayli): Quality -> Ayarlar -> Kullanıcılar ekranında admin bile sadece raportörlük verebiliyordu; Manager ataması için standart Ayarlar → Kullanıcılar ekranına gitmek gerekiyordu.
- Cozum (`matiamobility_qc` 19.0.1.3.43 -> 1.3.44, SADECE `models/res_users_qc.py` + `views/qc_settings_views.xml` + `i18n/tr.po` + manifest): (1) `_check_qc_user_guard` manager-VEYA-sysadmin kabul eder (reporter butonlari iki rolde de calisir); (2) YENI `_check_qc_admin_guard` (`base.group_system` sarti) + `action_grant_ncr_manager` / `action_revoke_ncr_manager` (sudo write; revoke manager'i dusurup reporter'i explicit tutar — erisim kaybi yok); (3) liste+formda Grant/Revoke Manager butonlari `groups="base.group_system"` ile yalniz sysadmin'e gorunur (manager-only cagiranda onceki gorunum aynen); standart Ayarlar → Kullanıcılar sysadmin yetkisi aynen duruyor.
- Ceviri: yeni `Grant/Revoke Manager` (Yöneticilik Ver / Yöneticiliği Geri Al), yeni admin-guard mesaji + guncel yardim/paragraf metinleri EN + tr.po TR (eski guard msgid kaldirildi, stale yok).
- Kapi: `lint_i18n --strict` 0 hata (4 uyari paralel oturumun uncommitted `ncr*.py`/ncr_views hunk'larinda, bu ise ait degil); py_compile + XML parse temiz. Stored alan YOK (pencere riski yok) ama view/kod icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART) -> sysadmin'de 4 buton + manager atma/alma, manager-only'de yalniz reporter butonlari teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## WHUS/NCR/26-00036 Record Disposition bloku: manuel NCR'da ayirma hicki yoktu (2026-11-15, kodlandi - kapi/push parent oturumda)

- Ariza (kullanici, staging, onayli is): `WHUS/NCR/26-00036` (E1BTRN03, MK0664, 1 adet) submitted'da "Record Disposition" -> "NCR alaninda [E1BTRN03] 12V Battery icin yalnizca 0 var; ... kapatmadan once elle duzeltin."
- Olcum (staging, salt-okunur psql, DB `test-matia`): NCR 260 `standalone` (manuel form, picking/production/qc_check YOK), `segregated=f`, `segregate_move_id=NULL`, containment tag 1 var (decide kapisindaki "containment veya segregasyon" sartini tag geciyor). Satir 332: urun 4 (E1BTRN03), lot 3956 (MK0664), qty 1.0, origin 19 (WHUS/Stock). NCR lokasyon 178'de urun 4'ten SADECE 2 kuant var: lot 68/69 (MK0298/MK0405, ikisi de NCR 26-00016'nin; 178'de lot 3956 YOK). Origin 19'da MK0664 qty 1.0 / reserved 0.0 (serbest 1.0) — yani stok rafta duruyor, kontrol DOGRU bakiyor (lokasyon+lot filtresi, company/sirket/child_of/reserved suphesi CURUTULDU: ilgili kuantlar company 2, reserved 0).
- Kok neden (kod/tasarim boslugu, veri sorunu DEGIL): manuel NCR akisinda stok HICBIR ZAMAN NCR lokasyonuna tasinmiyor. Tasima yapan TEK yol creation wizard (`action_confirm` -> `_make_internal_move` + `segregated=True`); manuel formda `segregated` model-readonly + write-guard draft-only oldugu icin kullanici isareti de koyamiyor, containment tag'i kapiyi geciyor, sonra `_check_ncr_stock` 0 bulup duruyor. Sonuc: HER manuel track_stock NCR `decided`'a gecemez (sistematik). Ayrica `action_cancel` ayni `_check_ncr_stock` ile basladigi icin hic-ayrilmamis NCR iptal de edilemiyor; edilseydi tasinmamis miktari "geri alma" hayalet stok uretecekti (ayni delik split-cocuklarinda YOK: onlarda flag parent'in gercek tasimasina dayanir).
- Duzeltme (`matiamobility_qc` 19.0.1.3.44 -> 1.3.45, SADECE 5 dosya): (1) YENI `action_segregate` (submitted-only — muhafaza fazi; satirlar o fazda kilitli oldugu icin ayirilan miktar sonradan kayamaz; satir-basi `available_qty_at` + UoM cevrimli on-kontrol, ayni `Only ... on hand` mesaji; `_make_internal_move` origin->NCR + `segregate_move_id` damgasi + `segregated=True`, hepsi tek transaction'da — ara hata tamamini geri alir); (2) `write` guard'i: submitted'da `segregated` False->True YALNIZ `ncr_segregate` buton-context'inde (el-yazimi hala bloklu; draft-kolu wizard icin aynen durur); (3) `_check_phase_lock` submitted kolu: `{"segregated"}` + buton-context muafiyeti (ayirma muhafaza isidir, faza uygun); (4) `ncr_line.write`: `segregate_move_id` damgasi submitted'da YALNIZ buton-context + `_check_segregate_link` (urun/kaynak/hedef eslesmesi, forged-link kapanir); (5) `action_cancel`: ayrilmamissa kontrol+geri-tasimayi ATLA + durust chatter ("Cancelled before segregation; no stock to move back") — hayalet stok deligi kapandi; ayrilmissa eski akis aynen. View: Containment sekmesinde "Segregate" butonu (`invisible="not track_stock or segregated or state != 'submitted'"`, confirm'li; draft'ta bilerek YOK: draft'ta satir duzenlenebilir oldugu icin ayirma-sonrasi miktar kaymasi olurdu). `tr.po`: 11 yeni kayit (EN + TR; `Only ... on hand` + `Stock-free ...` mevcut msgid'ler occurrence ile yeniden kullanildi) + 1 occurrence ekleme.
- 260 icin onarim GEREKMEDI (veri yazimi YOK): Upgrade sonrasi kullanici NCR'de "NCR'ye Al" butonuna basar (1.0 adet WHUS/Stock -> WHUS/NCR Storage, MK0664) -> Record Disposition acar. 260 zaten submitted oldugu icin buton ona acik, kendini iyilestirir.
- ACIK ONARIM (ayri onayli, trusted-path, stok hareketi YOK): staging+prod'daki 21'ar `movesiz` yeni NCR (coverage/followup scriptleri `ncr_migration` ile `segregated=True` yazmis ama HICBIRINDE tasima yok) ayni duvara carpacak. Cozum: Upgrade sonrasi her birinde `segregated` False'a cekilir (bayrak yanlis, tasima olmadigi icin sifirlama dogru; superuser/shell + `ncr_migration`, 1 satirlik flag, kuant etkisi 0) -> sonra her NCR'de butonla gercek ayirma. Liste: staging 21 (TR 6 + US 15), prod 22 (21 yeni + 26-00013 acik; 26-00013 wizard-disi manuel mi teyit edilecek). Bu is STAGING KAPSAMDA DEGIL (prod'a DOKUNULMADI, staging'e de yazilmadi).
- REDDEDILEN alternatif: decide-aninda otomatik-ayirma — fazlari birbirine katar (muhafaza isi karar anina sizardi), manager-only olurdu (operator ayiramazdi), surpriz stok hareketi uretirdi. Buton faz-disiplini korur.
- Kapi durumu (bu oturumda shell YOK: `pwsh spawn Erisim engellendi`): `lint_i18n --strict`, py_compile, XML parse, commit/push CALISTIRILAMADI. Elle dogrulananlar: 11 yeni msgid EN + tr.po TR (named placeholder'li, `#. module:` + `#:` occurrence'li; TR-kelime taramasi: olu `My Activity Deadline` msgstr'i baska oturumun, dokunulmadi); `_()` ilk-arguman disi keyword kullanim lint AST'sine uygun; yeni stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Surum: qc 19.0.1.3.44 -> 1.3.45 (paralel oturum 1.3.44'u almisti; sira korunuyor).
- Siradaki (parent oturumda): `python scripts/lint_i18n.py --strict` 0/0 + py_compile + XML parse + `git add` SADECE bu isin dosyalari (`models/ncr.py`, `models/ncr_line.py`, `views/ncr_views.xml`, `i18n/tr.po`, `__manifest__.py` + discovery) + push `feat(qc)` + panel Update now + staging `-u matiamobility_qc` (manuel) -> 260'da "NCR'ye Al" (1.0 MK0664 WHUS/Stock->NCR Storage) + Record Disposition + Close uctan-uca teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Split butonu tek-birim NCR'da gizlendi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, onayli): miktari 1 adet olan NCR'da bile "Bertarafa gore bol" butonu gorunuyordu (anlamsiz: tek birim dagitilamaz).
- Kural: bolunecek miktar yoksa buton gorunmez — parti toplami <= 1 ise gizli (cok satir ama toplam 1 ise de gizli).
- Kapsam (`matiamobility_qc` 19.0.1.3.45 -> 1.3.46, SADECE 4 dosya): (1) YENI `x_splittable` (store=False, `@api.depends("line_ids.product_uom_qty")`): `sum(line.product_uom_qty) > 1`; duz toplam, bilerek kaba kapidir (view + server ayni sayiyi kullanir; hassas satir-bazli mutabakat wizard/karar kontrollerinde aynen). (2) View: split butonu `invisible="... or not x_splittable"` + `<field name="x_splittable" invisible="1"/>` tasiyici (header butonu client'ta degerlendirdigi icin arch'ta olmasi sart; `x_is_ncr_manager` emsali). (3) Server guard `_check_splittable_qty` (tek birimde UserError: "NCR %(ncr)s holds only %(qty)s in total; splitting needs more than one unit."): `action_open_split` + `_check_split_ready` icinden cagrilir — boylece wizard `action_confirm_split` ve `action_decide` split dali (ikisi de `_check_split_ready`'den gecer) RPC bypass'ina karsi da kapali.
- Ceviri: `Splittable` -> `Bölünebilir` + yardim + guard mesaji EN + tr.po TR (`#. module:` + `#:` occurrence'li).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), py_compile OK, XML 23/23 OK. Stored alan YOK (pencere riski yok) ama view/compute/registry icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: calisma agacinda baskasinin uncommitted isleri vardi (errors-log/rules/thirdparty) — commit SADECE bu isin 4 dosyasi + discovery girdisi (`git add` dosya-yollu).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> 1 birimlik submitted NCR'de butonun GORUNMEDIGI + 2+ birimlikte gorunup actigi + RPC ile 1-birimliye split denemesinde UserError teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Kontrol kaydinda plan otomatik-atama (2026-11-15, pushlandi `84b794b` - Upgrade bekliyor)

- Is (kullanici, onayli): kontrol kaydinda plan SECIMLE gelmeyecek; aktif revizyon varsa OTOMATIK atanacak (salt-okunur), yoksa kayit acilamayacak.
- Kapsam (`matiamobility_qc` 19.0.1.3.46 -> 1.3.47, SADECE 4 dosya): (1) `qc_check.create()`: `plan_id`/`plan_version`/`plan_html` vals'ten DUSURULUR (secimle gelme RPC'den de mumkun degil), sonra `_freeze_plan` urunun aktif revizyonunu atar; (2) YENI `qc_check.write()` guard'i: snapshot alanlari freeze-context (`qc_freeze_plan`) disinda yazilirsa UserError ("The inspection plan is assigned automatically and cannot be changed." / "Kontrol planı otomatik atanır ve değiştirilemez."); (3) plansiz-urun mesaji anlasilir hale geldi ("No active inspection plan for %(tmpl)s; open a plan first." / "%(tmpl)s ürününün aktif kontrol planı yok; önce plan açın."); (4) view: `plan_id` `readonly="1" options="{'no_create': True}"` (dropdown + "burada plan olustur" yolu kapali); revizyon snapshot mantigi aynen (yeni kayit yeni revizyondan, eskiler donuk).
- Kapi: `lint_i18n --strict` 0/0 (qc + full-repo 8 modul, pre-commit hook dahil), py_compile OK, XML OK. Stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) — commit `84b794b` SADECE 4 QC dosyasi (`git add` dosya-yollu). Bu girdi commit DISI (dosya paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> plansiz urunde kontrol acma denemesinde anlasilir mesaj + planli urunde otomatik plan (TR/EN), sonra prod Upgrade (ayri onayli).

## Kontrol Plan linki no_open ile kapatildi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, manager hesabi, staging): kontrol kaydinda Plan alani hala tiklanabiliyor, Olustur gorunuyordu (1.3.47'de 
eadonly=1 + 
o_create yapilmisti).
- Onkosul teyiti (adim 1): staging DB matiamobility_qc 19.0.1.3.47 == staging disk 19.0.1.3.47 (psql ir_module_module + manifest) - ESIT, sorun eksik -u DEGIL; rch_db'de form+liste 1.3.47 gorunumu dogrulandi (
eadonly + 
o_create DB'de mevcut). Dur ve rapor sarti saglanmadi, incelemeye devam edildi.
- GERCEK kok neden (cekirdek-kanitli, SSH): Odoo 19'da salt-okunur M2O canOpen aciksa LINK render eder (many2one.xml:23-24 + many2one_field.js:81 canOpen: !options.no_open). Yani 
eadonly tiklamayi kapatmaz; 
o_create yalniz duzenlenebilir dropdown'daki Olustur'u kapatir, salt-okunur linkte etkisi yoktur. Kullanici gozlemi beklenen davranismis: link plana acar, plan ekraninda Olustur gorunur.
- Duzeltme (matiamobility_qc 19.0.1.3.47 -> 1.3.48, SADECE iews/qc_views.xml + manifest): form plan_id options'a 
o_open: True eklendi (duz metin, tiklanmaz) + liste plan_id'ye 
o_open: True (liste hucresi de linkti, ayni delik). 
o_create aynen durur (savunma). Yeni kullanici metni YOK -> 	r.po degismedi. Server guard'lar aynen (create/write freeze).
- Kapi: lint_i18n --strict 0/0 (8 modul), py_compile + XML 23/23 temiz. Stored alan YOK (pencere riski yok) ama view/registry icin -u matiamobility_qc yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) - commit SADECE 2 QC dosyasi (git add dosya-yollu). Bu girdi commit DISI (dosya paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod odoo-bin -d <db> -u matiamobility_qc (manuel -u SART, auto-upgrade duruk) -> kontrol kaydinda Plan'in duz metin (tiklanmaz, dropdown/Olustur yok) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Teslim Edilmis Urun bayragi + bagli alanlar yanyana (2026-11-15, pushlandi e1887d3 - Upgrade bekliyor)

- Sikayet (kullanici, onayli): Containment sekmesinde Delivered Product Affected bayragi ust grupta, acilan Delivery Impact + musteri/advisory tarih-bildirim alanlari alt grupta; arada containment etiketleri vardi, iliskili alanlar uzakta kaliyordu.
- Duzeltme (matiamobility_qc 19.0.1.3.48 -> 1.3.49, SADECE views/ncr_views.xml + manifest): distributed_affected birinci gruptan alindi, ikinci grupta containment_actions_note sonrasina, distributed_impact etiketinin hemen ustune tasindi. Bayrak -> etki -> musteri-bildirimi/tarihi -> advisory/bildirim zinciri artik kesintisiz blok; tarih alani bayragin hemen altinda (grup duzeniyle). Readonly/invisible kosullari aynen.
- Yeni kullanici metni YOK -> tr.po degismedi. Kapi: lint_i18n --strict 0/0 (commit oncesi), XML 23/23 OK. Stored alan YOK (pencere riski yok) ama view/registry icin -u matiamobility_qc yine SART. Stok hareketi 0, 15e yazma YOK, proda DOKUNULMADI.
- Paralel disiplin: worktree baskasinin uncommitted isleri vardi - commit SADECE 2 QC dosyasi (e1887d3); bu girdi commit DISI (dosya paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod odoo-bin -d <db> -u matiamobility_qc (manuel -u SART, auto-upgrade duruk) -> bayrak isaretlenince etki + tarih alanlarinin bitisik gorunumu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Segregate butonu kalkti, ayirma Gonder aninda otomatik (2026-11-15, kodlandi - Upgrade bekliyor)

- Karar (kullanici, onayli, NET): "NCR'ye Al" butonu KALDIRILDI; raportor tanimi doldurup Gonder'e basinca stok OTOMATIK NCR lokasyonuna ayrilir. Wizard akisi aynen (acilista zaten ayiriyor, idempotent guard; cift tasima yok). `segregated=False` ile karar/kapanisa ilerleme kapali (ayrilmamis NCR Gonder'de ya ayrilir ya bloklanir).
- Kapsam (`matiamobility_qc` 19.0.1.3.49 -> 1.3.50, SADECE 5 dosya): (1) `action_submit` Gonder'de once `_segregate_stock()` (YENI helper: satir-basi `available_qty_at` + UoM cevrimli on-kontrol, yetmezse Gonder eksik satiri adiyla bloklar; `_make_internal_move` + satir `segregate_move_id` damgasi + `segregated=True` + chatter; hepsi Gonder transaction'inda — sonraki gereklilik hatasi hareketleri geri alir); bos-partide submit-gate ile ayni "Affected Batches" mesaji. (2) `action_segregate` SILINDI (butonla birlikte view'dan kalkti); `ncr_segregate` context muafiyetleri + `_check_segregate_link` olu kod diye temizlendi (ncr.py write guard + `_check_phase_lock` submitted kolu + ncr_line.write). (3) write guard mesaji butonsuz dile cevrilti ("Segregation of %(ncr)s happens automatically on submit; it cannot be changed by hand." / "%(ncr)s ayrımı gönderimde otomatik yapılır; elle değiştirilemez."). Wizard/karar/kapanis/iptal akislari aynen (wizard-dogumlu taslaklar zaten ayrilmis; stok-disi track_stock=False Gonder'de atlanir; decide/close `_check_ncr_stock` ile NCR-konumunu dogrulamaya devam eder).
- Eski submitted-ayrilmamis kayitlar (staging/prod'daki 21'er movesiz yeni + 26-00013 tipi) bu degisiklikle UI'dan ayrilamaz (buton yok, submit draft'tan calisir); onarim ayri onayli shell trusted-path isidir (tarihli 1.3.45 discovery girdisindeki plan gecerli).
- Kapi: `lint_i18n --strict` 0/0 (qc + full-repo 8 modul), py_compile + XML 23/23 temiz; 6 stale msgid dustu (buton/confirm/olasi-durum mesajlari + ayirma-link mesaji), 1 yeni guard mesaji EN + TR. Stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi SADECE Gonder anindaki gercek ayirma (tasarim geregi); test yok, rollback'li test de yok — staging `-u` sonrasi manuel Gonder akisi teyidi. 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) — commit SADECE bu isin 5 QC dosyasi + discovery'de SADECE bu girdi (stash-ayir + dosya-yollu `git add`).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> bos taslakta Gonder'in eksik-satiri adiyla blokladigi + stoklu taslakta Gonder'in NCR konumuna ayirip submitted'a gectigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Bagli UE iz bagina donustu, tamir isi zaten otomatik (2026-11-15, kodlandi - kapi/push parent oturumda)

- Soru (kullanici, onayli): Karar'daki "Yeniden Isleme" (rework) = tamir mi? Oyleyse karar verilince bagli UE sormak yerine tamir isi OTOMATIK acilmali (Quality -> Tamir Isleri listesine dusmeli, NCR'ya bagli).
- Tespit (kod-kanitli, degisiklik gerektirmedi): (1) decide = rework secilince `action_decide` -> `_prepare_decision_moves` -> `_prepare_rework_jobs` ile satir basina 1 acik Tamir Isi OTOMATIK acar (isim `NCR-R<tur>[-n]`, `ncr_id` bagli, chatter'da "Rework jobs created: ..." mesaji; Quality -> Rework Jobs/Tamir Isleri menusu `menu_ncr_rework_list` zaten mevcut). (2) `linked_mo_id` (Bagli Uretim Emri) HICBIR kapida zorunlu DEGILDI (decide/close `need()` listelerinde yok; help'i zaten "Optional traceability link; the rework job is the work record" diyordu). Sorun gorunumdeydi: alan Karar grubunun icinde durdugu icin karar girdisi gibi gorunuyordu + raporda bosken bile satir basiyordu.
- Duzeltme (`matiamobility_qc` 19.0.1.3.53 -> 1.3.54, SADECE 4 dosya): (1) `linked_mo_id` Evaluation karar grubundan KALDIRILDI, Rework sayfasina iz bagi olarak tasindi (islerin yaninda; `readonly="state not in ('submitted','decided') or not x_is_ncr_manager"` — manager submitted+decided'da baglayabilir, onceki "opsiyonel iz bagi" karariyla tutarli). (2) `_PHASE3_FIELDS`'tan cikarildi: decided'da iz bagi duzenlenebilir kaldi (closed/cancelled zaten tam kilitli). (3) Rapor: bosken satir basilmayacak (`t-if="... and doc.linked_mo_id"`). (4) Yeni kullanici metni YOK -> `tr.po` degismedi (mevcut EN/TR msgid'ler aynen yeniden kullanildi).
- Surum notu: calisma sirasinda paralel oturum manifest'i 1.3.53'e cekmisti (HEAD 1.3.51 iken); sira korunarak 1.3.54 alindi.
- Kapi durumu (bu oturumda shell YOK: `pwsh spawn Erisim engellendi`): `lint_i18n --strict`, py_compile, XML parse, commit/push CALISTIRILAMADI. Elle dogrulananlar: Python degisikligi tek satir silme (frozenset uyesi); XML iki hunk (kapanan `group` dengesi + sayfa ici yerlesim korunuyor); yeni msgid yok (`_()` cagrisi eklenmedi/degismedi); stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK (is acilisi stok hareketi degil; canli test yok), 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (parent oturumda): `python scripts/lint_i18n.py --strict` 0/0 + py_compile + XML parse + `git add` SADECE bu isin dosyalari (`models/ncr.py`, `views/ncr_views.xml`, `reports/ncr_report.xml`, `__manifest__.py` + discovery'de SADECE bu girdi) + push `feat(qc)` + panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel) -> rework kararli NCR'de Rework sayfasinda iz bagi + otomatik acilmis Tamir Isleri + raporda bos-satir yoklugu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR satir gorunen adi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, canli bulgu, onayli is): Tamir Isi formundaki "Kaynak NCR Partisi" (`matiamobility.ncr.rework.ncr_line_id`) alani `matiamobility.ncr.line,332` seklinde ham model+id gosteriyordu — anlamsiz.
- Kok neden (kod, yazma yok): `matiamobility.ncr.line` modelinde `_rec_name`/`name` alani ve `_compute_display_name` override'i YOKTU; Odoo display_name fallback'i `model,id` uretiyordu. Ayni delik split wizard satirindaki `source_line_id` secimini de etkiliyordu (ayni modele bakiyor).
- Duzeltme (`matiamobility_qc` 19.0.1.3.55 -> 1.3.56, SADECE 2 QC dosyasi + discovery): `models/ncr_line.py`'ye `_compute_display_name` (`@api.depends("ncr_id.name", "product_id.display_name", "product_id.default_code", "lot_id.name", "product_uom_qty")` + `@api.depends_context("lang")`) + `_rec_names_search = ["ncr_id.name", "product_id.default_code", "product_id.name", "lot_id.name"]` eklendi. Bicim: `NCR -- urun / lot xadet` (or. `WHUS/NCR/26-00015 -- E1BTRN03 / MK0298 x1`); urun etiketi `default_code` varsa kod, yoksa display_name; eksik parca atlanir, ceviri gerektiren kelime YOK (sembol ayraclar) -> `tr.po` degismedi. Yeni `_()` cagrisi YOK.
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), py_compile OK, XML 16/16 OK, bicim saf-python provasiyla dogrulandi (lotlu/lotsuz/yeni-kayit dallari). Stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty + `models/ncr.py`/`ncr_report.xml`/`ncr_views.xml` onun) — commit SADECE bu isin 2 QC dosyasi + discovery'de SADECE bu girdi.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> Tamir Isi formunda Kaynak NCR Partisi'nin anlamli gorunumu + secimde arama (NCR adi/kod/lot) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR formu iki-sutunlu duzen (2026-11-15, pushlandi - Upgrade bekliyor)

- Ariza (kullanici, onayli): iliskili alt alanlar ust bayrak-etiketin ALTINDA ayri satirda gorunuyordu (orn. Teslim bayragi -> Delivery Impact asagida); istenen iki sutunlu duzen (etiket solda, ilgili alan sagda).
- Kok neden (cekirdek-kanitli, webfetch): Odoo 19 `form_compiler.js` `compileGroup`'ta otomatik-etiketli `<field>` `itemSpan=2` alir (tum satir: etiket+alan), ciplak `<label>` + `nolabel` alan ise 1'er span alir; `InnerGroup` grid'i `fit-content(150px) 1fr` 2 kolonludur. Eslesme dogruydu ama grup `col` varsayilani (2) yuzunden her cift + her bayrak ayri TAM satirdi; bayrakla ilgili alan ayni satira dusemiyordu.
- Duzeltme (SADECE `views/ncr_views.xml` + discovery; yeni metin YOK -> `tr.po` degismedi): Muhafaza 2. grup + Degerlendirme 4 grup + Rework grubu + Kapanis grubu `col="4"` (satir basina 2 etiket-alan cifti: `[bayrak | ilgili cift]` ayni satirda; kosullu gizlemede satirlar otomatik kapanir, bayraklar kendi aralarinda eslesir). Kapanis'taki `legacy_html` cifti sayfa altinda ciplakti (etiket ustte, alan altta) -> `<group>` icine alindi (tam-satir etiket-sol/alan-sag; Html tarihceye yarim genislik verilmedi). Description/Reporting/Source gruplarina DOKUNULMADI (submit-gate zorunlu alanlar + iki-kolonlu baslik gruplari aynen).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), XML parse 19/19 temiz. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel not (mudahale YOK, kayit icin): kod calisilirken kardes oturum `linked_mo_id` tasisiyordu (Evaluation -> Rework); parent 3fff2ab (1.3.55) push'unda `ncr_views.xml`'i tam-dosya `add` ile aldi, bu isin 8 hunk'u (`col="4"` x7 + legacy grup + aciklama yorumu) o commit'in icinde yayinlandi. Ayri surum bump'i gerekmedi (1.3.55 bu isi de kapsar). Worktree'deki manifest 1.3.56 + `ncr_line.py` kardes display_name oturumunun, dokunulmadi. `scratch/filter_patch.py` kullanilmadi (commit parent'ta gerceklesti), is bitince silinecek.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> submitted NCR'de bayrak+ilgili alanin ayni satirda gorunumu + bayrak kapaliyken satirlarin kapanisi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Tamir Sonucu hukmu: Gecti / Sartli Gecti / Kaldi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Is (kullanici, onayli): tamir bitince NCR karar sekmesine "Tamir Sonucu" hukmu dusecek (Gecti / Sartli Gecti / Kaldi). Gecti -> stoga donus, kapanisa ilerler; Sartli Gecti -> taviz kaydiyla kapanis (gerekce + onaylayan zorunlu, mevcut taviz kapisi); Kaldi -> ikinci tur tamir (yeni is) veya hurda/iade icin yeni karar dali. Mevcut dogrulama (bulgu + dogrulayan + tarih) hukmun girdisi; hukumsuz kapanis engelli. Parcali/split NCR'larla uyumlu (alt NCR'lar ayni model/kapi).
- Duzeltme (`matiamobility_qc` 19.0.1.3.56 -> 1.3.57, SADECE 5 QC dosyasi + discovery): (1) `rework_verdict` selection'a `("conditional", "Conditional Pass")` eklendi (Pass/Fail aynen; help guncellendi); (2) taviz kapisi `_check_concession(val, val_id, target)` helper'a cikarildi (decide'daki conditional_accept/return_stock blogu birebir ayni davranisla helper'a baglandi, sifir yeni mesaj); close-kapisi rework'te: conditional -> `_check_concession` (gerekce + NCR-Manager onaylayan + karar-verenden bagimsizlik + musteri/mevzuat teyidi), pass -> eski akis, fail/diger -> eski "yeni tur veya yeni NCR" mesaji; (3) decided-faz kilidine dar muafiyet: verdict conditional iken yalniz taviz uclusu (`concession_justification/approved_by/customer_regulatory_ok`) decided'da yazilabilir (verdict verify alani zaten decided'da acikti; ikisi ayni/ayri write'ta kurulabilir; close-kapisi icerigi dogrular); (4) Rework sekmesine verdict conditional iken gorunen taviz grubu (manager, submitted/decided); Evaluation karar grubuna salt-okunur verdict gostergesi (`decision == 'rework'` iken; duzenleme Rework sekmesinde); (5) rapor: taviz satirlari rework+conditional'da da basiliyor (`t-if` genislemesi, literal `<td>` msgid'leri mevcut); (6) `tr.po`: "Conditional Pass" -> "Sartli Gecti" (ncr selection occurrence'li) + verdict help EN/TR guncellendi.
- Davranis: Kaldi -> Close bloklu (eski mesaj) + `action_rework_round` aynen fail ister (degismedi); Sartli Gecti -> transfer `done` + taviz kaydi sartiyla Close; Gecti -> eski akis. Split cocuklari ayni modeli tasidigi icin kapi otomatik gecerli (split wizard verdict tasimaz, bos dogar).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), py_compile (4 dosya) + XML parse 23/23 temiz. Stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK (test yok, rollback'li test de yok — staging `-u` sonrasi manuel akis teyidi), 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de kardes `ncr_line.py` display_name isi + manifest 1.3.56'si vardi (uncommitted); bu commit SADECE bu isin 5 QC dosyasi (`models/ncr.py`, `views/ncr_views.xml`, `reports/ncr_report.xml`, `i18n/tr.po`, `__manifest__.py`) + discovery'de SADECE bu girdi (hunk-filtreli `--cached`). Manifest tek satirda 1.3.55->1.3.57 gorunur (kardes 1.3.56 numarasini icerir; push oncesi `git pull --rebase` ile teyit).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> rework kararli NCR'de 3 hukum akisi teyidi (Gecti Close / Sartli Gecti tavizsiz Close BLOK + tavizli Close / Kaldi Close BLOK + yeni tur) + karar sekmesinde hukum gorunumu (TR/EN), sonra prod Upgrade (ayri onayli).

## Serbest-metin taramasi: hazir-metin presetleri + sablon ipuclari (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Is (kullanici, onayli): NCR doldurmak olabildigince kolay olacak; mumkun her yerde listeden hazir metin, gerekirse "Diger" ile manuel. Tum serbest-metin tarandi, hukum:
  - LISTE (preset Selection + bosken-tek-dokunus dolduran onchange + Custom/Other kacisi, kapilar aynen): `rework_adverse_effect` (ilk hedef; 4 hazir hukum: etki-yok / yalniz-kozmetik / tolerans-ici / azalmis-omur-kisitli) + `corrective_proposal` (raportor onerisi; 6 hazir oneri: hurda / tamir / tedarikciye-iade / stoga-iade / taviz / inceleme). Iki preset de stored-nullable (mevcut 206+21 kayit aynen; bos preset + dolu metin gecerli), faz setinde (onerisi PHASE1, etkisi PHASE3 — kilitlerle birlikte kilitlenir), split cocuga oneri preseti kopyalanir (etki karara ait, kopyalanmaz). Secim yalniz bos metni doldurur (el yazisi ezilmez), Custom metne dokunmaz, kapilar metne bakmaya devam eder (sifir gate degisikligi).
  - SABLON IPUCU (denetim-ozgun metin listeye CEVRILMEZ; help "Guide: ... / ... : ... Fill in the template or delete it." + view placeholder, onceki risk/kapsam deseni): `decision_note`, `concession_justification`, `rework_instructions`, `rework_verification`, `investigation_note`, `defect_description` (Html, placeholder yok), `work_note` (tamir isi), `distributed_impact`, `external_party_note`, split wizard `decision_note`.
  - AYNEN (degisiklik yok): `spec_not_met` (cizim/paragraf ref, tekil), `containment_actions_note` (tag'lar liste zaten, not tamamlayici), `capa_rationale` (uykuda), `regulatory_ref`/`capa_ref` (kisa ref), `measured_value` + check `note` (olcüm/denetci bulgusu, kayit-basina ozgun), plan `name`/`note`/`target`/`tolerance` (plan yazarligi; kriter kutuphanesi ayri is), `equipment`/`sample_size` (liste+Other zaten), `notify_channel` (liste zaten), `requirement_category_ids`/`containment_actions` (M2M tag zaten), wizard lot/adet/birim (secim/zorunlu, metin degil), evidence dosya adi (sistem).
- Kapsam (`matiamobility_qc` 19.0.1.3.57 -> 1.3.58, SADECE 9 dosya): `models/ncr.py` (2 Selection + 2 onchange + 2 helper + 9 help guncellemesi + faz setleri), `models/ncr_rework.py` (work_note help), `wizards/ncr_split_wizard.py` (oneri preset kopyasi), `views/ncr_views.xml` (2 preset alani + 7 placeholder), `views/ncr_rework_views.xml` (1 placeholder), `wizards/ncr_split_wizard_views.xml` (1 placeholder), `i18n/tr.po` (9 help + 2 etiket + 2 preset help + 14 secenek + 10 hazir cumle + 9 placeholder, hepsi EN+TR; `#. module:` + `#:` occurrence'li; 1 occurrence duzeltmesi: Kriter placeholder'i `view_ncr_form`'a ait, rework formuna degil), `__manifest__.py`, `reports/ncr_report.xml` DEGISTIRILMEDI (preset giris yardimi; basili metin aynen).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), py_compile (3 py) + XML parse 21/21 temiz. 2 YENI stored Selection (nullable -> mevcut kayit guvende) icin `-u matiamobility_qc` yine SART (deploy penceresi kurali aynen: push->Update->Upgrade pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: calisma basinda worktree'de kardes isler vardi (errors-log/rules/thirdparty - dokunulmadi); commit SADECE bu isin 8 QC dosyasi + discovery girdisi (`git add` dosya-yollu).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> rework kararli NCR'de etki preseti secimi (bos metin dolar, dolu metin korunur, Custom serbest) + raportor onerisi preseti + 7 placeholder gorunumu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Bertaraf -> karar terminolojisi (2026-11-15, kodlandi - push bekliyor)

- Is (kullanici, onayli, NET): kullaniciya gorunen TUM "bertaraf/Bertaraf/Disposition" ifadeleri "karar/Karar/Decision" karsiligiyla degisir; cakismaya dikkat (cift "karar" olmasin).
- Esleme: ciplak `Disposition` alan/baslik/filtre/need-etiketi -> `Decision Result` / `Karar Sonucu` (Karari Kaydet dugmesiyle karismasin); `Disposition Rationale` -> `Decision Rationale` (TR `Karar Gerekcesi` aynen); `Disposition Transfer/Move` -> `Decision Transfer/Move` (`Karar Transferi/Hareketi`); `Record Disposition` -> `Record Decision` (`Karari Kaydet`); `Split (by/...) Disposition` + wizard/model adlari -> `... Decision` (`Karara Gore ...`); `Disposition Recorded/recorded` -> `Decision Recorded/recorded` (`Karar Kaydedildi/kaydedildi`); cumle-ici `disposition` -> `decision` (TR `bertaraf` -> `karar`, cogul/ek uyumlu: `bertaraflara` -> `kararlara`).
- Cift-karar budamasi (3 nokta, anlam korunur): `Disposition move created at decision...` -> `Move created when the decision is recorded...` (TR `Karar yazildiginda olusup...`); `The disposition transfer is created by the decision;...` -> `The decision transfer is created automatically;...` (TR `Karar transferi otomatik olusturulur;...`); `No disposition transfer on X; record the decision again.` -> `No decision transfer on X; record it again.` (TR `... karar transferi yok; yeniden kaydedin.`).
- Kapsam (`matiamobility_qc` 19.0.1.3.61 -> 1.3.62, SADECE bu isin dosyalari): kalan kaynaklar (`models/ncr_line.py`, `models/ncr_notify*.py`, `wizards/ncr_split_wizard*.py/xml`, `views/ncr_views.xml` rename hunk'lari, `reports/ncr_report.xml` + `qc_report.xml`, `security/ncr_groups.xml`, `__init__.py` + `README.rst`); `models/ncr.py` + `i18n/tr.po` + `__manifest__.py` aciklamasi zaten HEAD'de (`8a29e38`) rename'liydi, bu commit onlari tekrarlamaz.
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), py_compile + XML parse 23/23 temiz. Stored alan YOK (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/thirdparty + `models/qc_check.py` + `views/qc_views.xml` + `static/src/` + `views/ncr_views.xml`'de `js_class` hunk'u) - commit SADECE bu isin dosya/hunk'lari (asagidaki liste + discovery'de SADECE bu girdi; paralel dosya/hunk'lara dokunulmadi).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> form/rapor/filtre/pivot'ta `Karar Sonucu` + `Karari Kaydet` + `Karara Gore Bol` + transfer/hareket etiketleri teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Staging Upgrade forward-ref arizasi: action -> asagidaki view (2026-11-15, pushlandi - Upgrade bekliyor)

- Ariza (staging): Upgrade `External ID not found: matiamobility_qc.view_qc_check_list_no_create` (`views/qc_views.xml:195`, `action_qc_check` view_ids eval`i).
- Kok neden (kod, veri degil): kayit dosyada VARDI ama action`dan SONRA tanimliydi (`2a8d0df` action`i uste, view`i alta eklemis). Odoo data dosyalari yukaridan asagiya yuklenir; ilk kurulumda/Upgrade`de action satiri `ref()` cozulurken hedef henuz DB`de yok -> eval patlar. Kayit id`si dogruydu, sira yanlisti.
- Duzeltme (`matiamobility_qc` 19.0.1.3.63 -> 1.3.64, SADECE `views/qc_views.xml` + manifest): `view_qc_check_list_no_create` kaydi (yorumuyla birlikte) `action_qc_check`ten ONCEYE tasindi + dosyaya NOTE yorumu (gelecekte action-once-view sirasi korunmasi icin). Referans degismedi (id dogruydu). Not: HEAD`te iki commit de 1.3.63 diyordu (`2a8d0df` + `5d60f8e`); sira 1.3.64 ile devam etti.
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), XML parse 23/23 OK, py_compile OK. Yeni kullanici metni YOK -> `tr.po` degismedi. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Paralel disiplin: worktree`de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) - commit SADECE 2 QC dosyasi + discovery`de SADECE bu girdi (hunk-filtreli `--cached`).
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> Upgrade`in bitmesi + menu Kontrol Kayitlari acilisi (Yeni yok) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Split wizard kaynak sorulmuyor: satirlar 1:1 sabitlendi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, staging, onayli): bolme wizard'inda kullanici kaynak secmek zorunda kaliyor, yanlis seccincede Bolme satirlari WHUS/NCR/26-00037 kaynagindan olmali hatasi yiyordu (Split rows must come from guard'i).
- Kok neden: line_ids listesi editable bottom ile satir EKLEMEYE/SILMEYE acikti ama gorunumde source secici YOKTU; eklenen bos satir kaynaksiz kalip confirm'de guard'a takiliyordu. Ayrica silinen satir dagitim-disi kalirdi (kapsama deligi close aninda gec fark edilirdi).
- Duzeltme (matiamobility_qc 19.0.1.3.65 -> 1.3.66, SADECE 3 dosya + discovery): (1) liste create=0 delete=0 - satirlar default_get ile ana NCR'dan 1:1 otomatik gelir, kullanici yalniz karar miktarlarini yazar; kaynak SORULMAZ. (2) ncr_id gorunumde explicit readonly=1 (modelde zaten readonly; degistirilemez, salt-okunur gorunur). (3) NcrSplitWizard docstring'ine sabit-satir kontrati isaretlendi. Server guard'i AYNEN (kaynak ana NCR degilse red + RPC bypass kapali).
- Kapi: lint_i18n --strict 0 hata 0 uyari (8 modul), py_compile + XML parse 23/23 temiz. Yeni kullanici metni YOK -> tr.po degismedi. Stored alan YOK (pencere riski yok) ama view/registry icin -u matiamobility_qc yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty + discovery'de 2 yabanci hunk) - commit SADECE bu isin 3 QC dosyasi + discovery'de SADECE bu girdi (hunk-filtreli --cached).
- Siradaki (kullanicida): panel Update now + staging/prod odoo-bin -d test-matia -u matiamobility_qc (manuel -u SART, auto-upgrade duruk) -> wizard'da satir ekleme/silme ikonunun YOKLUGU + satirlarin ana NCR ile birebirligi + confirm akisi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## OCA kalite kontrolleri + XML temizligi (2026-11-19, altyapi)

- CI'a `lint-report` isi eklendi (PR #29): `oca-checks-odoo-module` 0.2.27 + `oca-checks-po` + `pylint-odoo` 10.0.12, `--no-exit` + artifact. Ilk olcum: modul 128 bulgu, PO 45 bulgu. Simdilik `continue-on-error`.
- Temizlik (bu PR): 56 XML dosyasinda `<?xml ... ?>` basligi tek ve kanonik hale getirildi (bazilari hic yoktu, `res_partner_views.xml`'de duplikasyon vardi), 29 `t-esc` -> `t-out`, 14 numeric `<field>` -> `eval`, 1 kanonik-disi baslik duzeltmesi. `lint_i18n --strict` 0/0, XML 56/56 parse, convention testi OK.
- **Tuzak (yerel)**: OCA'nin `xml-header-missing` kontrolu `_get_first_tag` icinde satiri `strip(b" \n")` ile temizliyor; CRLF'li dosyada satir `\r` ile bittigi icin `endswith(b">")` hic tutmaz ve **baslik VARSA BILE "missing" der**. Windows'ta `core.autocrlf=true` oldugu icin yerel sayim yaniltir (52 sahte bulgu), CI'da (Linux, LF) dogru calisir. Ayni bug `--fix` ile duplikat baslik ekliyor - baslik duzeltmesi bu yuzden elle/script ile yapildi (`scratch/normalize_xml_headers.py`).
- Kalan gercek borclar: `xml-deprecated-data-node` 13 (`<odoo><data noupdate="0">`), `xml-tag-position` 15 (stil), `xml-view-dangerous-replace-low-priority` 1, PO duplicate 35 + pretty-format 7 + duplicate-model 3. PO tarafi `--fix` ile ayri PR'da ele alinacak.
- Deploy notu: data/ ve view/ dosyalari degisti -> merge sonrasi panel Update now + `-u <modul>` (data reload) SART; stored alan degisikligi YOK (pencere riski yok).

## MO miktar artisi stok engeline takiliyordu (2026-11-19, kodlandi - Upgrade bekliyor)

- Ariza (kullanici, onayli): MO'da uretim miktari (product_qty) artirilirken stok kontrolu yazmayi durduruyordu; miktar degistirilemiyordu.
- Kok neden (kod): stock_move _check_matiamobility_consume_increase bilesen To Consume artisini stok yoksa blokluyordu; MO miktari artinca core/form bilesen ihtiyacini ayni anda buyuttugu icin planlama yazmasi stok engeline takiliyordu.
- Duzeltme (SADECE 3 dosya, matiamobility_manufacturing): (1) mrp_production.write: product_qty artisinda ayni save matia_allow_demand_increase context'i ile gecer (artan MO'lar ayri, digerleri normal yazilir; UoM degisiminde muafiyet yok); (2) stock_move: demand tarafi bu context'te atlanir + _matia_demand_within_mo_scale (MO qty x unit_factor'a kadar planlama artisi ayri save'de bile muaf, otesi hala bloklu); Consumed (quantity) uretim-akisi guard'i aynen. Stok kapisi Uret aninda (_check_availability) aynen durur.
- Test: yeni test_27_mo_qty_increase_scales_demand_without_stock (direkt sisme bloklu, MO artisi/catch-up serbest, olcek-ustu yine bloklu); mevcut test_16 aynen gecer (direkt artis bloklu).
- Kapi: py_compile OK, lint_i18n --strict 0/0. Stored alan YOK (pencere riski yok) ama kod/registry icin -u matiamobility_manufacturing SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push sonrasi staging otomatik -u (bump 19.0.1.2.66) + prod Apps Upgrade manuel -> stoksuz MO'da miktar artisinin kaydedildigi + direkt bilesen sismenin hala bloklu oldugu + Uret'in stoksuz hala durdugu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Deploy akisi duzeltmesi - "panel Update now" ifadesi GECERSIZ (2026-11-19, bilgi)

- Bu dosyadaki ESKI kayitlarin cogu "panel Update now + manuel -u" der; o gun gecerliydi, BUGUN DEGIL. Guncel gercek:
  - `git push origin main` -> CloudPepper webhook'lari **staging ve prod'a otomatik pull** yapar (manuel "Update now" YOK).
  - **Staging:** "Auto upgrade module(s) on update" ACIK -> manifest `version` bump'i olan modul otomatik `-u` alir.
  - **Prod:** auto-upgrade KAPALI -> kod otomatik gelir, modul upgrade'i MANUEL (Odoo UI -> Apps -> Upgrade, veya `odoo-bin -u <modul>`).
- Tetikleyici **manifest `version` bump`idir**: bump yoksa staging `-u` calismaz (kod gelir, sema uygulanmaz). `scripts/check_manifest_bump.py` pre-commit'te bunu zorlar.
- Hand-off yazarken "panel Update now" deme; sadece "push + bump (gerekiyorsa) -> staging otomatik, prod modul upgrade manuel" yaz.

## MO miktar artisi - 2. kapi: Change Quantity sihirbazi (2026-11-19, kodlandi - Upgrade bekliyor)

- Ariza (kullanici, staging, onayli): WHTR/MO/26-00137-001 5->25 artisinda .66 canli iken yine blok: '[M3H1PB04] ... 25 Adet gerekiyor ama elde yalnizca 0 var'. Log kaniti: hata change.production.qty/change_prod_qty icinden geliyor (standart Miktar Degistir sihirbazi).
- Kok neden (cekirdek-kanitli, SSH): sihirbaz once production._update_raw_moves(factor) ile ham talebi olceklendiriyor, MO product_qty'yi SONRA yaziyor. Olceklendirme aninda MO miktari hala eski degerde oldugu icin .66 muafiyetleri (ayni-save context + MO-olcekli ihtiyac) tutmuyor.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.66 -> 19.0.1.2.67, SADECE manifest + models/mrp_production.py + test): MrpProduction._update_raw_moves override - super ayni matia_allow_demand_increase context'iyle cagrilir. Ham-talep olceklendirmesi tanim geregi planlamadir; bitmis-urun hareketleri guard disiydi zaten (raw_material_production_id yok). Tuketim (quantity) kolu aynen, Uret kapisi aynen.
- Test: yeni test_28_update_raw_moves_without_stock (stoksuz _update_raw_moves(2.0) yukseltir, bloklamaz).
- Kapi: py_compile OK, lint_i18n --strict 0/0. Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push sonrasi staging otomatik -u (bump 19.0.1.2.67) + prod Apps Upgrade manuel -> 26-00137-001'de 5->25 artisinin bloklanmadan kaydedildigi teyidi (TR/EN).

## MO NCR sihirbazi: 'yalnizca rezerve bilesenler' uyarisi her zaman gorunur (2026-11-19, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli): uretim emrinden 'NCR ac' sihirbazinda ust bilgi bandi ('rezerve bilesenler listelenir; yoksa once rezerve edin') yalniz liste bosken gorunuyordu; liste doluyken de gorunmeli.
- Duzeltme (matiamobility_qc 19.0.1.3.149 -> 1.3.150, SADECE 3 dosya): ncr_create_wizard_views.xml bilgi bandi kosulu source_type != 'production' or line_ids -> source_type != 'production' (uretim kaynaginda kosulsuz gorunur; transfer/manuel girisde metin MO'ya ozgu oldugu icin gizli kalir). ncr_create_wizard.py docstring'i guncellendi. Yeni metin YOK -> tr.po degismedi (iki msgid de EN+TR mevcut).
- Kapi: lint_i18n --strict 0 hata 0 uyari (8 modul), py_compile OK, XML parse OK. Stored alan YOK (pencere riski yok) ama view arch DB'de oldugu icin -u matiamobility_qc SART.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Tamir isinde BOM listesi bos: prefill oncesi acilmis isler (2026-11-19, staging backfill - Upgrade GEREKMEZ)

- Ariza (kullanici, onayli): WHUS/NCR/26-00029-R1 ve WHUS/NCR/26-00054-R1 tamir islerinde Manufacturing BOM adi gorunuyor ama Consumed Parts satirlari yoktu. Prodda kayit yok (staging test-matia isi).
- Kok neden (kod + olcum): tuketim satirlari karar aninda BOM snapshot prefill ile dogar (1.3.146, 2026-11-19). Bu isler 11-17/18de, prefillden ONCE acilmis -> 0 satirla dogmus. Liste create=0 + refill dugmesi yok -> eski isler takili kalir (yeni NCRlarda sorun yok).
- Olcum (staging, salt-okunur psql): job 3/4/8de 0 satir; BOM 421 (urun 266, 9 satir) + BOM 121 (urun 978, 5 satir) company 1de, isler company 2de -> fallback ile bom_name gorunuyordu (tasarim). 4. bos is WHTR/NCR/26-00038-2-R1de urun 835in HIC BOMu yok -> liste gizliligi tasarim geregi (BOMsuz tamir = malzemesiz).
- Duzeltme (staging shell, trusted ncr_migration+su, onayli): 3 ise 0 miktar satirlar eklendi (9+9+5; stok hareketi YOK, sadece liste dolar). Tuzak: trusted modda _fill_from_bom_line atlanir -> product_id/uom_id explicit yazildi (ilk deneme NotNullViolation verdi, errors-loga islendi).
- Kapi: view/kod/registry degisikligi YOK -> -u GEREKMEZ; stored alan YOK. 15e yazma YOK, proda DOKUNULMADI.
- Ders: snapshot-prefill getiren her ozellik eski kayitlara backfill gerektirir; liste create=0 ise refill yolu da planlanmali.

## Tamir isi otomatik kaynak: kaynak secimi kalkti, Stok+altlarindan otomatik dusum (2026-11-19, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli): tamir isi tuketim satirinda kaynak konum secimi kaldirildi; kaynagi bos satir Bitir aninda NCR deposunun Stok konumu + alt konumlarindaki serbest stoktan otomatik duser (lot secimi elle kalir, o lotun bulundugu yerlerden duser, birden cok konuma bolunebilir). Kaynagi dolu eski satirlar eski tek-konumlu akisla calismaya devam eder.
- Kapsam (matiamobility_qc 19.0.1.3.150 -> 1.3.151, SADECE 8 dosya): models/ncr_rework.py (YENI auto_source_location_ids + plan_auto_consumption; free_lot_ids root parametresi; _check_complete kaynak sarti kalkti; _check_consumption_stock toplami kontrol eder; _execute cok satirli tek hamle), consume wizard (kaynak opsiyonel + lot listesi Stok-altagacina daraldi), 2 view (wizard required kalkti + form aciklama cumlesi), i18n/tr.po (2 help EN+TR, 1 yeni form cumlesi EN+TR, 1 stale msgid dustu; stok-mesaji mevcut msgid yeniden kullanildi), tests (4 yeni auto-source testi), manifest, plan (plans/rework_auto_source.md). Schema degisikligi YOK (kaynak alani durur, bos gecilebilir) -> bump staging otomatik -u tetiklemek icin.
- Cekirdek teyidi (staging SSH): stock.move _action_done satir-bazli dusuyor (move_line_ids sorted _action_done), tek hamlede cok kaynak konum desteklenir.
- Kapi: py_compile OK, XML 24/24 OK, lint_i18n --strict 0/0, check_manifest_bump temiz. Stok hareketi YOK (test yok, rollbackli test de yok - staging -u sonrasi manuel Bitir akisi teyidi). 15e yazma YOK, proda DOKUNULMADI.
- Siradaki (kullanicida): push sonrasi staging otomatik -u (bump 19.0.1.3.151) + prod Apps Upgrade manuel -> kaynaksiz satirda Bitirin Stok+altlarindan dustugu (tek/cok konum) + lotlu satirda lotun korundugu + kaynagi dolu satirin eski gibi calistigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Tamir isi satiri NCR duzenine + forecast + talimat (2026-11-19, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli, 3 parca): (1) tuketim satiri Etkilenen Urunler duzenine gecti: urun | forecast ikonu | kaynak (depoya gore elinde stoku olan raflar) | lot | miktar | eldeki | birim; TR isi TR deposunun Stok+Yedek Parca kapsamindan bakar (NCR ile ayni stocked_* yardimcilar). (2) urun yaninda forecast ikonu (cekirdek stock_forecasted): rezerv/giris/cikis gorunur, rezerve eden belgeden kaldirilabilir. (3) NCR daki Repair Instructions tamir isi formunda salt-okunur gorunur (related, store yok). (4) formdaki Delete-rows cumlesi kaldirildi (miktarsiz satir zaten cekilmiyor).
- Kapsam (matiamobility_qc 19.0.1.3.151 -> 1.3.152, SADECE 9 dosya): models/ncr_rework.py (YENI available_source_location_ids + available_qty + action_open_product_forecast; lot/kaynak/elder stocked_* kapsam; _execute degismedi - kaynak bosken cok-satirli hamle aynen); ncr_stock.py (olu free_lot_ids referansi temizligi - docstring); consume wizard (domain + On Hand + forecast); 2 view (sutun sirasi + ikon + talimat alani; bom_qty listeden kaldirildi, alan durur); i18n/tr.po (yeni alan/help kayitlari EN+TR, 1 v1 cumlesi guncellendi, Forecast=Tahmin); tests (4 auto-source + 1 forecast testi + eldeki/domain assertion); manifest, plan (plans/rework_consume_row_mirror.md). Schema degisikligi YOK (tum yeni alanlar store=False related/compute) -> bump staging otomatik -u icin.
- Kapi: py_compile OK, XML 24/24 OK, lint_i18n --strict 0/0, check_manifest_bump temiz. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.
- Siradaki (kullanicida): push sonrasi staging otomatik -u (bump 19.0.1.3.152) + prod Apps Upgrade manuel -> satir duzeni (urun|ikon|kaynak|lot|miktar|eldeki|birim) + kaynaksiz Bitirin Stok+Yedekten dustugu + forecast ikonu + talimat gorunumu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Repair Instructions TR anahtari (2026-11-19, duzeltme - Upgrade bekliyor)

- Ariza (kullanici): tamir isi formundaki Tamir Talimati Ingilizce gorunuyordu. Kok neden: ayni EN metin olsa bile ceviri `ir.model.fields` alan-anahtarina baglidir; related alan (ncr_rework__rework_instructions) icin ayri `#:` satiri gerekir. Duzeltme: mevcut TR bloklarina rework alan anahtarlari eklendi (yeni msgid yok) + bump 19.0.1.3.153. Ders: related alana her yeni model-anahtari icin tr.po occurrence satiri sart.

## Forecast ikonu RPC patladi: mrp bom_ids okumasi (2026-11-19, duzeltildi - Upgrade bekliyor)

- Ariza (staging, 1.3.153): tuketim satirindaki forecast ikonuna basinca `Invalid field bom_ids on matiamobility.ncr.rework.line` (log kanitli: hata forecast client action acildiktan sonra). Kok neden: cekirdek forecast `active_model/active_id` baglamiyla acilir; mrp eklentisi (mrp_forecasted/forecasted_buttons.js) cagiran model uzerinde `bom_ids`/`variant_bom_ids` okur. Satir baglamiyla acilinca hem yanlis kayit (satir id) hem olmayan alan -> patlar.
- Duzeltme (1.3.153 -> 1.3.154, SADECE 3 dosya + discovery): satir + sihirbaz `action_open_product_forecast` donusune `context={active_model: product.product, active_id}` kilidi; test context assertion ile genisletildi. Kapilar: py_compile + lint_i18n 0/0 + bump temiz. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.
- Ders: cekirdek client action butonu custom modelden aciliyorsa baglami modele kilitle; mrp kuruluysa forecast/bom okuyan JS her zaman urunu varsayar.

## Tuketilen miktarda cikan-parca karari zorunlu (2026-11-19, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli): degisen miktar girilen satirda cikan parca karari (Hurda / Takip NCR) zorunlu oldu; miktarsiz satir aynen serbest. Mevcut msgid yeniden kullanildi (i18n churn yok). Sihirbazda da ayni kapi (miktar orada zaten zorunlu). Kapsam: 1.3.154 -> 1.3.155 (models/ncr_rework _check_complete + wizard action_confirm + 1 test). Kapilar: py_compile + lint_i18n 0/0 + bump temiz. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.
- Kaynak sorusu cevabi (koda islenmedi, bilgi): kaynak boslugu bilerek opsiyonel - stok tek konumdaysa oto-duser, birden cok konumdaysa istenen raf secilebilir (eldeki o rafi gosterir, Bitir yalniz oradan duser). Secilmezse Bitir tum Stok+Yedek toplamindan otomatik dagitir.

## Cikan parca detaylari otomatik turetiliyor (2026-11-19, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli): tuketim satirinda karar (Hurda/Takip) disinda cikan-parca girisi kaldirildi; urun/miktar/birim satirdan, lot tamir lotundan Bitir aninda otomatik dolar (`_derive_removed_part`). Rapor ayni alanlari gostermeye devam eder (model durur). Sihirbazda sadece karar sorulur. Kapsam: 1.3.155 -> 1.3.156 (line derive + _check sadelemesi, wizard alan/view sadelemesi, view sutun temizligi, i18n: 1 yeni help + 4 stale wizard anahtari dustu, 1 test guncellendi). Kapilar: py_compile + XML + lint_i18n 0/0 + bump temiz. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.


## CI kapisi boslugu + ideal akis (2026-11-19, kodlandi - CI bekleniyor)

- Ariza (kullanici, onayli): `odoo19-tests/test` 6 push'tur kirmizi (1.3.151 -> 1.3.156), mail yagiyor. Kokler: (1) `TestReworkAutoSource.setUpClass` `repaired` urunu icin stok koymuyor, NCR create guard (`_check_availability`, `ncr_line.py:681`) 0 bulup patliyor; (2) `core.hooksPath` olu worktree'yu (`wt-qc-mandatory-gate`) gosteriyordu, pre-commit (`lint_i18n` + manifest bump) main'de CALISMIYORDU (`setup_githooks.ps1` ile onarildi); (3) `lint-report` job'i `--no-exit` ile hep yesil (yorumdaki BLOKLAYICI ifadesi yanlis, duzeltildi); bloklayici kapi `test` job'idir; (4) private free repo'da branch protection YOK (API 403), server-side zorunlu check konulamiyor; (5) `dev_flow` dogrudan `main` push diyordu, CI (~3-4 dk) bitmeden CloudPepper bozuk kodu staging'e cekiyordu.
- Duzeltme (dali `qc-ci-green-gate`): test fixture'a `repaired` icin 5.0 quant (ayni dosyadaki `TestNcrLifecycle` deseni); YENI `scripts/wait_ci.ps1` (daldaki son run'i poll'lar, yesilde 0); `dev_flow` Deploy bolumu CI-kapili akisa cevrilti (dalda calis -> push -> wait_ci -> yesilde merge+push main); workflow yorumu dogrulandi (raporlama, bloklayici degil).
- Test suresi sorun DEGIL: bekleme dalda olur (deploy tetiklenmez), merge yalniz yesilde. Kapi: py_compile OK, `lint_i18n --strict` 0/0. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: dal push + `wait_ci` yesili -> `main` merge+push -> staging otomatik `-u` sonrasi NCR akis teyidi (TR/EN).

## Karar transferi kararda rezerve oluyordu: _autoconfirm_picking (2026-11-19, kodlandi - Upgrade bekliyor)

- Ariza (kullanici, staging): WHTR/NCR/26-00053-R1 Bitir `WHTR/NCR Alani konumunda ... yalnizca 0.0 mevcut` dedi. Kok neden: onarilan unite (lot 328, 1 adet) karar transferi WHTR/INT/26-00015 tarafindan rezerve edilmis (assigned). Kimse tiklamadi: create_uid/admin + create=write ayni saniye -> ayni transactionda atanmis. Mekanizma (cekirdek-kanitli): karar `_prepare_execution_picking` hamle satirlarina `quantity` dolduruyordu; `stock.picking._autoconfirm_picking` miktarli taslak hamleyi otomatik onaylayip rezerve ediyor.
- Duzeltme (1.3.156 -> 1.3.157, SADECE ncr.py + manifest + discovery): kapanis hamle satirlarinda `quantity` doldurulmuyor (depocu kapatmada gercegi girer), rework kararinda lot da bos birakiliyor (lot rotasyonu eski lotu bosaltir; depocu tamirli lotu secer). Kapatma dogrulamasi (`_check_close_execution`) tamamlanmis miktara baktigi icin etkilenmez. Paralel oturumun inventory dosyalari commit DISI.
- Test notu: mevcut assigned transferler kodla duzelmez; WHTR/INT/26-00015 (+ varsa WHUS/INT/26-00006, 26-00009) Envanterden Rezervi Birak ile cozülür, sonra tamir Bitirilir. Kapi: py_compile + qc lint_i18n 0/0 temiz (23 uyari + bump hatasi paralel inventory isine ait). Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.

## Tamir kararinda iade transferi acilmiyor (2026-11-19, kodlandi - Upgrade bekliyor)

- Karar (kullanici, onayli): son karar belli olmadan INT transfer emri acilmamali; tamir sonrasi yeni tur acilabilir, olumsuz hukumde hurda/iade de mumkun. Kapsam: rework kararinda `_prepare_execution_picking` artik CAGIRILMIYOR (sadece `_prepare_rework_jobs`); iade transferi kapanista `_prepare_missing_execution_documents` ile taslak olusur (tamirli miktar+lot belli olduktan sonra depocu yurutur, kapatma dogrular). Diger kararlar aynen (kararda taslak). 1.3.157 -> 1.3.158, SADECE ncr.py + manifest + discovery. Kapilar: py_compile + qc lint 0/0. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI.
- Not: 1.3.157 oncesi karar verilmis NCRlardaki assigned transferler kodla duzelmez (WHTR/INT/26-00015 + WHUS/INT/26-00006/26-00009): Envanterden Rezervi Birak ile coz, sonra Bitir/Kapat.

## 15 lot soyagaci arsivi (2026-11-19, kodlandi - staging Upgrade TAMAM, import bekliyor)

- Is (kullanici, onayli): eski tarihli seri/lot kartina tiklayinca alt bilesenlerin lot/seri bilgileri gorunecek (TR+US, tum urunler; TEKRMD ile sinirli degil).
- Olcu (15 dump.sql streaming parse): lot 3951 (TR ~1292/US ~2659), done MO 1455 (bitmis-lotlu 602, uretilen lot 595), tuketim satiri 25476 (lotlu 13813 + lotsuz 11663, 1457 farkli bilesen lotu), giris satiri 1860 farkli lotta. 15'te bitmis seri `stock.move.line.lot_id`'de DEGIL `mrp.production.lot_producing_id`'de durur; 19 cekirdek Traceability butonu eski lotlarda bos kalir.
- Kapsam (`matiamobility_inventory` 19.0.1.2.5 -> 2.6, 12 dosya): YENI salt-okunur `matiamobility.lot.genealogy` (bitmis lot + tur + bilesen urun/lot + miktar + birim + `15:` belge ref + tarih + tedarikci + sirket; uretimde urun sarti constrains) + `stock.lot` One2many (store yok, pencere riski yok) + lot formunda "Odoo 15 Genealogy" sekmesi + sirket kurali (user: kendi sirketleri, manager: hepsi) + i18n EN/TR + test (3 adet, post_install) + plan + `scripts/migrate_from_15/m6_genealogy.py` (header-driven COPY parse, 15 canliya baglanmaz — soguk arsiv; staging dry-run: payload 27906, skip urun-yok 1 + mo-lotsuz 1612 + giris-lot-yok 6).
- Tuzak (cevresel, kod degil): `wait_ci` 900s TIMEOUT verdi — dal `feat/*` oldugu icin workflow (`push: [main, qc-*]`) hic tetiklenmemis. Cozum: PR #32 acildi (`pull_request` tetikler), run 44503454416 success -> main merge+push. Ders: CI kapisi gerekiyorsa PR ac veya `qc-*` dal adi kullan.
- Kapi: py_compile + XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, pre-commit gecti, CI success. Staging dogrulandi (modul 2.6 installed, model 16 field, view 1608 inherit 687). Stok hareketi YOK, 15'e yazma YOK (dump salt-okunur), prod'a DOKUNULMADI.
- Siradaki (ayri onaylar): staging import `--write` (~27.9k satir, saat-mertebesi) -> sayim + TEKRMD ornek caprazi; sonra prod Apps Upgrade + prod import. Testler `--test-tags /matiamobility_inventory` ile staging'de ayrica kosulabilir (`-u` kosturmaz).

## Staging import tamamlandi (2026-11-19, 27.906/27.906 - 2 debug satiri silinmeyi bekliyor)

- Kosu 1: ok 27812 + fail 94 (hepsi `502 Bad Gateway` — staging'in kisa sureli erisilemez pencereleri; resume log `scratch/m6_genealogy_staging.log` kaldigi yerden devam eder).
- Kosu 2 (retry): ok 76 + fail 18. Kok neden (iki katmanli): (1) Bu 18 satir OUT/INT fisli teslimat satirlariydi; script hepsine picking tedarikcisini (`partner_id`) yaziyordu — oysa alan "Supplier", musteriye "Supplier" demek yanlis. (2) Harita bayatligi: `plog`'daki 19 ortak id'lerin bir kismi 19'da artik YOK (422/423 test temizliginde silinmis, 426-438 staging'de yok) → dangling M2O, Odoo "restrict" Fault'u (mesaj silme-sanki gorunur ama sebep kayip FK).
- Duzeltme (SADECE `m6_genealogy.py`, commit bekliyor): giris satirlarinda tedarikci YALNIZ IN fisinde baglanir (OUT/INT: `musteri-satir` sayaciyla partnersiz); payload sonrasi FK dogrulama (2431 lot + 11 ortak batch-read; eksik lot satiri duser, eksik bilesen-lot/ortak null'lanir). Kosu 3: ok 18 fail 0 → toplam 27906 (uretim 25475 + giris 2431) + dry-run sayimlari birebir tutuyor (`27088-1612-1`, `musteri-satir` 992).
- Capraz teyit (staging): `15:WHUS/MO/23-00023` 135 tuketim satiri lot 1945'e yazilmis (ornek: Connector 24Pin `215000`, Gas Spring `213901`, Chest Shield `244632/244630`); TEKRMD tuzagi: 19'da `23H01B01` adinda IKI lot var (1945 = 15 lot 4474'un gercek karsiligi, 136 satir; 2424 = baska 15 lotun karsiligi, 1 giris satiri) — ada gore bakma, id haritasi gecerli.
- ACIK: debug sirasinda acilan 2 cop satir (id 27925/27926, lot 3141'de yanlis `15:WHUS/OUT/26-00049` giris satirlari) — modelde unlink YOK (tasarim), silme superuser/shell ister (ayri onayli). Stok hareketi YOK (arsiv modeli), 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: 2 satirin shell ile silinmesi (onay) -> prod Apps Upgrade + prod import (ayri onay). Testler `--test-tags /matiamobility_inventory` hala ayrica kosulabilir.

## Staging import tamamlandi - dogru haritalarla (2026-11-19, 27.904/27.904, 0 fail)

- Kok neden (iki harita da bayatti): `m2_lot_staging.log` (15->19 lot) ve `m2_import_staging.log` (15->19 sablon) eski DB halinden kalma; 5/5 ornekte yanlis eslesme (orn. 15 lot 6018/25K22B01 -> 19 lot 3038/'244604'; 15 M1H2RN02 sablonu -> 19 N1CHRN10 sablonu). 15 MO verisi saglamdi (satir-hareket birebir, miktarlar gercekci); kullanicinin "cogunlugu yanlis" gozlemi harita artefaktiydi.
- Duzeltme (m6): lot eslesmesi (ad, urun-kodu, sirket) uclusu — olcum 3946/3951 birebir, 0 cakisma; urun eslesmesi `default_code` — olcum 992/993 birebir (tek eksik M2WHAN02). Pilot 25K22B01'de 135/135 satir 15 dokumuyle capraz dogrulandi (kod+lot+miktar). View'dan kind/supplier sutunlari kaldirildi (istek uzerine, 2.7).
- Kosu: once 27.906 satir silindi (psql, onayli) + resume log sifirlandi; kesinti sonrasi uzlasma (DB sayim - log = 217 tampon kaybi, `RECOVERED` damgasi) + her yazimda flush eklendi. Final: payload 27.904, ok 27.904 fail 0. Dagilim: uretim ~25.5k + giris ~2.4k; TR 7762 + US 20142.
- Teyitler: 25K22B01 (3553) 134 dogru bilesen (M1H2RN02/03/04, motor, kablo...); 23H01B01 (2424) 136 satir; 3038 ('244604' User Panel lotu) User Panel bilesenleri (UP PCB, Joystick, Keypad...) — uc ayri urun/serde dogru dagilim.
- Ders: eski DB'den kalan `scratch/*.log` haritalara guvenme; ad/kod-uclu eslesme + olcum sart. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: prod Apps Upgrade (manuel) + prod import `--prod --write` (ayri onay; m6 prod yolu ayni uclu-mantiga cevrildi).

## NCR is akisi semasi (2026-11-19, belge)

- Is (kullanici, onayli): butona basinca ne oldugunu gosteren akis semasi istendi. `docs/ncr_workflow.md` + `docs/ncr_flow.png` (kaynak `docs/ncr_flow.dot`, Graphviz) eklendi: durumlar, 7 buton tablosu, karara gore belge/kapanis sarti, 5 tasarim notu. Kod degisikligi YOK (bump yok), sadece belge.

## Paylasilmis lot birlestirme: 1061 cift -> tek kayit (2026-11-19, staging TAMAM)

- Is (kullanici, onayli): TR+US ayni (ad, urun) cift kayitlar vardi (1061 grup, 2122 lot); is kurali "her zaman ortak". 261103 ornegi: TR 3614 (34 satir) dolu, US 3731 (2 satir).
- Olcum: iki taraf da dolu 474 grupta satirlar BIREBIR karsilastirildi (urun+lot+miktar+kaynak) — 446'si farkli gecti (ayni satir iki tarafta YOK), esit/alt-kume SIFIR. Kazanan: cok referansli, esitlikte TR (261103 -> 3614 gecerli).
- Tuzaklar (cozuldu): (1) `search_read` limit+offset'siz cagiri eksik saydi; `read_group(..., ['__count'])` kesin sayim verir (anahtar `__count`). (2) Kayitli `stock.picking.lot_id` DB'de YOK (hesaplanan alan). (3) Capraz-sirket repoint ORM'de company check'e takilir (96 satir); cozum: tasima dahil TUMU tek psql transaction'da (ORM bypass, sifir-kontrol ROLLBACK'li).
- Yontem: `scripts/merge_shared_lots.py` (dry-run 2482) + `scripts/merge_shared_lots.sql`: repoint (19 M2O + 4 M2M rel) -> sifir-kontrol (22 FK + 4 rel) -> sil -> sirketsizlestir. Sonuc: 1061 silindi, 1061 paylasildi, kalan cift 0, paylasimli lot 57 -> 1118. 261103 tek kayit (3614, sirketsiz, 35 satir).
- Onleme (PR #33): `stock.lot.create` override + `write` guard + 3 test + i18n (bump 2.8). Cekirdek dayanagi: `_check_unique_lot` paylasimli+sirketli ikiliyi yasaklar, iki sirketliye izin verir.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## CloudPepper vs SSH ayrimi netlesti + config guncellendi (2026-11-19, belge/config)

- Tespit (kullanici sorusu + canli test): `cloudpepper` MCP aktif (`list_servers`: 1 `available` 199.247.4.124; `list_instances`: prod `matia` + staging `test-matia`, ikisi `started`). `ssh_cloudpepper` ham SSH (`exec`/`tmux_*`), `cloudpepper` platform API'si (46 arac: durum/log/git-modul/backup/postgres/odoo.conf/audit).
- Degisiklik (SADECE 5 config/belge dosyasi, kod yok): `AGENTS.md` (MCP matrisi: `cloudpepper` ONCE, SSH yalnizca ham komut; "Update now" YASAK; iki instance yazildi), `.agents/rules.md` (tek instance -> iki instance; restart tercihi `restart_instance`; CloudPepper-vs-SSH zorunlu ayrim), `.agents/workflows/dev_flow.md` (log: ONCE `tail_instance_log`/`find_log_errors`), `docs/odoo19/INDEX.md` (MCP: iki instance + `cloudpepper` onceligi), `opencode.json` (cloudpepper + permission yorumlari guncellendi).
- Kural: log/conf/stats/backup/modul-deploy/audit icin ham SSH DEGIL `cloudpepper`; SSH yalnizca `cloudpepper`'in vermedigi isler (`systemctl`, `ps`, dosya, manuel `odoo-bin -u`, `psql`). Server 19'a pinli; async islerde 2-3 dk poll; login linki yok (dashboard).

## Paylasim guard'i canlida dogrulandi (2026-11-19, staging TAMAM)

- PR #33 CI yesil -> main merge + push -> staging otomatik `-u` (inventory 2.8 `installed`, CloudPepper `list_installed_modules` ile teyitli).
- Canli test (staging XML-RPC): ayni ad+urun TR sirketiyle acildi -> id 4048, sirket bos (zorla paylasimli); US sirketiyle tekrar acildi -> AYNI id 4048 (kopya yok). Test lotu psql ile silindi (0 referans teyitli). `261103` tek kayit olarak duruyor.
- Kalan: prod sirasi — Apps Upgrade (manuel) + prod import `--prod --write` + prod merge SQL + guard upgrade `-u` (hepsi ayri onayli).

## Prod tamamlandi: import + merge + paylasim (2026-11-20)

- Prod Apps Upgrade (kullanici) -> inventory 2.8 `installed` (CloudPepper teyitli).
- Import `--prod --write`: 27.906/27.906, 0 fail (tek kosu; eslesme 2431/2432, 408 giris tedarikcisiz (harita disi), uom 20/21 eksik olan satirda bos).
- Merge SQL: `matiamobility_ncr_rework_removed` prod'da YOK (kaldirilmis alanin hayalet tablosu; staging'de var) -> script `IF EXISTS` guard'li hale getirildi; staging no-op ile dogrulandi. Prod kosu: 1061 grup, canary OK, repoint (move 100 + quant 141 + genealogy 1478+711 + ncr 35), 1061 silindi + 1061 paylasildi, 0 cift. Sonra toplu sirketsizlestirme: 1825 satir -> 2943/2943 paylasimli.
- Teyit (prod): toplam 27.906 satir; 25K22B01 tek kayit (3553, sirketsiz, 135 satir); 261103 tek kayit (3614, sirketsiz, 35 satir).
- Stok hareketi YOK (sadece lot FK + sirketsizlestirme), 15'e yazma YOK.

## Tum lotlar paylasimli yapildi (2026-11-19, staging TAMAM)

- Gozlem (kullanici, ekran goruntulu): birlestirme sonrasi tekil lotlar hala sirketli gorunuyordu (orn. TEKRMD02 seri listesindeki TR/US ibareleri). Guard yalniz YENI lotlari sirketsiz aciyordu; mevcut tekiller sirketli kalmisti.
- Olcu: toplam 2945 lot; 1118 paylasimli, 1827 sirketli, cift grup 0 (hepsi (ad, urun) tekil -> toplu sirketsizlestirme guvenli).
- Islem (onayli, tek psql transaction): `UPDATE stock_lot SET company_id = NULL WHERE company_id IS NOT NULL` -> 1826 satir (1'i araya giren guard-uretiminden zaten sirketsizdi), sonuc: 2945/2945 paylasimli, 0 cift. Ornek: 261103 (3614), 25K22B01 (3553), 23D03BA1 (2242) tek kayit + sirketsiz.
- Not: soyağacı satirlarinin kendi `company_id`'si durur (kural kapsami; tarihce sirket-bazli gorunur). `_compute_company_id` urune sirket verilirse lotu tekrar sirketleyebilir — o durumda guard yeni olusumu engeller (mevcut kayit paylasima acilir).

## Kisa lot temizligi: 33 cop silindi, 4 gercek parti duruyor (2026-11-19, PROD)

- Sikayet (kullanici, onayli): ozellikle 1 karakterli yanlis lotlar. Olcum (prod): 1-2 karakterli 37 lot (hepsi Nov-10 toplu acilis).
- Ayristirma: 33 TEKRMD kupuru (`1`-`29`) iki sistemde de sifir referansli (15: 0 hareket/0 stok/0 UE; prod: 0 hareket/0 stok/0 NCR/0 QC/0 soyagaci) -> COP, silindi (tek psql, referans korumali NOT EXISTS ile; 33 silindi, 4 kaldi). 4 N2TRAN06 (`X`,`9`,`12`,`19`) GERCEK parti (15: hareket+stok+3 bitmis UE `23-00018/21/28`; prod: 51 soyagaci satiri) -> duruyor, bunlar seri degil parti numarasi.
- Not: 15'te ayni ad farkli urunlerde de geciyor (orn. `181800` dort urunde) — birlestirme/temizlik yalniz (ad, urun) eslesmesinde yapildi, capraz urune dokunulmadi. Stok hareketi YOK, 15'e yazma YOK.

## 3 haneli lotlar: 125 silindi, 54 duruyor (2026-11-19, PROD)

- Is (kullanici, onayli): 3 haneliler de incelendi. Olcum (prod): 179 adet; 15'te de 179 (ayni kumeler, 2022-2026 arasi organik olusum — tek seferlik yigin degil).
- Ayristirma: 125 TEKRMD bitmis-urun lotu sifir referansli + seri formati disi (bitmis seri `YYWWNN` olur) -> COP, silindi (tek psql, NOT EXISTS korumali; `431` korumaya takilip dogru sekilde kaldi). 2 baglantili (`431`/TEKRMD03 117 satir, `454`/M2WHAN04 5 satir) -> duruyor. 52 bilesen sayisali bos (tedarikci parti numarasi olabilir; 4-5 hanelilerde `V1.5`, `US02` gibi gercek semalar da var) -> dokunulmadi.
- Kalan 4 kisa lotun detayi (`X`,`9`,`12`,`19` — hepsi N2TRAN06/US): sayimla girip parca parca teslim edilmis gercek partiler (orn. `X`: Mayis'ta +5 sayim, Mayis/Temmuz/Aralik'ta 1+1+2+1 teslimat; `9`: MO 25 uretimi + sayim + teslimat). Silinmedi, dogru karar.
- Stok hareketi YOK, 15'e yazma YOK.

## NCR urun girisi: 3 hareket sutunu kaldirildi (2026-11-20, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): NCR 1. Report sekmesindeki urun giris listesinde (line_ids, Batches) `Segregation Move`, `Decision Move`, `Scrap Order` sutunlari gereksiz gorunuyordu (ekran goruntulu).
- Kapsam (SADECE `views/ncr_views.xml`, 3 satir silme): giris listesindeki `segregate_move_id` / `closing_move_id` / `scrap_id` `<field>` kayitlari arch'tan cikarildi (once `optional="hide"` ile sutun secicide gizliydiler, simdi listede hic yok). Model alanlari DURUR (karar/kapanis mantigi + 5. Close sekmesindeki belge zinciri + rapor aynen kullanir); sadece giris gorunumunden kalkti. Yeni metin YOK -> `tr.po` degismedi (msgid'ler model + Close + raporda yasamaya devam eder).
- Kapi: `lint_i18n --strict` 0/0, XML parse OK, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok, bump gerekmez) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## NCR bilgi satirlari tek satirda birlesti (2026-11-20, kodlandi - Upgrade bekliyor)

- Is (kullanici, onayli, ekran goruntulu): NCR formunun ustunde 2 bilgi satiri ust uste duruyordu (durum cumlesi + `Reporter: ... Can be done by ...` satiri); kisalarak tek satirda verilmesi istendi.
- Duzeltme (SADECE `views/ncr_views.xml`, view-only, bump YOK): taslak/incelenen/kararli statik cumleler kaldirildi (statusbar + `x_next_step` cozucusuyle ayni bilgi tekrardi); tek `alert-info` satiri kaldi (`x_next_step` + `•` + aktor adlari, `Can be done by` etiketi atilarak kisaltildi). Kapali/iptal satirlari aynen (next-step uretmezler, zaten tektiler). Model/alan degisikligi YOK. Kaldirilan 3 cumlenin `tr.po` kaydi stale kaldi (zararsiz, lint 0/0; temizlik ayri committe yapilabilir).
- Kapi: `lint_i18n --strict` 0/0 (qc), XML parse OK, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Split kararda otomatik popup kalkti (2026-11-20, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): karar olarak Split secilip Submit Decision`a basilinca split wizard`i otomatik aciliyordu; istenen karar kaydedilip yukaridaki "Karara Gore Bol" butonunun beklemesi.
- Duzeltme (SADECE `wizards/ncr_decide_wizard.py` + test, bump YOK): `action_submit_decision` split dalinda `ncr.write(vals)` aynen kalir, donus `ncr.action_open_split()` yerine NCR form action (diger kararlarla ayni); state `submitted` kalir, `decision=split` yazilir. `decided` erken gecis mumkun degil (`_check_state_requirements` split`te `child_ids` ister, `ncr.py:3167`); `decided` split confirm`de cocuklarla yazilir (`ncr_split_wizard.py:502`). View degisikligi YOK: header butonu zaten `submitted + split` iken gorunur, banner `submitted_split` (`ncr.py:1180`) akisi destekler. Validasyon confirm`deki `_check_split_ready` aynen.
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Yeni test `test_decide_split_returns_to_form_without_auto_popup` (karar=split, state=submitted, cocuk yok, donus NCR formu, `x_splittable`). Stored alan YOK (pencere riski yok, bump gerekmez); saf-Python degisikligi icin `-u` gerekmez, servis restart yeter. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.

## Split kararda NCR decided`a geciyor, bolme butonla bekleniyor (2026-11-20, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): karar olarak Split secilip Submit`e basiliyordu ama NCR `submitted` kaliyordu; istenen karar aninda `decided`, bolmenin header "Split by Decision" butonuyla yapilmasi (otomatik popup yok).
- Duzeltme (`matiamobility_qc` 19.0.1.3.179 -> 1.3.180, SADECE 8 dosya): (1) decide wizard split ozel dali silindi, tum kararlarla ayni yol (gate + write + `action_decide` + form donusu); (2) decide gate`ten cocuk sarti kalkti (karar aninda cocuk olamaz; kapsama sarti kapanista `_check_close_split` ile durur, cocuksuz Close "does not add up" yer); (3) `action_open_split` + split confirm `submitted/decided` kabul eder (legacy submitted+split kayitlar da bolunebilir); (4) buton kosulu `state not in (submitted, decided)`; (5) banner: cocuksuz decided split `submitted_split` ("Split into child NCRs (header)", yeni etiket yok); (6) tr.po: 2 msgid guncelleme + 1 stale dusus.
- Kilit teyitleri: `decision` PHASE3`te (decided sonrasi kilitli, split sabit); `_prepare_decision_moves` split`te erken donuyordu (belge yok); `_check_ncr_stock` submit`teki ayirma uzerinden gecer; `submitted -> decided -> closed` gecisleri aynen. Kapi: py_compile + XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (view arch degisti -> bump, staging otomatik -u icin). Yeni test `test_decide_split_returns_to_form_without_auto_popup` (decided + cocuk yok + form donusu + `submitted_split` banner + Close blok). Stored alan YOK. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.

- Takip (kullanici, onayli): cocuksuz decided split`te header "Split by Decision" butonu gri gorunuyordu; bekleyen asil is o oldugu icin `class="btn-primary"` verildi (o durumda diger birincil butonlar gizli, tek birincil kalir). Bump 19.0.1.3.181 (view icin staging otomatik -u).

- Takip (kullanici, onayli): split wizard`inda salt-okunur NCR alani kaldirildi (fazla bilgi; model alani durur, sadece gorunumden cikti). Bump 19.0.1.3.182 (view icin staging otomatik -u).

- Takip (kullanici, onayli): split wizard satirlarinda "Kaynak Parti" sutunu yer kapliyordu; `source_line_id` zaten `invisible="1"` tasiyordu ama Odoo 19 listede sutunu o gizlemez (`column_invisible` gerekir, HOT deseni) -> `column_invisible="1"` + yorum guncellendi. Tasiyici arch`ta durur (sutun secicide de yok). Bump 19.0.1.3.183 (view icin staging otomatik -u).

- Takip (kullanici, ekran goruntulu, onayli): 5. Close sekmesindeki "Kapanis Kontrol Listesi" dar sutuna sikisiyordu; Html alan `group` icinde tek hucreye dusuyordu -> grup kaldirilip `separator` + ciplak alan yapildi (ayni sayfadaki Child NCRs deseni, tam genislik). Yeni metin YOK. Bump 19.0.1.3.184 (view icin staging otomatik -u).

- Takip (kullanici, onayli): decided ust NCR`da "Karara Gore Bol" `Yeni NCR`ler hep taslak baslar` uyarisi veriyordu; create guard yalniz `submitted` ustu kabul ediyordu -> `submitted/decided` kabul eder. Ayrica confirm`deki ikinci `decided` yazimi kaldirildi (eski akistan kalma; yeni akista ust zaten decided, tekrar yazim `Illegal transition` uretir): `submitted` ustte eski yol aynen, `decided` ustte yalniz not + tedarikci iyilestirmesi yazilir (karar kilidi icin `ncr_split` muafiyeti eklendi). Yeni test `test_split_after_decided_creates_children` (cocuk `submitted`, ust `decided` kalir). Bump 19.0.1.3.185 (staging otomatik -u icin).

- Takip (kullanici, ekran goruntulu, onayli): Tamir sekmesindeki is satirina tiklama popup aciyordu; satir basi `Open Job` dugmesi eklendi (`ncr_rework.action_open_record` ana icerikte form sayfasina gider; x2many satir tiklamasi degismez). `Open` search filtresiyle (`Acik`) cakismamasi icin `Open Job` / `Isi Ac` kullanildi. Bump 19.0.1.3.186 (staging otomatik -u icin).

## Dogrulama is bitimine tasindi (2026-11-20, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): bitiren teknisyen muayene bulgusu + Gecti/Kaldi hukumunu bitirirken girer (finish wizard, ikisi zorunlu); NCR Tamir sekmesi aynayi okur, yonetici Record New Decision ile devam eder. "Sonraki Tamir Turunu Baslat" kalkti (yeni tur = tamirle yeni karar); "Dogrulamayi Kaydet" yalniz hukumsuz-bitmis legacy islerde gorunur. Sartli Gecti yalniz Record Concession wizard`iyla (manager, gerekce + mevzuat sarti, approver = self). Kapanistaki yonetici + farklilik kurali kalkti (bitirenin hukmu yeter).
- Kapsam (`matiamobility_qc` 19.0.1.3.186 -> 19.0.1.3.187): job`da YENI stored `verify_note`/`verify_verdict` (sema -> bump sart); YENI finish wizard + concession wizard (view + access + tr.po); NCR `_mirror_rework_verification` (`ncr_finish` ctx muafiyeti + RPC re-dogrulama) ve `ncr_concession` muafiyeti; resolver: fail->rework_fail, pass->ready_close, hukumsuz-bitmis->legacy rework_verify; rework_fail etiketi "Record new decision"; `action_rework_round` + butonu silindi; job Finish butonu wizard`a baglandi; fail/Kaldi mesaji "yeni karar" diline cevrilip checklist`e aynen yansidi; verify-wizard yardim metni notrlandi (farklilik sarti kalkti).
- Tuzak: faz muafiyetleri yalniz ilgili context + (concession`da) manager + dar alan-kumesiyle sinirli tutuldu; forged ctx RPC`de ayni kapiya carpar (`_check_finish_mirror` / `_check_concession_write`). Ayrica `errors-log.md`deki baska oturumun 2026-11-12 satirinda eksik `->` vardi, push kapisi kirmiziydi; kelimeler korunarak ayrac eklendi (`lint_error_log` 0).
- Test: `test_reporter_verdict_passes_close_gate` (teknisyen hukmu kapanisi gecirir), `test_finish_pass_mirrors_and_closes` (ayna + ready_close + Close), `test_finish_fail_returns_for_new_decision` (rework_fail + redecide round 2), `test_concession_records_conditional_pass`. Kapi: py_compile + XML + `lint_i18n --strict` 0/0 + `check_manifest_bump` + `lint_error_log` temiz. Stored alan 2 YENI (job verify cifti; NCR aynasi store yok). Stok hareketi YOK (test yok, rollback`li test de yok), 15`e yazma YOK, prod`a DOKUNULMADI.

- Takip (kullanici, onayli): `rework_fail` adiminda "Record New Decision" gri gorunuyordu; bekleyen asil is o oldugu icin `class="btn-primary"` verildi (Start Next Repair Round kalktigindan o adimda tek birincil kalir). Bump 19.0.1.3.189 (view icin staging otomatik -u).

- Takip (kullanici, onayli): Tamir sekmesinde satira tiklama popup aciyordu; satir basi "Open Job" dugmesi kaldirildi, yerine `ncr_rework_open.js` yamasi: yalniz `rework_job_ids` alaninda satir tiklamasi ana icerikte is sayfasina gider (`X2ManyField.openRecord` override, defansif - basarisiz olursa eski dialoga duser). Diger x2many listeler aynen dialog acar. `action_open_record` metodu + tr.po "Open Job" kaydi dustu. Kapi: node --check + py_compile + XML + `lint_i18n --strict` 0/0 + bump temiz. JS CI`da kosmaz - staging`de tiklama teyidi gerekir. Bump 19.0.1.3.190 (view/asset icin staging otomatik -u).

- Takip (kullanici, onayli + toast kaniti): satir yamasi yuklenmisti ama `view_mode: "form"` anahtari v19 `doAction` icinde `views.map` patlatiyordu (toast: `hasAction=true` + `Cannot read ... map`). Cozum: cekirdek `switchToForm` cagrisi aynen kopyalandi (`views: [[false, "form"]]` + `resIds` pager); tani toast`lari kaldirildi. Bump 19.0.1.3.192 (staging otomatik -u).

## Karar transferleri onaylı açılıyor + tamirde karar anında (2026-11-20, kodlandi - CI bekleniyor)

- Ariza (kullanici, onayli, 2 istek): (1) NCR karar transferleri taslak degil hazir (onayli) acilsin, depo ana ekranda yakalasin; (2) tamir isi bitince degil karar verilince transfer emirleri acilsin.
- Kok neden arastirmasi (onceki oturum, staging salt-okunur): 26-00079 `decided`/rework, `return_picking_id=NULL`, 0 transfer; `action_close` ayni transaction'da yarat+denetle yaptigi icin UserError tum yaratmayi geri aliyordu (sira sayaci geri alinmaz -> her tiklamada INT numarasi artiyor, listede hicbir sey yoktu).
- Kapsam (`matiamobility_qc` 19.0.1.3.192 -> 1.3.193, SADECE 9 dosya): (1) `_prepare_execution_picking` sonunda `action_confirm()` + chatter ("... is ready in Inventory ..."); (2) `_prepare_decision_moves` rework dali artik transfer de acar (miktar 0 + lot bos aynen, erken rezerv/dogrulama yok); (3) `_prepare_scrap`/`_prepare_missing_execution_documents` bool doner; (4) `action_close` kurtarma urettiyse dogrulamaz — chatter + `_open_execution_documents` action'ini doner (kalici olur, sonraki kapatma dogrular); (5) "draft/taslak execution documents" diyen 5 kullanici metni "ready/hazir" diline cevrilti (decide wizard info + gate confirm + redecide help/info/confirm + `return_picking_id` help) + 2 yeni msgid (EN+TR).
- Degismeyenler: hurda taslak kalir; fis-iadeli tedarikci iadesinde picking yok (fisin Return akisi aynen); miktar/lot satirlari aynen; `write` closed kapisi aynen; rozet sadece `done` ayirir (onay rozeti bozmaz); re-decide eski transferi iptal eder (done ise bloklar, aynen).
- Harita (tum QC modulunde transfer/hareket acan noktalar): Submit `_segregate_stock` (origin->NCR, aninda bitmis); karar: return_stock/vendor-standalone/rework -> onayli transfer, vendor-fis -> aninda NCR->origin iade hareketi + fisin Return'u, scrap -> taslak hurda, split -> hicbir sey (cocuklar bayragi tasir); kapanis kurtarma (eksikse yeniden yaratir, bu degisiklikle kalici); re-decide eskisini iptal edip yeniden kurar; iptal NCR->kaynak geri tasir; tamir bitimi tuketim/lot-rotasyon (direkt bitmis hareketler, picking yok).
- Test: YENI `test_decide_rework_opens_confirmed_transfer` (kararda transfer var + draft degil + karar hareketleri bagli) + `test_close_rescue_persists_transfer_and_recloses` (miras-kayit simulasyonu: kurtarma NCR'yi decided tutar, action transferi acar, DB'de kalici; onaydan sonra kapanir).
- Kapi: py_compile + XML + node --check + `lint_i18n --strict` 0/0 + `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama kod/view icin `-u matiamobility_qc` SART (staging otomatik). Stok hareketi YOK (test yok, rollback'li test yok), 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi 26-00079'da kurtarma-kapanis (transferin listede gorunmesi + onay + kapatma) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

- Duzeltme (kullanici, onayli): tamir karari transfer ACMAMALI — "tamir = sadece tamir isi, iade transferi iade kararinda acilir" (kodda re-decide akisi zaten boyle). Geri alindi: `_prepare_decision_moves` rework dali SADECE is acar; kurtarma rework'te yaratmaz; transfersiz tamir-kapanis "once iade karari ver (Yeni Karari Kaydet)" der. 26-00079'un cozumu kapanis-degil iade-kararidir (re-decide return_stock -> onayli INT -> onay -> kapat). Testler 3'e cikti (tamirde-transfer-yok + hurda-kurtarma + tamir-pass->iade->kapat uctan-uca). Bump 19.0.1.3.194. Kapi: py_compile + `lint_i18n --strict` 0/0 + bump temiz.

## Genel belge agaci: Odoo Documents EE-only, CE icin OCA DMS (2026-11-20, web arastirmasi - kod yok)

- Soru (kullanici): urune bagli olmayan, agac yapisinda genel dokuman kutuphanesi var mi?
- Bulgu: Odoo'nun Documents uygulamasi Enterprise-only (CE kaynak agacinda `addons/documents` YOK; forum + karsilastirma tablosu dogruladi). Biz CE oldugumuz icin o yol kapali.
- Aday: OCA `dms` reposu (LGPL-3, 19.0 dalinda `dms` 19.0.1.1.7 mevcut, default branch 19.0): kok dizinler + alt dizin agaci, dosya kayitlari, okuma/olusturma/yazma/silme ayri erisim gruplari, 3 depolama (Database/Attachment/File), etiket/kategori, portal + token'li paylasim linki, Documents gorunumu. Ekosistem: `dms_field` (herhangi bir kayda klasor agaci baglar), `dms_auto_classification` (ZIP yukleyip sablonla klasorlere dagitir - toplu yukleme senaryomuza uyar).
- Not: `dms` Beta olgunlukta anilir; `dms_version` PR birlesmedi (surum takibi yok) - bizim urun-PDF surum mantigimiz (`product.document` + arsiv) ayri kalir, cakismaz.
- Alternatifler elendi: SBS Document Management (ucretsiz ama vendor modulu, OCA degil), knowledge_kvs (wiki, dosya kutuphanesi degil + ucretli OPL).
- Politika: temiz-kal geregi canli 3rd-party kod repoya girmez; once `docs/thirdparty.md` proseduru (bos dal/lisans/depends taramasi + pin). Degerlendirme tiketi acilmadi (kullanici karari bekler).
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

- Sonuc (yayinlandi, main 386094f, `matiamobility_qc` 19.0.1.3.196): tamir karari YALNIZCA tamir isi acar; iade transferi iade kararinda acilir. Yayinda 2 ek bosluk kapandi: (1) tamir-pass sonrasi `action_approve_concession` "karar zaten kaydedildi" diye reddediyordu (re-decide stamp'i sildigi icin NCR onaysiz kaliyordu) -> karar sonrasi onaylayan bossa yonetici onaylayabilir (+`ncr_concession_approve` dar faz muafiyeti, yalniz `concession_approved_by`); bagimsizlik kapanista aynen denetlenir. (2) CI test depesinde internal operation type yoktu -> fixture ensure ediyor. CI yesil; staging otomatik `-u`, prod Apps Upgrade manuel.

- Kural kaldirildi (kullanici, onayli): taviz onaylayan ≠ karar veren (bagimsizlik) sarti YOK; ekip kucuk, ikinci imza akisi kilitliyordu. Kalan sartlar: onaylayan NCR Manager/sysadmin olmali, gerekce + musteri/mevzuat teyidi zorunlu, karar/kapanis kapilari aynen. `matiamobility_qc` 19.0.1.3.197. (Not: ayni desendeki "inceleme plani revizyonu: gozden geciren ≠ hazirlayan" kurali `qc_plan.py`'de DURUYOR - ayri onay gerekir.)

## Bolme sihirbazi satir kimligi kaydederken kayboluyordu (2026-11-21, kodlandi - CI bekleniyor)

- Ariza (kullanici, staging, WHTR/NCR/26-00080): "Bol ve Kararlastir" tiklaninca eksik dagitim uyarisi cikiyor, OK sonrasi satirlarda urun adi / lot / parti miktari bosaliyordu.
- Kok neden (staging psql kanitli): kaydedilen `matiamobility_ncr_split_wizard_line` satirlarinda `source_line_id` NULL (wizard 33-37 satirlarinin hepsi bos). `product_id`/`lot_id`/`line_qty` bu alana related (store yok) -> kaydedilen satir kimligini yitiriyor, geri okuma bos donuyor. Tarayici `column_invisible` tasiyiciyi kayitta geri gondermiyor; deger yalniz onchange anindaki bellekte kaliyordu. (Onceki tasarim bolmeyi kurtariyordu: confirm bos source'u pozisyonel atiyor, yani bolme calisiyor ama gosterim kayboluyordu.)
- Duzeltme (`matiamobility_qc` 19.0.1.3.197 -> 1.3.198, 4 dosya): `NcrSplitWizard.create` (`@api.model_create_multi`) ve `write` sonrasi `_link_row_sources()` - YALNIZ bos `source_line_id` parent satiriyla sabit 1:1 sirayla baglanir; acik/yabanci source korunur (confirm guard'i reddetmeye devam eder), satir sayisi uyusmazsa dokunulmaz. View'da sadece yorum guncellendi (kullanici metni YOK -> `tr.po` degismedi).
- Test: `test_split_wizard_rows_keep_their_batch_when_saved` (2 lotlu parti, tarayici gibi source'suz save -> product/lot/line_qty dogru sirada) + `test_split_wizard_blocked_confirm_keeps_row_identity` (eksik dagitim UserError + satir kimligi korunur).
- Kapi: py_compile + XML parse OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Sema degisikligi YOK (yalniz Python davranisi) ama staging'in kodu almasi icin bump verildi -> push sonrasi staging otomatik `-u`. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Karar sonrasi siddet / tedarikci blogu duzeltilebilir (2026-11-21, kodlandi - CI bekleniyor)

- Ariza (kullanici, admin, staging, WHTR/NCR/26-00080): NCR `decided` (split) durumda `supplier_related = no` ve `vendor_id` bos kalmisti; uc alan karar sonrasi kilitli oldugu icin duzeltilemedi, bolme sihirbazi da "Tedarikci secilmedi" uyarisi verdi.
- Tespit: admin zaten manager sayiliyor (`_is_ncr_manager_or_admin` + `x_is_ncr_manager`); alanlar `submitted`'da manager'a acikti, `decided`'da kilitliydi (`_PHASE1_FIELDS`). Yani sorun rol degil, faz kilidiydi.
- Duzeltme (`matiamobility_qc` 19.0.1.3.198 -> 1.3.199, 5 dosya): (1) `_MANAGER_FIX_FIELDS = {severity, supplier_related, vendor_id}` sabiti; `_check_phase_lock` decided kolunda manager/admin icin bu UCLU acilir (baska aciklama alani acilmaz, `_check_supplier_vendor` tutarliligi her yazimda aynen denetler); closed/cancelled `write()` icinde tam kilitli kalir. (2) View: uc alanin `readonly` kosulu `state in ('closed','cancelled') or (state != 'draft' and not x_is_ncr_manager)` — raportor kurali degismedi. (3) Bolme sihirbazi Tedarikci alani `required="x_has_vendor_return"` (iade dagitimi varken zorunlu görünür; sunucu guard'i son soz).
- Test: `test_manager_can_fix_supplier_block_after_decision` (decided'da uclu yazilir, uclu disi alan hala "locked after submitting").
- Kapi: py_compile + XML parse OK, `lint_i18n --strict` 0/0 (yeni kullanici metni YOK -> `tr.po` degismedi), `check_manifest_bump` temiz. Stored alan YOK; view/kod degistigi icin bump verildi -> staging otomatik `-u`. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Not (kapsam disi, bilerek): `picking_id`/`receipt_picking_id` decided'da kapali kaldi; tamir kararinin actigi belgelerin tedarikcisi sonradan degistirilirse belge eski tedarikciyi gostermeye devam eder (legacy fis-iade akisi).

## Kaynak transfer karar sonrasi da baglanabilir (2026-11-21, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): "Kaynak Transfer" alani da Tedarikci Baglantili gibi aktif olmali; iade karari verildiginde secilebilmeli (manuel NCR acilisinda unutulabiliyor).
- Duzeltme (`matiamobility_qc` 19.0.1.3.199 -> 1.3.200, 4 dosya): `_MANAGER_FIX_FIELDS` setine `picking_id` eklendi (manager/admin, submitted + decided; closed/cancelled kilitli); view `picking_id` readonly kosulu `state in ('closed','cancelled') or source_type != 'standalone' or (state != 'draft' and not x_is_ncr_manager)` — `source_type` sarti durur (uretim/kontrol kaynakli NCR'da alan iz olarak salt-okunur). Iade akisini de besliyor: `_effective_return_receipt` kaynak transferi done incoming ise onu kullanir, yoksa `receipt_picking_id`ye duser. UI onchange'i (`_onchange_picking_id`) secimde bos vendor/supplier cevabini doldurmaya devam eder.
- Test: `test_manager_can_link_source_transfer_after_decision` (decided'da picking yazilir + `_effective_return_receipt` o transferi doner).
- Kapi: py_compile + XML parse OK, `lint_i18n --strict` 0/0 (yeni kullanici metni YOK -> `tr.po` degismedi), `check_manifest_bump` temiz. Stored alan YOK; view/kod degisti -> bump 1.3.200 (staging otomatik `-u`). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

- Duzeltme notu: bir onceki girdideki 'picking_id/`receipt_picking_id` decided'da kapali' cumlesinin picking_id kismi bu girdiyle GECERSIZ; `receipt_picking_id` hala yalniz submitted'da duzeltilebilir.

## Kullanicilar ekrani: metin yerine checkbox (2026-11-21, kodlandi - CI bekleniyor)

- Is (kullanici, onayli, ekran goruntulu): NCR > Ayarlar > Kullanicilar listesinde "Raportorluk Ver / Yoneticilik Ver" metin linkleri gereksiz; hak checkbox ile verilip alinsin, kullaniciya tiklayinca ayri bir form sayfasi ACILMASIN.
- Kok neden (canli `fields_get` kanitli): `x_ncr_reporter`/`x_ncr_manager` compute alanlari INVERSE'siz tanimliydi; Odoo compute var + inverse yok ise alani `readonly: true` bildiriyor -> kutular tiklanamiyordu (gorunuyor ama pasif). Alanlar salt-okunur oldugu icin islevi metin butonlari tasiyordu.
- Duzeltme (`matiamobility_qc` 19.0.1.3.200 -> 1.3.201, 6 dosya): (1) iki alana `inverse` eklendi (kutu tiklanabilir; tick = ilgili `action_grant_*`, clear = `action_revoke_*`; sartlar ayni metotlarda durur); (2) `ResUsersQc.write`: YALNIZ iki anahtardan olusan yazim sudo ile yazilir - NCR Manager `res.users` uzerinde BILEREK salt-okunur (gercek write sifre/grup acardi), aksi halde kutu AccessError verirdi; inverse guard'i cagiranin kendi hakkiyla kosar, karisik/yabanci payload standart ACL'e duser; (3) liste: 4 metin buton kaldirildi, kutular `readonly="not x_ncr_can_manage_*"` (+ raportor kutusu yonetici satirinda kilitli) ile yalniz yetkiliye acik, 2 teknik tasiyici alan `column_invisible="1"`; (4) `view_qc_user_form` kaydi ve aksiyondaki `form` modu kaldirildi (`view_mode=list`) - satira tiklayinca sayfa acilmaz; (5) `tr.po`: 2 help metni guncellendi, 6 stale kayit (4 buton + "User" + form paragrafi) dustu.
- Test: YENI `tests/test_qc_users.py` (4 test): raportor tick/clear grup ekler-kaldirir; yonetici tick manager ekler, clear reporter'a dusurur; manager-only cagiran yonetici kutusunu ACAMAZ (UserError) ama raportor kutusunu acabilir; `name` gibi diger alanlar hala AccessError.
- Kapi: py_compile + XML parse OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz. Sema degisikligi YOK (2 yeni compute alan, store yok) ama view/kod degisti -> bump 1.3.201 (staging otomatik `-u`). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging otomatik `-u` sonrasi kutularin tiklanabilir oldugu (admin: iki kutu; manager-only: yalniz raportor kutusu, yonetici kutusu pasif) + satira tiklayinca sayfa acilmadigi + TR/EN etiketler teyidi; sonra prod Apps Upgrade (ayri onayli).

- Yayin (2026-11-21): kardes oturumun kaynak-transfer duzeltmesiyle birlikte `main`e alindi (`e243bed`); manifest 1.3.201 -> 1.3.202 (onlarin duzeltmesi ikinci artisi yapti). Staging otomatik `-u` TAMAM ve salt-okunur psql ile dogrulandi: `latest_version=19.0.1.3.202`, `view_qc_user_list` arch'inda buton yok + `readonly`/`column_invisible` tasiyicilar var (TR cevirisi de yerinde), `action_qc_users.view_mode = list`, `res.users.qc.settings.form` kaydi yok, `fields_get` iki kutuyu `readonly: false` bildiriyor. Prod'a DOKUNULMADI: kod geldi ama view/data degistigi icin prod'da Apps > matiamobility_qc > Upgrade gerekiyor (prod `latest_version` hala 1.3.176).



- Ek duzeltme (ayni girdi): kaynak baglanti guard'i (`write`, `source_type/picking_id/production_id` blogu) `picking_id`i yalniz draft ve submitted'da serbest birakiyordu; decided eklendi (manager/admin). Aksi halde faz kilidi acik olsa da yazim "The source is set automatically ..." ile reddediliyordu (CI testi yakaladi).

## NCR Turkce ceviri boslugu: 2 yardim metni Ingilizce kalmisti (2026-11-21, kodlandi - CI bekleniyor)

- Sikayet (kullanici, onayli): NCR sayfalarinda bazi yerler Turkceye cevrilmemisti. Olcum (bu oturum, tam-tarama): lint_i18n --strict 0/0 diyordu ama kaynaklar tr.po ile birebir (exact) karsilastirilinca 952 kaynaktan 2'si eslesmedi; ikisi de lint on-ek eslesmesiyle VAR gorunup gizlenmisti (yanlis-negatif). (1) NCR formu available_product_ids help: kaynakta yeni cumle (The batch product can only be picked from here.) iken po'da eski kisa cumle duruyordu; (2) tamir tuketim sihirbazi available_qty help: kaynakta kisa cumle (... in total.) iken po'da ayni occurrence ile uzun cumle duruyordu (uzun cumle rework satirina ait). Ikisi de tooltip olarak Ingilizce gorunuyordu.
- Duzeltme (matiamobility_qc 19.0.1.3.202 -> 1.3.203, SADECE i18n/tr.po + manifest): (1) ncr available_product_ids help msgid guncel kaynaga cekildi, TR karsiligi eklendi (Parti urunu yalnizca buradan secilebilir.); (2) uzun tuketim help yalniz rework_line occurrence'inda kaldi, sihirbaz icin YENI kisa msgid acildi (TR son cumlesiz). Tum kayitlarda module + occurrence var (HOT i18n deseni). Diger 950 kaynak + tum data-kayit adlari (containment/requirement) + wizard/report basliklari po'da birebir dogrulandi (teknik nameler - view id, target=new, stage kodlari - bilerek cevirisiz).
- Kapi: lint_i18n --strict 0/0, exact-eslesme 0 eksik, py_compile OK, XML 28/28 OK, check_manifest_bump temiz. Stored alan YOK (pencere riski yok) ama po degistigi icin -u matiamobility_qc SART (staging otomatik). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Ders: lint on-ek eslesmesi kor gorur; supheli durumda exact-karsilastirma sart. Kaynak help degisince po'daki eski msgid orphan kalir, lint susar, ekranda Ingilizce gorunur. Ayrica PowerShell cift-tirnakta backtick kacistir (a=bell, n=newline): docs/discovery girisi shell Add-Content ile yazilmayacak, edit/write kullanilacak.
- Siradaki (kullanicida): push sonrasi staging otomatik -u -> TR dilinde NCR formunda Urun giris yardimi + tamir tuketim sihirbazinda Eldeki yardiminin Turkce gorunumu teyidi, sonra prod Apps Upgrade (ayri onayli).

## Split notu 4 cocugu 1 sayiyordu: girinti hatasi (2026-11-21, kodlandi - CI bekleniyor)

- Ariza (kullanici, staging): WHTR/NCR/26-00080 4 NCR'ye bolundu ama Karar Gerekcesi'nde "1 alt NCR'ye bolundu: WHTR/NCR/26-00080-4" yaziyordu.
- Olcum (staging, salt-okunur psql, DB `test-matia`): parent 348 `decided`/split, 4 cocuk mevcut (-1 return_stock 1.0, -2 scrap 1.0, -3 vendor_return 2.0, -4 rework 1.0; toplam 5.0 = parent parti, dagilim dogru). Bolme dogru calismis, YALNIZ not yanlis.
- Kok neden (kod, girinti): `action_confirm_split` icinde `child_names.append(child.name)` icteki `for code` dongusunun degil distaki `for product_id` dongusunun govdesindeydi (12-space, distaki govde seviyesi). Tek urunlu parent'ta dis dongu 1 kez doner, ic dongu 4 kez cocuk acar ama liste sadece SON cocugu alir -> count=1, names=son cocuk. Cok-urunlu parent'ta da urun basina 1 isim duserdi (ayni delik).
- Duzeltme (SADECE `wizards/ncr_split_wizard.py` + test, bump YOK): append 16-space'e alindi (ic dongu govdesi, `child = ncr_model.create(` ile ayni seviye). Yeni test `test_split_note_lists_every_child` (5.0 parti scrap 2.0 + rework 3.0 -> 2 cocuk, notta "Split into 2" + iki isim de var).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok); saf-Python degisikligi icin `-u` gerekmez, servis restart yeter (bump verilmedi). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI. Staging 348 notu bilerek duzeltilmedi (kullanici: bug duzelsin yeter, tarihsel kayit kalsin).

## NCR Turkce bosluklar: po tamamdi, DB bayatti (2026-11-21, kismi yayinda - overwrite onay bekliyor)

- Sikayet (kullanici, staging + ekran goruntulu, onayli): (1) Ayir sekmesindeki "Record how the suspect quantity is isolated..." cumlesi Ingilizce; (2) Record Decision popup'u kismen Ingilizce (baslik, alan etiketleri, placeholder'lar, secim degeri, Discard).
- Hata itirafi (metodoloji): ilk arastirmada kod->po eslesmesi yapip "po tamam" dedim; CANLI DB'deki derlenmis cevirileri (`arch_db->lang`, alan JSONB) hic kontrol etmemistim. Po %100 iken DB bayat kalabiliyormus. Yeni kapi: `scripts/check_tr_db_coverage.py` (staging salt-okunur, po vs DB caprazi).
- Olcum (DB-kanitli, staging): (1) po msgid VAR ama kayda baglayan `#:` occurrence YOK (decide wizard alanlari + secim degerleri + 2 aksiyon adi + placeholder'larin cogu) -> Odoo kayit-bazinda eslestigi icin hic yuklenmemis; lint yakalayamaz (msgid-bakar). Ornek: "Accept Under Concession" po'da vardi ama wizard `decision` secim kaydina occurrence yoktu. (2) keep-existing tuzagi: 1.3.162'de degisen Ayir paragrafi icin tr dugum eski Ingilizce olarak kalmis; pozisyonel eslesme po Turkcesini ezer, normal `-u` asla duzeltmez (kod-kanitli: `fields_textual.py` write + `translate.py` save keep dali).
- Duzeltme, faz 1 (`matiamobility_qc` 19.0.1.3.203 -> 1.3.204, SADECE `tr.po` + manifest, `qc-i18n-coverage`): 124 occurrence satiri eklendi, 0 yeni msgid (Turkceler mevcuttu). Kapi: `lint_i18n --strict` 0/0 + occurrence-generator 0 eksik + CI yesil -> main merge+push.
- Dogrulama (staging, `-u` sonrasi DB): aksiyon adlari 2->0, secimler 29->5 (kalan 5 `mail.activity.mixin` cekirdek sorumlulugu), alan etiketleri decide wizard dahil Turkceye dondu (kullanicinin ekran goruntusundeki etiketler + baslik cozuldu). KALAN: 39 view dugumu + 9 alan yardimi (hepsi PO-OK, keep-existing sinifi) + Ayir paragrafi.
- Siradaki (ayri onayli): staging'de `odoo-bin -u matiamobility_qc --i18n-overwrite` + servis restart (yedekli) -> DB re-audit sifirlanmali; sonra prod Apps Upgrade + ayni overwrite + dogrulama. Kullanici overwrite'i "bekle" dedi; staging'de etiket/aksiyon/secimlerin Turkce gorundugu teyidi istendi.
- Surec notu: kirli worktree'de kardes oturumun uncommitted sadelestirmesi vardi; bu is TEMIZ worktree'de yapildi (`wt-qc-i18n`, `qc-i18n-coverage`), onlarin dosyasina dokunulmadi. Sibling `qc-receipt-same-field` de 1.3.204 istemisti; once davran merge edildi, onlar rebase edecek (ayni numara cakismamasi icin sira onlarda).
## Kullanicilar kutulari tiklanmiyordu: `ncr_user_toggle` (2026-11-21, kodlandi - CI bekleniyor)

- Ariza (kullanici, staging, 1.3.202): NCR > Ayarlar > Kullanicilar listesinde iki kutu da pasif gorunuyor, tiklayinca hicbir sey olmuyor.
- Kok neden (cekirdek kaynak kanitli, `addons/web/.../list/list_renderer.js`): duz `<field type="boolean">` yalnizca DUZENLENEBILIR listede tiklanir; tiklayinca `enterEditMode` + `record.update` calisir. Bizim liste bilerek duzenlenemez (kullanici kaydi yazimi NCR Manager'a kapali); readonly listede hucre `isInlineEditable=false` dalina duser, boolean dali hic kosmaz -> kutu inert. (Onceki turda eklenen `inverse` alanın metadata'sini `readonly:false` yapti ama bu yalniz gorsel; tiklamayi acmiyor.)
- Duzeltme (`matiamobility_qc` 19.0.1.3.204 -> 1.3.206, 4 dosya): YENI `static/src/js/ncr_user_toggle.js` — cekirdek `BooleanField`'den turetilen widget, gorunum AYNI kare checkbox, tek fark `onChange` -> `record.update({...}, {save: true})` (cekirdek `BooleanToggleField` deseninin birebir ayni). Liste iki alanda `widget="ncr_user_toggle"` kullanir; `readonly` ifadeleri (`not x_ncr_can_manage_*`, yonetici satirinda raportor kilidi) aynen durur. Stored alan YOK; yazim yolu degismedi (`ResUsersQc.write` + guard'li aksiyonlar).
- Kapi: `node --check` (ESM) OK, XML parse OK, `lint_i18n --strict` 0/0 (yeni kullanici metni YOK), `check_manifest_bump` temiz. JS CI'da kosmaz -> staging `-u` sonrasi kullanicinin tiklama teyidi gerekir. Bump 1.3.206 (kardes `qc-receipt-src` 1.3.205'i istiyor; numara cakismasin diye 206 alindi). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- DUZELTME (kullanici, ayni gun, 2. tur): widget'li surum (1.3.206, staging) de tiklanmadi; musteri ipucu -> "Bildirim Kurallari ekranindaki kutular calisiyor, kodlamayi karsilastir". Karsilastirma: `view_ncr_notify_rule_list` `editable="bottom"` + duz boolean; bizimki duzenlenemez listeydi. Cozum (1.3.208 -> 1.3.209, SADECE view + model docstring + test + manifest): (1) `editable="bottom"` + `no_open="1"`, `name`/`login` `readonly="1"`, iki kutu duz `boolean` (calisan ekranla birebir ayni yol; hucresel `readonly` ifadeleri ve `column_invisible` tasiyicilar KALDIRILDI - tiklama yolunu kapatma riski sifirlandi); (2) `static/src/js/ncr_user_toggle.js` SILINDI (artik gereksiz); (3) yetki kapilari DEGISMEDI: `ResUsersQc.write` tek-anahtar yazimi guard'li `action_grant/revoke_*` metotlarina yonlendirir, manager-only yonetici kutusuna basarsa net UserError alir, diger kullanici alanlari yine AccessError. `x_ncr_can_manage_*` yardimcilari API icin duruyor (view kullanmiyor).
- Kapi (2. tur): XML parse OK, py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. JS dosyasi silindigi icin asset derdi yok; davranis artik Bildirim Kurallari ekraniyla ayni sinifta. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.


## Taviz onayi kaldirildi: karari kaydeden onaylayan kisidir (2026-11-21, kodlandi - CI bekleniyor)

- Is (kullanici, onayli, ekran goruntulu): `Tavizi Onaylayan` + `Musteri / Mevzuat Onayi Alindi` alanlari kalksin; karari kaydeden yonetici zaten onaylayan kisidir, ikinci imza/kutucuk gerekmiyor.
- Kapsam (`matiamobility_qc` 19.0.1.3.206 -> 1.3.207, 16 dosya): (1) `matiamobility_ncr.concession_approved_by` + `customer_regulatory_ok` stored alanlar SILINDI (sema -> bump sart; eski kolonlar DB'de orphan kalir, zararsiz); (2) `action_approve_concession` metodu + NCR formundaki `Tavizi Onayla` butonu + `ncr_concession_approve` context'i SILINDI; (3) taviz kapisi (`_check_concession` + `_check_concession_write` + redecide return_stock dali + JS `ncr_gate.js` decide/close dallari) YALNIZ `concession_justification` ister (imza `val_id` parametresiyle birlikte dustu); (4) `Record Concession` wizard'i yasar (gerekce yazar + Conditional Pass kurar); decide/redecide/verify wizard'larindaki ilgili alanlar + 3 form gorunumundeki satirlar + raporun 2 satiri kalkti; (5) decide/verify/concession banner metinleri yeni akisa gore guncellendi (once-kaydet-sonra-onayla dili kalkti); (6) `tr.po`: 9 stale msgid dustu (2 alan + yardimlari, buton, 5 onay mesaji, musteri kutusu), 1 yeni msgid (`record the concession`), 3 banner guncellendi (EN+TR).
- Davranis: return_stock karar + gerekce ile kapanir (onaysiz); gerekcesiz kapanmaz. Conditional Pass gerekce ile kapanir. Karari kaydeden = onaylayan (`decider_id` zaten damgali). Eski onayli kayitlar aynen kapanir (gerekce duruyor).
- Test: `test_reporter_cannot_approve_concession` -> `test_return_stock_needs_only_justification` (gerekcesiz gate BLOK + gerekceli gate gecer; gate-seviyesi tutuldu cunku karar belgeleri CI deposundaki ic operasyon tipine takiliyordu); sysadmin testi gerekce-tekile indi; concession/redecide testlerinden onay adimi + assertion dustu.
- Kapi: py_compile + XML 6/6 + node --check + `lint_i18n --strict` 0/0 + `check_manifest_bump` temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Rebase notu (2 tur): araya `bb831d1` (kardes i18n coverage, .204) ve `3f26fa2` (kutu tiklama duzeltmesi, .206) girdigi icin bump .207'ye tasindi; `tr.po` + discovery conflict'leri cozuldu (wizard occurrence ekleyen taraf dustu, alanlar silindigi icin; discovery'de iki girdi de duruyor); CI yesili sonrasi merge.
- CI notu: ilk push kirmiziydi (`test_return_stock_needs_only_justification` -> `No internal operation type in warehouse`; karar belgeleri sentetik CI deposunda ic tip bulamadi) -> test gate-seviyesine cekildi, yesil alindi; rebase sonrasi son push CI'si bekleniyor.
- Siradaki: `qc-no-concession-approval` push + `wait_ci` yesili -> `main` merge+push (ayri onayli) -> staging otomatik `-u` sonrasi return_stock NCR'de buton/alan yoklugu + gerekceli kapanis teyidi (TR/EN), sonra prod Apps Upgrade (ayri onayli).

## Karar fisi kaynak transferle ayni: wizard tekrar sormayacak (2026-11-21, kodlandi - CI bekleniyor)

- Ariza (kullanici, onayli): staging `WHTR/NCR/26-00080-3` Kaynak Transfer `WHTR/IN/26-00198` seciliyken karar wizard'i `Tedarikci Iade Fisi` alanini bos gosterip tekrar soruyordu; ayni alan olmali.
- Kok neden (kod): `_effective_return_receipt()` kaynagi done-incoming ise kaynak sayiyordu; ama decide/redecide `default_get` yalniz `parent.receipt_picking_id` kopyaliyordu, kaynak done-incoming olsa bile wizard bos aciliyordu. Ayrica gate bos `receipt_picking_id` vals'ini direkt fail veriyordu (CI yakaladi, ayni is icinde duzeltildi).
- Duzeltme (`matiamobility_qc` 19.0.1.3.207 -> 1.3.208, SADECE 5 dosya + plan): decide + redecide `default_get` artik `_effective_return_receipt()` ile acar (kaynak yeterliyse ayni fis gorunur); `_decide_vals` / redecide confirm kaynagin aynisini `False` normalize eder (kaynak sayar, DB'de cift bag yok); gate bos receipt'te kaynagi done-incoming ise kaynagi sayar; help metni degismedi (i18n churn yok). Yeni test `test_decide_wizard_prefills_source_receipt` (done-incoming kaynakli NCR'da wizard kaynagi gosterir, submit gecer, NCR receipt bos kalir, effective kaynagi doner).
- Kapi: py_compile OK, XML 28/28 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama kod degisikligi icin `-u matiamobility_qc` SART (staging otomatik, bump verildi). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: dal push + `wait_ci` yesili -> `main` merge+push -> staging otomatik `-u` sonrasi 26-00080-3'te karar wizard'inin fis alaninda `WHTR/IN/26-00198` gorunumu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Turkce bosluklar kapandi: overwrite + `&amp;` kurali (2026-11-21, yayinda - prod sirasi)

- Ariza (kullanici, staging + ekran goruntulu, onayli): Ayir sekmesindeki Ingilizce cumle + Record Decision popup'undaki Ingilizce alanlar (baslik, etiket, placeholder, secim degeri, Discard).
- Kok nedenler (DB-kanitli, 2 katman): (1) po'da msgid vardi ama kayda baglayan `#:` occurrence yoktu (decide wizard alan/secim/aksiyon kayitlari; lint msgid-bakar, yakalayamaz); (2) keep-existing tuzagi: degisen metnin tr dugumu eski degerle kilitli kalir, normal `-u` po'yu ezemez (pozisyonel eslesme); Ayir paragrafinda ek olarak DB dugum eski Ingilizceydi.
- Cozum, faz 1 (`matiamobility_qc` 19.0.1.3.203 -> 1.3.204, SADECE `tr.po` + manifest): 124 occurrence satiri eklendi (0 yeni msgid); staging `-u` sonrasi aksiyon adlari 2->0, secimler 29->5 (kalan 5 `mail.activity.mixin` cekirdek), alan etiketleri Turkceye dondu (kullanicinin ekran goruntusundeki kisim cozuldu).
- Cozum, faz 2 (`matiamobility_qc` 19.0.1.3.208 -> 1.3.209, po + lint): view-terim msgid'lerinde `&` -> `&amp;` (8 kayit; cekirdek konvansiyonu: DB terimi `&amp;` formda tutar, `get_trans_terms` cozumlemez; ornek core `Terms &amp; Conditions`). Karisik kayit (`Work Performed & Result`: alan + 2 view) ikiye bolundu (alan plain, view `&amp;`). `lint_i18n.py` normalize'a `&amp;`->`&` eslemesi eklendi (0/0 korunur). 6 alan yardimi occurrence'u eklendi (DB'de tr YOK, po'da vardi).
- Cozum, faz 3 (staging, onayli canli is): once `backup_tr_qc_20261120` (1223 satir); sonra `odoo-bin -u matiamobility_qc --i18n-overwrite --stop-after-init` + servis restart. Dogrulama (DB + render): Ayir cumlesi Turkce, karar wizard'i butunyle Turkce (banner/placeholder/secim/Discard->Vazgec), rapor basliklari Turkce (render testiyle kanitli: `Değerlendirme & Karar`, `Kapanış & İzlenebilirlik`). `check_tr_db_coverage.py` 47->1 actionable (kalan 1: stale "Users" po girdisi; ekranda dogru metin "Kullanıcı Ara" var, temizlik ayri commitlik).
- Yanlis alarm dersi: substring-eslesme `Users` (Search Users icinde gecer) + `Can be done by` (XML yorumunda gecer) + rapor basliklarini once "ceviri calismiyor" sandirdi; `check_tr_db_coverage.py` yorum-satiri eleme + `&amp;` varyanti eklendi. Po'da olup DB'de karsiligi olmayan msgid = stale/orphan (zararsiz); DB'de olup po'da olmayan = gercek eksik.
- Surec notu: kirli worktree'deki kardes sadelestirmesine dokunulmadi; tum is TEMIZ worktree'de (`wt-qc-i18n`). Kullanici overwrite'i once "bekle" dedi, sonra "devamet" ile onayladi; prod icin AYRI onay sart (prod Apps Upgrade tek basina YETMEZ - ayni overwrite gerekir).
- Siradaki (ayri onayli): prod Apps Upgrade + prod `--i18n-overwrite` + dogrulama (DB taramasi + karar popup/ayir sekmesi/rapor teyidi TR).

## QC derin inceleme otonom tur (2026-11-21, 00-07 tamam - 3 merge karari bekliyor)

- Is (kullanici, onayli, otonom): kalite modulu bastan sona detayli inceleme (olu kod, optimizasyon, performans, UI, ceviri + guvenlik/dogruluk/yapi/test-belge). 8 bilet (00-07 + takip 08); orchestrator + 7 worker oturumu, dal+CI, staging -u YOK, prod write YOK.
- Sonuc: KOD change 2 adet (01: 1 satir olu import; 06: tr.po +71 occurrence + bump 209->210), ikisi de CI yesil + review temiz. ANALIZ 5 bilet (00/02/03/04/05 saf rapor, commit yok). BELGE 07 (md/dot/png senkronu, 16 sapma kapandi).
- Olcu: ncr.py 5337 satir/93 metot, ncr_rework 1593/34; exact-match 236/236, occ boslugu 0; lint 0/0; testler parse OK (49+6+12). Kod tabani siki cikti - guvenli subset bilerek minik tutuldu, zorlamak kural ihlali olurdu.
- Takip 08 (todo, onay bekler): 03 P3x2 + 04 F1-F6 + 05 D1-D5 + JS isTextBlank Html-parity - davranis degisikligi oldugu icin ayri bilet.
- Kapi: 01 CI yesil (44877601275), 06 CI yesil (44878867644, review bloklayicisiz), 07 CI kosuyor. Stok hareketi YOK, 15e yazma YOK, proda DOKUNULMADI (merge yok).
- Siradaki (kullanicida): 01 + 06 + 07 merge karari (tek tek veya toplu) -> staging otomatik -u (bump 06+07) + basili PDF Turkce teyidi, sonra prod Upgrade (ayri onayli).

## QC derin inceleme merge (2026-11-21, main=1ad92a5 - staging teyidi + prod upgrade bekliyor)

- Merge (kullanici onayli): 01 (ea26ad0 fast-forward) + 06 (eb9220d merge-commit, --no-ff, force YOK) + 07 (1ad92a5 merge-commit). Hedef basi sabit 712467e idi, senkron gerekmedi. Kapilar her merge-SHAda tekrar yesil (lint 0/0, bump temiz, XML 28/28, node OK). Push main yapildi (webhook code-pull tetikler).
- CI: 3 dal yesil (44877601275, 44878867644, 44879231526); main CI kosuyordu (44889462563).
- Worktree'ler kaldirildi (dogrulandi); 3 dal korunuyor. 08 takip demeti todo (onay bekler).
- Siradaki: staging otomatik -u sonrasi basili PDF Turkce teyidi (TR/EN) + prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).

## QC 08 Tur 1 merge (2026-11-21, main=c86b486)

- Merge (kullanici onayli): 08-r1 fast-forward e94419e + polish c86b486 (test-only +23). Hedef basi sabit, senkron gerekmedi, force YOK. Kapilar merge-SHAda yesil; 2 dal CI yesil (44810233248 + 44910708789); review bloklayicisiz, duzeltme kabul edildi.
- Icerik: 2 yorum (iptal docstring + kural kabul-notu) + 3 yeni test (lot-filtresi negatif, ncr_part negatif, receipt-tazelik) + 2 hijyen (mapped hoist, dict tekrari). Manifest 210->211 (staging otomatik -u alir).
- Worktree'ler kaldirildi; dal korunuyor. Tur 2 (davranis: 1,2,3,10,11) ayri onay bekler.
- Siradaki: staging -u sonrasi yeni testlerin CI/staging teyidi + prod Apps Upgrade manuel.

## QC derin inceleme TAMAMLANDI (2026-11-21, main=0c3aa76)

- Tur 2 merge (kullanici onayli): 08-r2 fast-forward 9f86a10 + c3ce484 + 0c3aa76. Kapilar merge-SHAda yesil; CI final yesil (44935486642); review 3 tur temiz. Push main yapildi.
- Tur 2 icerik: 5 davranis sertlestirmesi (parca-soy bagi, bitirme-aynasi actor-check, JS Html-parite, arama daraltma, depo-memo) + testler; yolda CI 2 gercek hata yakaladi (actor fixture, write-guard regresyonu) ikisi de kapatildi. Bump 212->213.
- Kapanis: 00-07 done + 08 (13/13) done. Tum worktree'ler kaldirildi; dallar korunuyor.
- Siradaki: staging otomatik -u sonrasi davranis teyitleri (ozellikle JS tiklama testi + yeni gate testleri) TR/EN + prod Apps Upgrade manuel.

## QC 09 merge (2026-11-21, main=1a5ac16) - inceleme TAMAMLANDI

- Merge (kullanici onayli): 09-harden fast-forward (7fad9f9 + 1a5ac16). Kapilar merge-SHAda yesil; CI final yesil (44951804591); review 4 tur temiz. Push main yapildi.
- Icerik: 9 gate/soya dayali sertlestirme + 8 test; CI 1 gercek hata yakaladi (test-yolu kusuru), kapatildi. Bump 213->215 (yeni msgid -u ister).
- Kapanis: 00-09 TUMU done (10 bilet). Tum worktree'ler kaldirildi; dallar korunuyor.
- Siradaki: staging otomatik -u sonrasi davranis teyitleri (QC gate soy-toplami + split akisi, TR/EN) + prod Apps Upgrade manuel.

## QC 10 merge: close-gate is-verdict invariant + N2/N3/N4 (2026-11-22, main=272ecbe)

- Kaynak: dis denetim tur-2 (09 sonrasi 4 kalinti: N1 orta + N2/N3/N4 dusuk). Kullanici onayi: 4 bulgu tek bilet (`qc-deep-10-closeverdict`).
- Merge (kullanici onayli, "ok"): fast-forward `1a5ac16..272ecbe`; taban hareket etmemisti, senkron/force yok. 4 commit (fd315af + b2e6acb + 065057b + 272ecbe), 5 dosya, review 8 tur bloklayicisiz, CI yesil (44958017778, 3m20s).
- Icerik (`matiamobility_qc` 19.0.1.3.215 -> 217): (1) N1 — `_check_state_requirements(closed)` rework dalinda close-gate invariant: cari turun HERHANGI done isi `verify_verdict=fail` ise pass/conditional kapanis BLOK (write-fallback + round-muafiyeti yollarini tek noktada kapatir); UI aynasi (`_close_checklist_rework_row`) ayni kurali gosterir; helper'lar `_current_round_failed_job` / `_current_round_open_jobs` gate + checklist tarafindan paylasilir. (2) N2 — `ncr_rework_round` muafiyeti YALNIZ tam 5-alan reset + `round==current+1`; anahtarsiz partial verdict write'i faz kilidine carpar (`write()` tam-sekil kontrolu savunma olarak durur). (3) N3 — lot'suz (untracked) batch'te kapanis belgesi segregate-lineage (`origin_returned_move_id == segregate_move_id`) veya `origin == NCR adi` sarti; lot'suz hurda da `origin == NCR adi` ister; docstring'ler kodla esitlendi. (4) N4 — "Draft execution docs" docstring'i confirmed/ready diline; `ncr_stock` memo'sunda `exists()` cache-key cozumunden SONRA.
- Test: `TestQcDeep10CloseVerdict` 7 test (forged-pass-on-failed-job blok + checklist blok, temiz tur kapanir, acik is blok, anahtarsiz partial round write reddi + legit +1 reset gecer, lot'suz yabanci move/scrap reddi + gercek re-stamp temiz, fail->redecide->round-2-pass->close round-trip). Round-trip testi all-rounds regresyonunu yakalar (round-1 fail satiri kapanis aninda DB'de kanitli).
- CI'nin yakaladigi 2 test-kurulumu hatasi (uretim kodu sucsuz): (a) open-jobs testi bulgu-eksikligine takildi (findings-first sira base'de de ayni); (b) duzeltmeden sonra iade-transfer dalina takildi — kanit: tracked-rework yolunda `_check_close_execution` (no-transfer) open-jobs'tan ONCE kosar ve rework transfer ACMAZ, yani "Finish the repair jobs" o yolda URETIMDE ulasilamaz; fixture stock-free'a cevrildi (uretim `action_close` ile ayni yol) ve yesil alindi. Dis model gate-sirasi teyidi birebir tuttu.
- Reddedilen/deferred: lot-mismatch sikilastirmasi (yanlis-lot + NCR-origin'i reddetmek) — davranis degisikligi, staging kaniti ister; kayda gecti, uygulanmadi.
- Kapi: py_compile + `lint_i18n --strict` 0/0 (yeni msgid YOK, tr.po degismedi) + `check_manifest_bump` SKIP'siz temiz (bump 217) + XML 28/28 + legacy 12/12; TransactionCase lokal kosulamaz (odoo modulu yok) — CI'da kosar. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging otomatik `-u` (217) sonrasi teyitler — failed-done isli NCR'de Close'un bloklandigi + temiz turun kapandigi, anahtarsiz partial round write'in reddi, lot'suz yabanci belge reddi (TR/EN); sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).

## QC derin inceleme kapanis: prod 217 + kalan isler + temizlik (2026-11-22)

- Prod Apps Upgrade (kullanici) sonrasi prod + staging `matiamobility_qc` = `19.0.1.3.217` (CloudPepper `list_installed_modules` ile teyitli; 7 matiamobility modulu iki ortamda birebir ayni).
- KALAN 1 (ayri onay, yapilmadi): prod TR ceviri `--i18n-overwrite`. Kanit (prod vs staging `arch_db->>tr_TR`): `view_ncr_form` tr_TR icinde hala Ingilizce "Record how the suspect quantity is isolated..." (staging'de Turkce), `report_ncr` tr_TR 2 sozcukte eski ("Cikan Parca"/"Kanitlar" vs guncel "Cikan Parcalar"/"Kanit"). Normal `-u` keep-existing tuzagi yuzunden bunu duzeltmez.
- KALAN 2 (draft, davranis - onay isterse): 10 numarali bilette REDDEDILEN lot-mismatch sikilastirmasi (yanlis-lot + NCR-origin reddi) staging kaniti ister; 08'deki F4 (sudo-fetch chatter/badge) kozmetik.
- Temizlik (2026-11-22): 38 merge'li yerel + 30 merge'li uzak dal silindi (`planning-19` haric - canli worktree); `wt-qc-i18n` + `wt-qc-docs` worktree kaldirildi; ana checkout `main` = `ef7fdae`; qc-deep 00-10 biletleri + kapanis girdileri main'e commit'lendi (`ef7fdae`, CI yesil 44964057056). Kalan (main disi, icerigi farkli, DOKUNULMADI): chore/oca-cleanup, infra/ci-gates, qc-ncr-rework-bom, qc-receipt-same-field, test/qc-ncr-lifecycle, work/ic-price-sync-1f1960f, work/ic-price-sync-r2; ayrica docs/ncr-tickets + chore/lint-report (icerigi main'de birebir ayni ama yapisal merge'siz -> `-d` silmiyor, `-D` guvenlik kurali geregi kullanilmadi).
- Stok hareketi YOK, 15'e yazma YOK, prod'a YAZMA YOK (yalniz salt-okunur psql/MCP okuma).

## Transfer/NCR/MO satirlarinda Drawing ikonu + PDF popup (2026-11-23, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): transfer emirlerinde urun adinin yaninda Drawing ikonu; tiklayinca urunun PDF'i popup acilsin; ref koduyla ayni adda PDF yoksa ikon gorunmesin. Kapsam sorusuna cevap: NCR/MO da dahil; popup tipi modal (product.document sayfasinda urune tiklayinca acilan popup ile ayni mantik); PDF kaynagi mevcut kural (`default_code.pdf`); varyantta satirin urunu.
- Cozum (3 modul, bump'li): `matiamobility_inventory` 19.0.1.2.9 -> 2.10: `stock.move` + YENI `stock_move_line.py`'da `has_product_pdf` (store=False, batch compute, mevcut `_pick_product_pdf` yeniden kullanilir) + `action_open_product_pdf` (modal `product.document` form, `target=new`); YENI `views/stock_pdf_views.xml` (picking formu `move_ids` listesi + `stock.move.line.list`, buton `invisible="not has_product_pdf"`, tasiyici `column_invisible`). `matiamobility_manufacturing` 19.0.1.2.70 -> 2.71: MO formu `move_raw_ids`/`move_byproduct_ids` ayni buton + `depends`'e `matiamobility_inventory` eklendi (alan yukleme sirasi garantisi, dongu yok). `matiamobility_qc` 19.0.1.3.217 -> 3.218: YENI `models/product_pdf.py` paylasimli secim kurali (inventory'e bagimlilik yok, bilerek kopya) + `ncr.line` / `ncr.rework` / `ncr.rework.line` alan+aksiyon + 4 view noktasi (NCR partiler, tamir isleri listesi+formu, tuketim satirlari).
- Kural tekrari: `default_code.pdf` exact, sonra case-insensitive tekil; kodsuzda tek PDF; yoksa ikon gizli, direkt cagrida UserError ("No drawing is attached to ..."). Ikon `fa-file-pdf-o` + `string="Drawing"` (metin kalir, ikon eksikse de islev korunur); TR "Çizim" (mevcut eslesme aynen).
- Kapi: py_compile OK, XML 4/4 OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/kod/registry icin bump verildi (staging otomatik `-u` tetiklesin). Test: 2 yeni dosya (inventory 3 test + QC 4 test, hepsi `new()` bazli + sudo dokuman, RPC guard dahil); CI'da kosacak. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi PDF'li/PDF'siz urunde ikon gorunumu + popup icerigi (dogru belge) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Drawing popup revizyonu: PDF'in kendisi + varyant crash duzeltmesi (2026-11-23, kodlandi - CI/push bekliyor)

- Sikayet (kullanici, staging, ekran goruntulu): ikon belge DUZENLEME formunu aciyordu (Kaydet/Vazgec'li); istenen PDF'in dogrudan popup'ta goruntulenmesiydi. Ayrica varyant sayfasinda (`product.product/1`) butonlar patliyordu: `product.product.action_open_product_pdf does not exist` (staging log kanitli).
- Kok neden (cekirdek-kanitli, staging): varyant formu (`product.product.form`) sablon formunu (`product.template.common.form`) miras alir — buton varyantta da render olur; alanlar `_inherits` ile delege olur ama metotlar olmaz. Ayni sebeple PDF History butonu da varyantta patlardi.
- Cozum: (1) YENI transient preview (`inventory: matiamobility.product.pdf.preview`, `qc: matiamobility.ncr.pdf.preview` — bagimsizlik icin ayri model, ayni desen): readonly form + `sanitize=False` Html icinde iframe (`/web/content/ir.attachment/<id>/datas?download=false`, NCR kanit deseniyle ayni); aksiyon preview kaydini acar, baslik dosya adidir; Kaydet/Vazgec yok. ACL: inventory `base.group_user` (1,0,1,0), qc reporter + sysadmin. (2) YENI `inventory/models/product_product.py`: iki aksiyon sablona delege (PDF + History).
- Degistirilmedi (cekirdek davranis): varyantta Documents sayaci 0 gorunur cunku belgeler sablona baglidir (olcum: variant 4 -> 0, template 4 -> 1; cekirdek sayim, bizim kod degil). Cizim varyantta Drawing ikonuyla acilir.
- Kapi: py_compile OK, XML 6/6 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (bump: inventory 2.10 -> 2.11, qc 3.218 -> 3.219; manufacturing degisiklik yok). Test guncellemeleri: preview modeli + viewer icerigi assertion (4+4 test CI'da kosacak). Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi varyant sayfasinda butonun patlamadigi + ikonun PDF'i dogrudan popup'ta actigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Drawing cercevesiz revizyon (v3 FINAL, 2026-11-23, kodlandi - CI/push bekliyor)

- Kullanicidan: belge formu degil PDF'in kendisi (v2 tamamdi); cerceve sikayeti -> sheet kaldirildi, iframe kenardan kenara (75vh), sadece ince baslik cubugu kaldi; tarayici goruntuleyici araclari (metin ekleme vb.) korunur — kullanici da bunu teyit etti ("bizimki daha iyi").
- Degerlendirildi, KULLANILMADI: cekirdek `useFileViewer` istemci aksiyonu (kanbandaki cercevesiz goruntuleyiciyle birebir olurdu); ozel JS (~50 satir) + lifecycle riski + cift-kayit tuzagi gereksiz goruldu, gecmis ret karariyla tutarli.
- Varyant crash: `product.product` formu sablon formunu miras alir, metotlar `_inherits` ile gelmez -> `product_product.py` iki delegasyon (staging log kanitli). Documents sayaci 0 varyantta cekirdek davranis (belgeler sablonda), degistirilmedi.
- Imza ekleme: iframe'e Odoo'dan arac eklenemez (tarayici goruntuleyici kara kutu); gerekiyorsa kayda `signature` widget'i ayri biletle (bu is degil).
- Kapi: py_compile OK, XML 6/6 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (bump: inventory 2.11 -> 2.12, qc 3.219 -> 3.220). Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi cercevesiz popup + varyant butonu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR cok-sirket kurali geri geldi: TR'de yalniz TR NCR'lar (2026-11-23, kodlandi - push bekliyor)

- Ariza (kullanici, prod, onayli): NCR'lar arasinda dolasirken `Administrator (id=2) doesn't have 'read' access to: Warehouse, SLC (stock.warehouse: 2, company=US)` + "Warehouse multi-company" kurali.
- Olcum (canli MCP, salt-okunur): depo 1 IST/WHTR (sirket 1 TR), depo 2 SLC/WHUS (sirket 2 US); depo kurali `[('company_id', 'in', company_ids)]` (False dali YOK, siki); `ir.rule`'da NCR/NCR-line icin kural SATIRI YOK (yalniz `QC Check: multi-company` yasiyor); son 10 NCR karisik (TR WHTR + US WHUS). Admin `company_ids=[2,1]` (ikisine de yetkili) ama tek sirket seciliyken US depo okumasi kurala carpar.
- Kok neden (tasarim): 1.3.143 (`935ccf4`) NCR + satir sirket kurallarini bilerek kaldirmisti (capraz-firma gorunurluk); dosya ici NOT "geri ekleme" diyordu. Ama NCR liste/formu `warehouse_id` (liste kolonu dahil) + sirket-kapsamli konum/transfer dogrudan okur; kuralsiz capraz gorunurluk standart sirket seceri bozar, tek-sirket baglamda karsi deponun `display_name`'i patlar.
- Duzeltme (kullanici onayli "kural geri gelsin", `matiamobility_qc` 19.0.1.3.220 -> 3.221, SADECE 3 dosya + discovery): `security/ncr_rules.xml`'e `rule_ncr_company` + `rule_ncr_line_company` global kurallari geri eklendi (eski domain aynen: `['|', ('company_id', '=', False), ('company_id', 'in', company_ids)]`; NCR `company_id` required oldugu icin False dali bos-kume, QC Check stiliyle tutarlilik icin korundu; guideline `multi_company.md` deseni). Tarihce NOT'u guncellendi (eski "ekleme" yasagi bu duzeltmeyle GECERSIZ). `migrations/19.0.1.3.143/pre-migrate.py` docstring'ine tarihce notu (calisan kod aynen; 143'u gormus DB'lerde satirlar silik, yeni XML upgrade'de yeniden yaratir). Rework/Rework-line'da kural HIC olmamisti (ilgili stored `company_id` var) — bu isin KAPSAMI DISI, Tamir Isleri menusunde ayni sinif ariza cikarsa ayri bilet.
- Kapi: XML parse OK, py_compile OK, `lint_i18n --strict` 0/0 (yeni kullanici metni YOK -> `tr.po` degismedi), `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama data/registry degisti -> bump verildi (staging otomatik `-u` tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi TR seciliyken listenin yalniz WHTR NCR gosterdigi + US secilince WHUS + ikisi secilince hepsi teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
## Formda submitted kalkti, decided ust basliga tasindi (2026-11-23, kodlandi - push bekliyor)

- Is (kullanici, onayli): NCR'i acan submit etmeden birakamadigi icin Reported By ile Submitted By hep ayni oluyordu; formdaki Submitted By / Submission Date gereksizdi.
- Duzeltme (`matiamobility_qc` 19.0.1.3.221 -> 3.222, SADECE `views/ncr_views.xml` + manifest + plan): Reporting grubundaki `submitted_by`/`submit_date` kalkti, ayni konuma `decider_id`/`decide_date` geldi (her durumda gorunur; karar verilene kadar bos durur, eski submitted davranisiyla ayni). 3. Decide sekmesindeki "Decision Record" separator + grubu kaldirildi (ust baslikla birebir ayni iki alani gosterip tekrar edecekti).
- Degismeyenler: model alanlari durur (`submitted_by`/`submit_date` damgasi `action_submit`'ta aynen yazilir, gecmis korunur), server guard/stamp mantigi aynen, rapor/liste/arama/pivot aynen (rapor basili belgede Submitted satirini gostermeye devam eder - form kapsami disi).
- Kapi: canli `fields_get` 6/6 mevcut (EN string'ler dogrulandi, yeni alan adi YOK); `lint_i18n --strict` 0/0 (yeni kullanici metni YOK -> `tr.po` degismedi); XML 29/29 OK; `check_manifest_bump` temiz (models/ degismedi, bump staging otomatik `-u` tetiklemek icin). Stored alan YOK (pencere riski yok). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi form ustunde Reported + Decided gorunumu + Submitted'in hicbir form konumunda yoklugu teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
## Detection Stage kaynaga gore otomatik seciliyor (2026-11-23, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): Detection Stage hep Warehouse geliyordu; kaynak neyse sahne o olmali: IN transfer -> Incoming Inspection, bitmemis MO (bilesen) -> In-Process, bitmis MO (mamul) -> Final Inspection, manuel -> Warehouse.
- Kapsam (`matiamobility_qc`, SADECE `wizards/ncr_create_wizard.py` + test + plan, saf-Python, schema YOK): YENI `_detection_stage_for` helper (production + to_close/done -> final, diger MO state -> in_process; picking + incoming -> incoming, outgoing/internal -> warehouse; standalone -> warehouse) + `action_confirm` create vals`ine `detected_at_location` eklendi (confirm-anindaki gercek tip/state ile). Alan draft`ta duzenlenebilir kalir (otomatik secim, kilit degil).
- Kapsam-disi (bilerek): QC-check girisleri ayni wizard`dan gectigi icin otomatik kapsanir; split cocuklari parent`tan kopyalamaya devam eder; tamir-takip NCR standalone + warehouse kalir; view/rapor degisikligi YOK.
- Kapi: canli `fields_get` ile selection anahtarlari dogrulandi (`incoming/in_process/final/warehouse/field`, kaynak `picking/production/standalone`); tip/state degerleri ayni dosyada zaten kullaniliyor (yeni API YOK); py_compile OK; `lint_i18n --strict` 0/0 (yeni kullanici metni YOK -> `tr.po` degismez); `check_manifest_bump` temiz (wizards/ schema degil -> bump YOK). Test: YENI `TestDetectionStageAuto` (esleme 6 dal + manuel default + IN-fis uctan-uca wizard); CI`da kosacak. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik pull + restart sonrasi 4 koldan NCR acilisinda Detection Stage teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
## Detection Stage tam matris: OUT/RES in-process, INT warehouse (2026-11-23, kodlandi - CI bekleniyor)

- Revizyon (kullanici, onayli): OUT + RES -> In-Process, INT -> Warehouse. Onceki commit (a55fa95) OUT/INT/RES`i toptan warehouse`a dusuruyordu; duzeltildi.
- Tuzak (canli olcum, 9 aktif tip): RES ("Resupply Subcontractor", WHTR/RES + WHUS yok - yalniz TR`de) ile INT ("Internal Transfers") ayni `code`u (`internal`) paylasir; `code` ile ayrilamaz. Ayirim `sequence_code` ile yapildi (IN/OUT/INT/RES/MO; repo emsali `putaway_check_wizard.py:427`).
- Tam matris (tum acilis yollari kapatildi): IN -> incoming; OUT/RES -> in_process; MO transferi (`mrp_operation`, uretimden cikmis mamul stoklaniyor) -> final (bitmis-MO mamuluyle ayni mal - benim hukum, itiraza acik); bitmemis MO -> in_process; bitmis MO -> final; menuden manuel -> warehouse (alan default`u); split cocugu -> parent mirasi (mevcut); tamir-takip parca NCR -> warehouse (mevcut). Butonlar: transfer (5 tip de ayni buton) + MO + QC check (hepsi ayni wizard`dan gecer) + menu New + programatik 3 yol (split/tamir/migration-tarihsel).
- Kapsam: `wizards/ncr_create_wizard.py` helper imzasi `picking_sequence_code` oldu + matris guncellendi; test esleme dallari guncellendi (OUT/RES/MO/INT/XXX). Saf-Python, schema YOK -> bump YOK. Kapi: py_compile + `lint_i18n --strict` 0/0 (yeni metin YOK) + `check_manifest_bump` temiz. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging restart sonrasi OUT/RES/INT transferlerden NCR acilis teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).
## QC check uretilemiyordu + tek-satir direkt form (2026-11-23, kodlandi - CI bekleniyor)

- Ariza (kullanici, staging): E1TRRN15 plani aktifken mal kabulde QC Checks butonu bos liste aciyor, ilerleme yok. Log kaniti: tiklamada `get_views` + `web_search_read` 200, traceback YOK -> sayfa saglikli, kayit sifir.
- Kok neden (kod, 2 katmanli): (1) menu icin yazilmis `view_qc_check_list_no_create` bir `xpath` eklentisi; Odoo eklentileri HER kullanimda uygulanir -> transfer butonunun listesi de Yeni`siz kaldi (`create="0"` global). (2) check formu da `create="0"` idi -> Yeni -> form -> kaydet yolu da kapaliydi. Sonuc: kontrol ekrandan HIC uretilemiyor, gate (bitmis+Gecti sarti) karsilanamaz, plansiz-degilse raportor Validate edemez (manager bypass notuyla gecer).
- Duzeltme (`matiamobility_qc` 19.0.1.3.222 -> 3.223): (1) no-create view kaydi SILINDI + menu aksiyonu `view_ids` birakip `context={'create': False}` aldi (Yeni yasagi menuye hapsoldu); form `create="0"` birakti. (2) YENI `migrations/19.0.1.3.223/post-migrate.py`: yetim view satirini `unlink` eder (XML silmek DB satirini dusurmez; bu migration OLMAZSA staging`de eklenti yasamaya devam eder, Yeni yine gelmez; idempotent). (3) `action_open_qc_checks`: tek planli birimde (urun, lot) bul-yoksa-yarat + direkt form (MO `action_open_qc_check` deseni; urun/lot/miktar/birim on-doldurulmus, miktar gerceklesen-yoksa-talep; ikinci tik ayni taslagi acar); cok birimde filtreli liste aynen (calisan Yeni ile). Birim tanimi gate ile birebir (sablon + aktif plan).
- Kapi: `fields_get` ile move/move.line alanlari dogrulandi (`product_uom_qty` move.line`da YOK -> move-merkezli hesap); py_compile + XML OK; `lint_i18n --strict` 0/0 (yeni metin YOK); `check_manifest_bump` temiz (migrations/ var -> bump SART). Test: YENI `TestQcCheckDirectForm` (tek -> form + snapshot + tekrar-kullanim; cok -> liste). CI`da kosacak. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Not: staging DB`ye bakilamadi (env`deki staging URL bayat, 404; guncel host icin parola denenmedi). Buton gorunurlugu aktif plan + sablon eslesmesini kanitlar. E1TRRN15 (prod olcumu) izlenebilir degil -> lotsuz kontrol.
- Siradaki: push -> CI yesili -> staging otomatik `-u` (migration + view) sonrasi tek satirli firste direkt form + cok satirlida Yeni`li liste + menude Yeni yoklugu teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
## Validate butonu QC bitmeden gizleniyor (2026-11-23, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): planli mal kabulde Validate butonu QC bitmeden gorunmesin; onaylanan miktar kadari validate edilsin. Ikinci kisim zaten gate`de kapali (`short` blogu: gerceklesen > kapsanan bloklanir; kismi-onayli kismi validate dogal gecer, kalan backorder`a kendi kontroluyle kalir) - kod YOK, davranis aynen.
- Duzeltme (`matiamobility_qc` 19.0.1.3.223 -> 3.224): YENI `stock.picking.x_qc_validate_blocked` (store yok; blocker var VE cagiran manager/admin degilse True) + iki cekirdek Validate butonuna `or x_qc_validate_blocked` (canli arch id 730`dan kopya kosullar aynen korundu: immediate + normal varyant; gorunmez tasiyici eklendi). Server gate aynen - zorlayici yedek (RPC/barcode/wizard). `i18n/tr.po`: 2 kayit (EN+TR).
- Bilinen sinir (acikca): alan store degil, kontrol baska sekmede biterse form reload ister (yardimda yazar); manager bypass aynen (butonu gorur + chatter notu); MO kapatma butonu kapsam disi.
- Kapi: canli core arch`tan buton kosullari dogrulandi; py_compile + XML OK; `lint_i18n --strict` 0/0; `check_manifest_bump` temiz (view -> bump SART). Test: `TestQcValidateHidden` (raportor bloklu / manager acik / plansiz acik). CI`da kosacak. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi raportor`de buton yoklugu + kontrol-bitince reload ile gelisi + manager`da surekli gorunurluk teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
## Spec metni kalkti, plan revizyonu tek referans (2026-11-23, yayinda main=89a0d09)

- Is (kullanici, onayli): Material Specification Reference serbest-metin alani kaldirildi; NCR'da tek referans otomatik atanan Inspection Plan adi + dondurulmus revizyon (salt-okunur; plansizda bos; revizyon acilista donar, plan degisince NCR degismez).
- Kapsam (`matiamobility_qc` 19.0.1.3.224 -> 3.226, 9 dosya): `spec_not_met` model+view+rapor+JS+split-wizard kopyasindan dustu; kategori help'i plan referansina cevrildi; `_sync_plan`/freeze/hand-write guard aynen. Eski kolon DB'de orphan (migration yok, veri kaybi yok). Test: fixture'lardan spec cikti + YENI `TestNcrPlanReference` (5 test: plansiz-bos, otomatik-ata, el-yazimi-duser, revizyon-donuk, guardsiz-red).
- CI 2 gercek hata yakaladi: (1) yeni fixture'da `[(id)]` komut hatasi -> `[(4, id)]` (review B1); (2) `TestQcValidateHidden` setup'inda main'den gelen pre-existing `groups_id` typo'su (base 82e39ed'de de vardi) ayni dalda tek-satirla duzeltildi. CI yesil (45193974166), review bloklayicisiz. Merge fast-forward, force YOK; dal silindi.
- Kapi: lint_i18n --strict 0/0, py_compile + XML 29/29 + node OK, bump temiz. Stored Char kaldirma -> push sonrasi staging otomatik -u + prod Apps Upgrade manuel, araya kullanim sokmadan pes pese. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi plansizda plan satiri yoklugu + planlida otomatik-salt-okunur + submit-sonrasi revizyon donuklugu + raporun spec gostermedigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli). Sıradaki is: qc-ncr-decide-popup.
## Decide popup sadelesti, concession tek gerekceye indi (2026-11-23, yayinda main=cfd57b5)

- Is (kullanici, onayli): Decide popup'taki Risk kalkti; concession'da `concession_justification` silindi, tek gerekce `decision_note`; Repair'da Decision Justification gizli, adverse zorunlu ve not'a kopyalaniyor.
- Kapsam (`matiamobility_qc` 19.0.1.3.226 -> 3.227, 16 dosya): 4 wizard (alan+prefill+vals+view), NCR form Decide/Repair sekmeleri, rapor, gate'ler artik yalniz `decision_note` ister; migration `pre-migrate.py` idempotent (kolon-yoksa-cik, bos-nota-duz-yaz, doluya ayiracli-ekle, tekrar-kosumda ciftleme yok; scratch-sqlite provasi 3 devralma + run2 0/0). Test: 4 yeni + 12 guncelleme.
- CI 1 gercek hata yakaladi: eski `test_split_note_lists_every_child` wizard create'te kalkmis `risk_assessment` yaziyordu -> tek satir silindi (`tests/` 29 referans tarandi, baska wizard referansi yok; split parent kopyasi bilerek duruyor). CI yesil (45199323051), review bloklayicisiz (bypass deligi yok: stored-fallback + forged-write re-dogrulamalari aynen). Merge fast-forward, force YOK; dal silindi.
- Ara-durum notu (bilincli): risk su an hicbir kapida istenmiyor; Close kapisi + Impact sekmesi 3. iste (`qc-ncr-impact-tab`) geliyor.
- Kapi: lint_i18n --strict 0/0, py_compile + XML 6/6 + node OK, bump temiz. Schema silme + migration -> staging otomatik -u + prod Apps Upgrade manuel (pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi concession kararinda tek-gerekce Submit + Repair'da gizli-not/kopya + eski tavizli kayitta ayiracli-birlesmis not + Close teyidi (TR/EN), sonra prod Upgrade (ayri onayli). Sıradaki is: qc-ncr-impact-tab.
## Impact ayri sekme + Yes/No + Risk Close kapida (2026-11-23, yayinda main=0cd6e7b)

- Is (kullanici, onayli): Decide 2., Impact ayri 3. sekme; 5 bayrak bos-baslayan Yes/No (Yes de No da karar); karar sonrasi sekme bitmeden Close bloklu; Risk Decide'dan cikip Impact'in zorunlu alani (kararda istenmez, Close'ta istenir).
- Kapsam (`matiamobility_qc` 19.0.1.3.227 -> 3.228, 10 dosya): 5 bayrak Boolean->Selection (migration idempotent: True->yes/False->no/NULL->bos, fresh-install no-op); `_check_impact_complete` close'ta en sonda (belge mesajlari pinli); decide gate Impact'siz; rapor 8 kosul `== 'yes'` (truthy tuzagi kapandi) + YENI `test_ncr_report_conditions.py`; JS decide ipucu Impact'ten arindi; `tr.po` 5 help + Yes/No occurrence'lar EN+TR. Test: YENI `TestNcrImpactTab` (10 test).
- CI 3 turda 8 hata yakaladi, tamami test-tarafi: (1) kalkmis wizard alanini yazan eski test; (2) migration-bayrakli fixture kapilari bypass etmis (5 "not raised") + hurda-onaysiz close sirasi; (3) tarih/not mesaj sirasi. Uretim kodu 3 turda da hakli cikti. CI yesil (45249137623), review bloklayicisiz (1 stale metin + 2 mini metin ayni dalda duzeltildi; polish 3/4/6 defer).
- Kapi: lint_i18n --strict 0/0, py_compile + XML + node OK, bump temiz. Schema + migration -> staging otomatik -u + prod Apps Upgrade manuel (pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Gecici gorunum notu: Segregate dururken numaralar `1./2./2./3./4./5.` cakisiyor; segregate-hide ile duzelecek. `ncr_gate.js` Close JS uyarisi yok (server authoritative, UX polish defer).
- Siradaki (kullanicida): staging -u sonrasi sekme sirasi + bos-Yes/No + eksikle-Close-blok + Yes-detay zorunlulugu teyidi (TR/EN), sonra prod Upgrade (ayri onayli). Sıradaki isler: qc-ncr-segregate-hide -> qc-ncr-reqcat-offdrawing.
## Segregate sekmesi gizlendi (2026-11-23, yayinda main=24ee574)

- Is (kullanici, onayli): Segregate sayfasi gizlendi (`invisible="1"`, kayit duruyor, geri alinabilir); mantik/kapilar aynen; sekme sirasi final 1-2-3-4-5; confirm/JS metinleri Segregate'siz dile cevrilti.
- Kapsam (`matiamobility_qc` 19.0.1.3.228 -> 3.229, 4 dosya, Python YOK). Once BLOKLANMISTI: containment alanlari yalniz o sekmede + stoksuz NCR'da decide'a giden tek yol etiket. Kullanici teyidi ("stoksuz NCR olmuyor, hepsi stoklu") ile blok kalkti; kapı bilerek duruyor (otomatik ayirma her zaman geciriyor).
- KABUL EDILMIS RISK (kalici not): yanlislikla stoksuz (track_stock=False) NCR acilirsa Decide'da kalici kilitlenir (UI'da etiket girilemez); kurtarma RPC ile etiket yazmak veya sayfayi geri acmak. Commit mesaji notu iceriyor.
- Kapi: lint_i18n --strict 0/0, XML 29/29 + node OK, bump temiz. CI yesil (45251943382), review bloklayicisiz. Merge fast-forward, force YOK; dal silindi. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi sekme yoklugu + sira 1-2-3-4-5 + stoklu akisin aynen calistigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli). Sıradaki son is: qc-ncr-reqcat-offdrawing.
## Off-Drawing arsivlendi (2026-11-23, yayinda main=01c2085)

- Is (kullanici, onayli): Nonconformity Categories'ten Off-Drawing kalkti; kayit silinmedi, `active=False` ile arsivlendi (modelin tasarlanan yolu; `_unlink_if_used` silmeyi zaten blokluyor).
- Kapsam (`matiamobility_qc` 19.0.1.3.229 -> 3.230, 4 dosya): XML'e `active eval=False` (dosya `noupdate=0`, migration gerekmedi); model+view `active` filtresi zaten vardi (kod degisikligi yok); `tr.po` aynen ("Cizim Disi" durur). Test: YENI `test_ncr_requirement_category_archive.py` (2 test).
- CI 1 hata yakaladi (test): M2M okuma ambient `active_test` ile filtreliyor; fixture aktifken baglayip sonra arsivleyen + `active_test=False` ile bagi dogrulayan desene cevrilti. Uretim kodu hakliydi. CI yesil (45254345930), review bloklayicisiz. Merge fast-forward, force YOK; dal silindi.
- DAVRANIS NOTU (durust): arsivli etiket DB bagini korur ama form/rapor okumasi `active_test` ile filtreler — eski NCR'da etiket FORMDA GORUNMEZ (standart arsiv semantiği; kapanis etkilenmez). Tarihcede gorunmesi istenirse ayri is (custom widget), istenmedi.
- Kapi: lint_i18n --strict 0/0, XML 29/29, bump temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi yeni NCR'da Off-Drawing yoklugu teyidi (TR/EN: `select code,active ... where code='off_drawing'`), sonra prod Upgrade (ayri onayli).
## Kapanis INT emirleri artik ready aciliyor (2026-11-23, yayinda main=04263d0)

- Ariza (kullanici, staging): NCR kapatirken acilan INT `waiting` kaliyordu (stok NCR konumunda mevcutken bile; stoğa dönüş emri).
- Kok neden (cekirdek-kanitli): INT acan tek helper `_prepare_execution_picking` yalniz `action_confirm()` cagiriyordu; Odoo 19'da confirm rezerve etmez (rezervasyon `action_assign`'da, oto-rezerv yalniz `reservation_method='at_confirm'` iken; staging tipi manual/by_date). Kodun docstring'i bile "stock is reserved" diyordu, davranis sozu tutmuyordu.
- Duzeltme (`matiamobility_qc` 19.0.1.3.230 -> 3.231, 3 dosya): confirm sonrasi `action_assign()` (ayni transaction; shortage'da hata yok, waiting kalir = dogal). Kapsam kapali: return_stock + standalone vendor_return (karar/re-decide/kurtarma); rework/split/scrap/stoksuz/fis-iade ve iptal-geri-tasima etkilenmez. Test: YENI `TestCloseIntReady` (2 test, ic tip bilerek manual; assign silinirse kirmizi).
- Kapi: lint_i18n --strict 0/0 (yeni metin yok), py_compile OK, bump temiz. CI yesil (45257475344), review bloklayicisiz. Merge fast-forward, force YOK; dal silindi. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging otomatik -u sonrasi NCR konumunda stogu olan NCR'da iade karari + INT'nin Ready actigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).
## Tamir dogrulama forma tasindi, finish popup kalkti (2026-11-23, yayinda main=31a22a8)

- Is (kullanici, onayli): tamir isi formunda Verification Findings + Verdict duzenlenebilir; Finish butonu form degerleriyle direkt bitirir; finish wizard tamamen silindi (model+view+action+access+import+manifest).
- Kapsam (`matiamobility_qc` 19.0.1.3.231 -> 3.232, 9 dosya): `_check_verification` (bosken mevcut mesajla blok), yetki aynen; ayna/faz/close/rapor aynen. Test: 5 kullanim forma cevrilti + 2 finish testine verify + YENI blok/bitir testi.
- Kapi: lint_i18n --strict 0/0, py/XML/node OK, bump temiz. CI yesil (45262927909), review bloklayicisiz (`open`'ta erken giris bypass'siz bulundu). Merge fast-forward, force YOK; dal silindi. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi formda doldur+bitir/ayna + bosken-blok teyidi (TR/EN), sonra prod Upgrade (ayri onayli).
## Her tamir turu sonrasi yeni karar sorulur (2026-11-23, yayinda main=97efac7)

- Ariza (kullanici, staging, 26-00089): 2. tur pass sonrasi Close yok + butonsuz "once iade karari ver" mesaji = kilitli NCR.
- Kok neden: bitmis tur `ready_close`'a cozuluyordu ama tamir karari transfer acmadigi icin Close kapisi hep patliyordu; karar butonu yalniz `rework_fail`'daydi.
- Duzeltme (`matiamobility_qc` 19.0.1.3.232 -> 3.233 + retrigger .234-bos): bitmis HER tur (pass dahil) -> `rework_fail` ("Record new decision"); tamir kararli NCR kapanmaz (mesaj+buton birlikte); Repair'daki Record Concession butonu kalkti (wizard kodu legacy durur). Rozet: bitmis tur `Awaiting Decision`. Test: 3-tur zinciri dahil.
- CI ozel durumu (kalici not): GitHub free kotasi bittigi icin Actions 0-step dusuyordu (4 attempt); onayli yedek planla staging SUNUCUSUNDA manuel kosum: `/tmp/ci-manual` + `ci_manual_redecide` DB, CI komutunun aynisi — 191 test (5+31+155) 0 FAIL/ERROR, graceful stop = YESIL. Kosum sonrasi DB+klasor silindi, sunucu temiz. Review bloklayicisiz. Merge fast-forward, force YOK; dal silindi.
- Kapi: lint_i18n --strict 0/0, py/XML/node OK, bump temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): staging -u sonrasi 26-00089'da Record New Decision gorunumu + iade karari->transfer Ready->Close teyidi (TR/EN), sonra prod Upgrade (ayri onayli).
## Karar gecmisi NCR'da + raporda (2026-11-23, yayinda main=29a83a6)

- Is (kullanici, onayli): her karar salt-okunur gecmis satiri (karar/not/verici/tarih/tur) + formda Close sekmesi listesi + raporda kronolojik tablo; 3 turda yalniz son karar gorunuyordu.
- Kapsam (`matiamobility_qc` 19.0.1.3.233 -> 3.235, 13 dosya): YENI `matiamobility.ncr.decision.history` (create guard + `(ncr_id, sequence)` unique + sirket kurali + ACL create=0/sudo-yazim); decide/re-decide/split-te 1 satir; mevcut alanlar/kapilar aynen; migration decided/closed'a ilk satiri tasir (26-00089 korunur). Test: 5 yeni.
- Review 2 bloklayici yakaladi (versiyon cakismasi .235 + forged create) — ikisi de kapatildi. Sunucu manuel testinde 2 test-tarafi hata (tuple-assertRanges sunucu Python'unda + UniqueViolation sarmalama beklentisi) duzeltildi; final: 198 test (5+31+162) 0 FAIL/ERROR, graceful stop = YESIL. Sunucu temizlendi (DB+klasor silindi).
- Ogrenme (kalici): sunucu venv Python 3.13.5 `issubclass` tuple reddediyor (CI stock Python kabul eder) — testlerde tuple-assertRaises YOK; ham DB hatasi savepoint icinde ValidationError'a sarilmaz.
- Kapi: lint_i18n --strict 0/0, py/XML/node OK, bump temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI. CI kotasi bos oldugu icin GitHub CI kosamadi; kanit sunucu logu.
- Siradaki (kullanicida): staging -u sonrasi 2 kararli NCR'da formda 2 satir + raporda tablo teyidi (TR/EN), sonra prod Upgrade (ayri onayli).
## Arsivli urun PDF silme admin'e acildi (2026-11-24, kodlandi - CI bekleniyor)

- Is (kullanici, onayli): Documents'ta arsivli dokumanlari admin silebilmeli. Tespit: `product_document.unlink` admin kontrolunden SONRA `_check_pdf_history_readonly` cagiriyordu; arsivli satirda admin bile `UserError` yiyordu (aktif+arsiv fark etmeksizin kimse silemiyordu).
- Duzeltme (`matiamobility_inventory` 19.0.1.2.12 -> 2.13, 5 dosya): `unlink` artik yalniz `_check_product_pdf_admin()` kosar (admin aktif+arsivli silebilir, non-admin `AccessError`); `write` aynen bloklu (admin bile arsivliyi degistiremez/geri alamaz); readonly mesaji yeni kurala gore guncellendi (EN+TR); YENI `TestProductDocumentArchiveDelete` (3 test: admin-silme gecer, admin-write `UserError`, non-admin-silme `AccessError`).
- Kapsam-disi (bilerek): urun-disi dokumanlar aynen, restore-in-place yok, view degisikligi yok (history liste/form `create=0/delete=0` kalir).
- Kapi: py_compile OK, XML 8/8 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama kod degisikligi icin bump verildi (staging otomatik -u tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik -u sonrasi arsivli PDF'de admin silme + non-admin blok + admin-write blok teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).
## RES dengeli cok-bilesenli buyutme + satir MO/PO ikonlari (2026-11-24, manuel test YESIL - merge bekliyor)

- Ariza (kullanici, prod): `WHTR/RES/26-00385` onaylanirken 6 satir `no single-component subcontract BOM found` blok yedi (M3E2BN03/M3E2LN06/M3E2BN04/M3L2LN31/M3L2LN32).
- Olcum (prod, salt-okunur): `94 WHTR/RES/26-00385` (PO/26-00154, company 1), MO'lar `2125/2126/2127` (origin `WHTR/IN/26-00209`); PO satirlari `1585 [M2E2WN02] 39`, `1587 [M2E2WN03] 39`, `1589 [M2L1WN01] 27`. Fason BOM'lar `518: 451x1+495x1`, `519: 453x1+495x1`, `520: 847x1+851x2` (hepsi `subcontract/active/company 1`). Fazlalar `39->41/+2` ve `27->28/+1 + 54->56/+2` — ucu de dengeli (520'de `1x/2x` ile `+1/+2` -> delta `1/1`).
- Kok neden (kod): `_collect_oversupply` v1 yalniz `len(bom)==1` kabul ediyordu; 2 satirli BOM'lar `matches` disi kalip blok uretiyordu.
- Duzeltme (`matiamobility_purchase` 19.0.1.9.0 -> 9.1): (1) `_resolve_line` + tarama artik `bilesen BOM'da mi` bakar (tek/cok farketmez); (2) YENI `_common_delta` (esit delta `>=1` -> buyut, hepsi `0` -> buffer/sessiz gec, esitsiz/eksik -> blok); (3) `_collect_oversupply` `(order, po_line, production_group)` gruplarinda BOM kapsama kontrolu (eksik bilesen -> `unbalanced` blok; birim-disi grup -> allowance; `conversion_block` mamul bazinda); (4) `action_confirm` ayni `po_line` ikinci kez yazilmaz (`grown` seti, cift `write`/`change.production.qty`/chatter yok; hedef uyusmazsa `Conflicting growth plan`); (5) YENI `stock.move` shortcut: `matia_subcontract_mo_id` + `matia_purchase_order_id` (`store=False`, batched + yalniz RES, zincir `group->MO->IN->PO` ile ayni), picking `move_ids` listesinde 2 ikon-buton (`fa-industry` MO, `fa-shopping-cart` PO, `invisible` bosken, tasiyici `column_invisible`; Drawing deseni `stock_pdf_views.xml:10-18` emsali); (6) `i18n/tr.po`: `no matching...` + `unbalanced...` + `Conflicting...` + 2 link hatasi + 2 alan + 2 buton (EN+TR); (7) YENI `tests/test_res_oversupply_multi.py` (`_common_delta` dengeli/buffer/dengesiz + `fields_get` shortcut varligi).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama kod/view icin bump verildi (staging otomatik `-u` tetiklesin). CI kredisi bittigi icin Actions 0-step/4sn fail (test+planning+lint hepsi); onayli yedek planla staging SUNUCUSUNDA manuel kosum: `/tmp/ci-manual` (yama md5 eslesmeli) + `ci_manual_res` DB, CI komutunun aynisi (`-i matiamobility_base,matiamobility_purchase --test-tags /matiamobility_base,/matiamobility_purchase`) — 13 test 0 FAIL/ERROR, graceful stop = YESIL. Kosum sonrasi DB+klasor silindi, sunucu temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: `main` merge+push -> staging otomatik `-u` sonrasi dengeli RES'te wizard + onay + PO/MO buyume + ikon tiklama teyidi (TR/EN), sonra prod Apps > matiamobility_purchase > Upgrade (manuel, ayri onayli).
## PO Receive Status: cekirdek alani kisa etiketle listede (2026-11-24, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): PO listesinde Receive Status sutunu; kisa etiketler (Received / Partial / Pending) + filtre/gruplama. Sadece PO liste (form degisikligi yok), hesap qty_received vs qty.
- Olcum (canli, staging MCP): `purchase.order.receipt_status` ZATEN VAR (stored selection pending/partial/full; string "Receipt Status"; `_compute_receipt_status` qty_received vs product_qty). `purchase_stock` list inherit'te `optional="hide"` badge ile duruyor; `purchase.purchase_order_view_search`'te receipt filtresi YOK. Yani yeni stored alan YOK, cift hesaplama yok.
- Kapsam (`matiamobility_purchase` 19.0.1.9.1 -> 9.2, 6 dosya + plan): `models/purchase_order.py` selection override (ayni key'ler, kisa EN: Pending/Partial/Received; string "Receive Status"; base compute/store aynen); `views/purchase_order_views.xml` liste inherit (`optional="show"`) + search inherit (3 filtre + Group By Receive Status); `i18n/tr.po` (Receive Status/Teslim Durumu, Pending/Bekliyor, Partial/Kismi, Received/Alindi; alan + selection + view occurrence'li); `tests/test_po_receipt_status.py` (selection key/label + string + search/list arch assertion); `plans/po_receive_status.md`.
- Kapi: py_compile OK, XML OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/registry icin bump verildi (staging otomatik `-u` tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi PO listesinde sutun + 3 filtre + Group By teyidi (TR/EN), sonra prod Apps > matiamobility_purchase > Upgrade (manuel, ayri onayli).
## MO work center gruplama: stored ilk-operasyon alani (2026-11-24, manuel test YESIL - merge bekliyor)

- Is (kullanici, onayli): MO listesinde Work Center'a gore Group By; BOM'lar hep tek operasyonlu.
- Olcum (canli): `mrp.production.workcenter_id` store=False/searchable=False (core search'te `filter_domain=[('workorder_ids.workcenter_id', 'ilike', self)]` ile arama var, Group By YOK); `mrp.workorder.workcenter_id` required/stored; core group_by'lar Product/Status/Material/Date. Sonuc: stored hesap alani sart; isim cakismamasi icin `matia_workcenter_id`.
- Kapsam (`matiamobility_manufacturing` 19.0.1.2.71 -> 2.72): YENI stored `matia_workcenter_id` (ilk workorder, `sequence,id` sirali; bos -> False) + liste kolonu (`bom_id` sonrasi, `optional="show"`) + search `groupby_matia_workcenter` (`status` sonrasi) + `tr.po` (alan/help EN+TR, Work Center occurrence) + `tests/test_mo_workcenter.py` (stored/ilk-sira/`_read_group`).
- Kapi: py_compile OK, XML 2/2 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. CI kredisi bittigi icin Actions 0-step/4sn fail; onayli yedek planla staging SUNUCUSUNDA manuel kosum: `/tmp/ci-manual` (yama sha eslesmeli) + `ci_manual_mo` DB, CI komutunun aynisi (`-i ..._base,..._qc,..._manufacturing,..._inventory,..._purchase --test-tags /..._base,/..._qc,..._manufacturing`) — 187 test 0 FAIL/ERROR (base 5 + manufacturing 36 + qc 162, 3 yeni TestMoWorkcenter dahil), graceful stop = YESIL. Kosum sonrasi DB+klasor silindi, sunucu temiz. Stored alan YENI (pencere kurali: push+upgrade pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: `main` merge+push -> staging otomatik `-u` sonrasi MO listesinde kolon + Group By > Work Center teyidi (TR/EN), sonra prod Apps > matiamobility_manufacturing > Upgrade (manuel, ayri onayli).
## PO Receive Status partial turuncu (2026-11-24, kodlandi - push bekliyor)

- Is (kullanici, onayli): Partial rozeti kirmizi degil turuncu olacak.
- Olcum (canli arch_db 1416): rozet rengi `decoration-danger` (gecikme kosulu) + `decoration-success` ile geliyor; geciken partial danger'a dusup kirmizi gorunuyordu.
- Duzeltme (`matiamobility_purchase` 19.0.1.9.2 -> 9.3, SADECE `views/purchase_order_views.xml` + manifest + test): liste inherit'te `decoration-warning="receipt_status == 'partial'"` (partial hep turuncu) + `decoration-danger` cekirdek ifade aynen ama sona `and receipt_status != 'partial'` (geciken pending kirmizi kalir, success aynen yesil). Yeni kullanici metni YOK -> `tr.po` degismedi.
- Kapi: py_compile + XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi partial'da turuncu + geciken pending'de kirmizi teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).
## NCR taslaga alma: submitted -> draft yalniz sysadmin (2026-11-24, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): Under Review'deki hatali acilmis NCR'larin duzeltilebilmesi icin admin taslaga alabilsin.
- Kararlar (onayli): yetki YALNIZ sysadmin (`base.group_system`, manager dahil degil); stok NCR konumunda KALIR (geri tasima yok); submit damgasi silinir (`submitted_by`/`submit_date` -> False), girilmis tum veri taslakta duzenlenebilir kalir.
- Kapsam (`matiamobility_qc` 19.0.1.3.235 -> 3.236, 7 dosya): `models/ncr.py` (`_TRANSITIONS` submitted'a `draft`, `_BUTTON_FOR` draft=`back_to_draft`, YENI `action_back_to_draft` + `write()` sysadmin sarti + `_check_phase_lock` damga-temizleme muafiyeti); `views/ncr_views.xml` header butonu (`groups="base.group_system"`, submitted'da gorunur, confirm'li; JS gate bilinmeyen butonu aynen gecirir); `i18n/tr.po` (buton/confirm + 3 mesaj EN+TR); `tests/test_ncr_back_to_draft.py` (5 test) + `tests/__init__.py` + manifest + `plans/ncr_back_to_draft.md`.
- Tasarim notu: segregated taslakta `segregate_move_id` idempotent guard'i resubmit'i kurtarir (ayrilmis satir atlanir, yeni/duzenlenen satir ayrilir); `_check_state_requirements` draft'ta bos (ek gate yok).
- Kapi: py_compile OK, XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/kod/registry icin bump verildi (staging otomatik `-u` tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi submitted NCR'da sysadmin'de buton gorunumu + taslaga donus (damga bos, veri durur, stok NCR'de) + manager/reporter'da red teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).
## PO Receive Status RFQ listesinde de (2026-11-24, kodlandi - push bekliyor)

- Is (kullanici, onayli): Receive Status sutunu RFQ (purchase) listesinde de gorunsun; ayni rozet renkleri + ayni filtre/Group By.
- Olcum (canli): RFQ aksiyonu (`purchase.purchase_rfq`) ozel view_ids tasimaz -> varsayilan liste `purchase.purchase_order_tree` (1365); `receipt_status` yalniz 1367 zincirinde vardi. Canli spot-check (prod, salt-okunur): 3 taslak RFQ'da `receipt_status=False` — cekirdek purchase-disi durumlarda hesaplamiyor, o yuzden taslak satirlarda hucre bos gorunur (onayli siparislerde dolar).
- Duzeltme (`matiamobility_purchase` 19.0.1.9.3 -> 9.4, 5 dosya): YENI `view_purchase_rfq_list_receipt_status` (1365'e `state` sonrasi rozet + ayni 3 decoration + `effective_date` tasiyici; `date_planned` arch'ta zaten var) + YENI `view_purchase_rfq_search_receipt_status` (1361'e `approved` sonrasi 3 filtre + Group By); `tr.po`'ya 4 occurrence satiri (yeni search view; yeni msgid YOK); test'e RFQ ayna testi; plan guncellendi.
- Kapi: py_compile + XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi RFQ listesinde sutun + filtre teyidi (TR/EN; taslak hucre bos, onayli dolu), sonra prod Upgrade (manuel, ayri onayli).
## PO Receive Status RFQ duzeltme: hedef 1365 degil 1366 (2026-11-24, kodlandi - push bekliyor)

- Ariza (kullanici, ekran goruntulu): RFQ filtresinde gorunup listede gorunmuyordu; sunucu birlesik arch'inda alan VARDI (shell kanitli).
- Kok neden (ekran-kanitli): RFQ ekrani varsayilan 1365'i degil KPI kartli dashboard gorunumu `purchase_order_kpis_tree` (1366) render ediyor (goruntudeki New/RFQ Sent/Late RFQ/OTD kartlari + `amount_total_cc` = "Total in currency" sutunu 1366'ya ozgu). Miras yanlis hedefe yazilmisti.
- Duzeltme (`matiamobility_purchase` 19.0.1.9.4 -> 9.5, 3 dosya): `view_purchase_rfq_list_receipt_status` `inherit_id` 1365 -> 1366 (anchor `state` + `date_planned` ikisinde de var; `effective_date` tasiyici aynen; rozet/decorationlar aynen). Search (1361) dogruydu, degismedi.
- Kapi: py_compile + XML OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Ders: varsayilan gorunum secimini ezberden varsayma; render edilen gorunumu ekran goruntusu/DOM ile teyit et.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi RFQ listesinde sutun teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## NCR sartli kabul: oneri + karar tek etikete indi (2026-11-24, kodlandi - push bekliyor)

- Is (kullanici, onayli): NCR olustururken oneri turundeki `Stoga Iade` + `Taviz` yerine tek `Sartli Kabul`; karar kismindaki `Tavizle Kabul` de `Sartli Kabul` olacak; eski iki deger yeni degere tasinacak.
- Cozum (`matiamobility_qc` 19.0.1.3.236 -> 3.237): `corrective_proposal_preset` `return_stock`/`conditional` cifti kalkti, tek `return_stock` = `Conditional Acceptance` / `Sartli Kabul` (key korundu, logic/gate etkilenmez; preset zaten non-binding); `decision`/`history`/`decide`/`redecide` + arama filtresi + split `qty_return_stock` ayni etikete cevrilti (`Accept Under Concession` kalmadi); close checklist `Concession` satiri da ayni etikete gecti (lint uyarisi kapandi); `tr.po` birlesti (2 stale msgid dustu, 1 help yenilendi); migration `19.0.1.3.237/pre-migrate.py` `conditional` -> `return_stock` tasir (idempotent); test etiket assertion guncellendi.
- Kapi: py_compile OK, XML 21/21 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/registry icin bump verildi (staging otomatik `-u` tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi oneri turunde tek secenek + kararda `Sartli Kabul` teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).

## Tamirde capraz-sirket BOM okuma: US iste TR recetesi (2026-11-24, kodlandi - CI bekleniyor)

- Ariza (kullanici, onayli): US firmadayken sadece TR'de BOM'u olan urunde tamir karari verince `Administrator (id=2) doesn't have read access: mrp.bom.line` (Eyvah! ... kurabiye ... Matia Robotics ...).
- Olcum (canli, salt-okunur): `mrp_bom_line multi-company` GLOBAL kural (`ir.rule` 104, `[('company_id','in',company_ids+[False])]`) — AND, ek kuralla genisletilemez. `resolve_job_bom` BOM'u sudo ile buluyordu ama devamindaki tum `mrp.bom.line` okumalari user-env idi (`_prepare_rework_jobs` create, `create/write/_fill/assert/bom_qty`, wizard `bom_line_id` dropdown + form/liste render).
- Duzeltme (`matiamobility_qc` 19.0.1.3.237 -> 3.240, dali `qc-rework-cross-bom`): BOM yapi-metadata'dir (stok job sirketinden cikar, degismez) — tum recete okumalari sudo (`bom_allowed_products`, `assert_job_bom_line`, `_fill_from_bom_line`, `create/write`, YENI `_bom_line_for_product`; `bom_qty` related->`compute_sudo`, `bom_product_ids`/`bom_line_ids` + wizard M2M'lere `compute_sudo`); tuketim secimi urun bazina indi (urunde sirket kurali yok): sihirbaz `product_id` secer (`domain=bom_product_ids`), satir sudo ile turetilir (RPC geriye uyumlu: yalniz `product_id` ile create de satiri cozer); tuketim listesinden `bom_line_id` kaldirildi (modelde durur), job formundaki `bom_line_ids` tasiyici kaldirildi (fetch'te user-read patliyordu) + sihirbaz alert/2 help/2 mesaj EN+TR (`lint_i18n --strict` 0/0). Test: YENI `test_rework_cross_company_bom.py` (7 test: fallback-cozum, sudo-kume, sudo-assert, urun->satir, product-only create, wizard confirm, `_execute` reference pini).
- Ek (ayni dal): bitirme `Finish` staging'de `TypeError: unsupported operand(s) for +: 'bool' and 'str'` veriyordu (`stock_account` `self.reference + ' - '`; bagimsiz harekette `reference=False` cunku cekirdek yalniz picking/scrap/envanterden turetiyor, `origin` dikkate alinmiyor). 3 bagimsiz hareket create-sonrasi `write` ile `"reference"` pinliyor (job/NCR adi; create vals compute tarafindan ezildigi test ile kanitli).
- Kapi: py_compile OK, XML 26/26 OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (bump verildi). CI kredisi bittigi icin Actions 0-step/4sn fail (45464586440); onayli yedek planla staging SUNUCUSUNDA manuel kosum (`/tmp/ci-manual` + `ci_manual_rework` DB, CI komutunun aynisi) — 1. tur 198 test 0 failed 0 error (base 5 + manufacturing 36 + qc 177) YESIL; `reference` duzeltmesi 2. turda ayni kosumla dogrulandi (2. tur 199/199 YESIL). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: `main` merge+push yapildi; staging otomatik `-u` sonrasi US sirkette TR BOM'lu urunde tamir karari + tuketim + bitirme teyidi (TR/EN), sonra prod Apps > matiamobility_qc > Upgrade (manuel, ayri onayli).
# NCR quarantine-aware submit (migration/manual counts)

## Objective
`Submit` must not pull from source when the batch quantity already sits in the
NCR location (migration setup + manual inventory counts). Quarantine stays;
no stock is released to source.

## Decisions (user approved 2026-11-24)
- No stock moves to source; quarantine is never opened by this fix.
- `_segregate_stock` skips a movesiz line when NCR on-hand covers it
  (same on-hand rule as `_check_ncr_stock`), with chatter note.
- Lines the NCR location does not cover still segregate from source normally
  (e.g. `WHTR/NCR/26-00004` still blocks).

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `i18n/tr.po`, `tests/`,
  `__manifest__.py` bump 19.0.1.3.240 -> 19.0.1.3.241.
- No schema change, no view change.

## Acceptance
- Staging `WHUS/NCR/26-00031` submits to `submitted` without source moves for
  the 3 covered lines; chatter notes the quarantine proof.
- A line the NCR location does not cover still raises the existing
  "Only ... on hand" error.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new test green in CI.
# Rework lot rotation follows into close (2026-11-24)

## Objective
A finished repair round rotates the lot (`243800` -> `243800A`) inside the
NCR location. Closing / re-deciding return must accept the repaired lot,
and the return/scrap documents must not pin the gone original lot.

## Decisions (user approved 2026-11-24)
- Close gate (`_check_ncr_stock`) counts original + repaired lots of the
  line's done repair jobs (same on-hand rule).
- Return transfer / scrap leave the lot open when the line has repaired
  lots (warehouse picks the lot in NCR, same pattern as rework decision).
- Traceability: Repair tab + Close tab job lists show `lot_id` /
  `repaired_lot_id` (view-only, no new strings); rotation chatter already
  posts old -> new on the NCR at finish.

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `views/ncr_views.xml`,
  `tests/test_rework_lot_close.py`, `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.241 -> 19.0.1.3.242.
- No schema change. No new user strings (`tr.po` untouched).

## Acceptance
- `WHUS/NCR/26-00033` (staging): Record New Decision return_stock passes
  the gate; return transfer lot open; warehouse validates with `243800A`;
  close succeeds.
- Plain (unrepaired) return still pins the original lot.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
# Repair lot rotation at return to stock (2026-11-24)

## Objective
Repairs run on the original lot through every round; only the final
return to stock opens the single new lot per NCR (`243800` -> `243800A`).
A later NCR repairing that lot steps forward (`243800A` -> `243800B`).
Serials keep theirs and collect the NCR note on their Description;
the new lot carries the note too. Scrap-final opens no lot.

## Decisions (user approved 2026-11-24)
- Finish no longer rotates (removed `_rotate_finished_lot` /
  `_check_finished_lot_name` / `round_suffix`); jobs only execute
  consumption + verification mirror.
- `_rotate_repair_lots()` runs inside `_prepare_decision_moves` for
  return_stock when the line has done repair jobs; lines already
  carrying a repaired lot (legacy finish-time rotation, e.g.
  `WHUS/NCR/26-00033`) reuse it.
- Generation comes from history: the root ancestor lot + one letter
  past the current suffix; taken names are skipped, never overwritten.
- Return transfer and scrap pin the repaired lot when one exists,
  else the original batch lot (rework decision still leaves it open).
- Traceability: per-job rotation chatter (existing message), Repair tab
  + Close tab job lists show `lot_id` / `repaired_lot_id`, NCR report
  Repair Jobs table shows both, lot/serial `note` (Description) gets
  one appended paragraph (existing content kept).
- Close gate (`_check_ncr_stock`) keeps accepting original + repaired
  lots (needed for legacy rotated stock and post-rotation close).

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `models/ncr_rework.py`,
  `views/ncr_views.xml`, `reports/ncr_report.xml`, `i18n/tr.po`,
  `tests/test_rework_lot_close.py` (rewritten), `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.242 -> 19.0.1.3.243.
- Schema: no new stored fields (`repaired_lot_id` / `lot_move_id`
  reused, set at return instead of finish). Stored `stock.lot.note`
  is core-provided; only appended to, never overwritten.

## Acceptance
- Lot-tracked repair -> return: `XA` opens once, transfer pins `XA`,
  second repair round in the same NCR opens nothing new.
- `XA` repaired in a new NCR -> `XB`.
- Serial repair -> return: serial unchanged, note holds factory text +
  NCR paragraph; no new lot.
- Scrap-final after repair: scrapped under the original lot.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
# Repair lot rotation at return to stock (2026-11-24)

## Objective
Repairs run on the original lot through every round; only the final
return to stock opens the single new lot per NCR (`243800` -> `243800A`).
A later NCR repairing that lot steps forward (`243800A` -> `243800B`).
Serials keep theirs and collect the NCR note on their Description;
the new lot carries the note too. Scrap-final opens no lot.

## Decisions (user approved 2026-11-24)
- Finish no longer rotates (removed `_rotate_finished_lot` /
  `_check_finished_lot_name` / `round_suffix`); jobs only execute
  consumption + verification mirror.
- `_rotate_repair_lots()` runs inside `_prepare_decision_moves` for
  return_stock when the line has done repair jobs; lines already
  carrying a repaired lot (legacy finish-time rotation, e.g.
  `WHUS/NCR/26-00033`) reuse it.
- Generation comes from history: the root ancestor lot + one letter
  past the current suffix; taken names are skipped, never overwritten.
- Return transfer and scrap pin the repaired lot when one exists,
  else the original batch lot (rework decision still leaves it open).
- Traceability: per-job rotation chatter (existing message), Repair tab
  + Close tab job lists show `lot_id` / `repaired_lot_id`, NCR report
  Repair Jobs table shows both, lot/serial `note` (Description) gets
  one appended paragraph (existing content kept).
- Relabel warning: decide/re-decide wizard confirm returns a sticky
  `display_notification` ("Relabel required: X -> XA") chaining to the
  NCR form when the return transfer carries a repaired lot; plain
  flows still open the form directly.
- Close gate (`_check_ncr_stock`) keeps accepting original + repaired
  lots (needed for legacy rotated stock and post-rotation close).

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `models/ncr_rework.py`,
  `wizards/ncr_decide_wizard.py`, `wizards/ncr_redecide_wizard.py`,
  `views/ncr_views.xml`, `reports/ncr_report.xml`, `i18n/tr.po`,
  `tests/test_rework_lot_close.py` (rewritten), `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.242 -> 19.0.1.3.244.
- Schema: no new stored fields (`repaired_lot_id` / `lot_move_id`
  reused, set at return instead of finish). Stored `stock.lot.note`
  is core-provided; only appended to, never overwritten.

## Acceptance
- Lot-tracked repair -> return: `XA` opens once, transfer pins `XA`,
  second repair round in the same NCR opens nothing new.
- `XA` repaired in a new NCR -> `XB`.
- Serial repair -> return: serial unchanged, note holds factory text +
  NCR paragraph; no new lot.
- Scrap-final after repair: scrapped under the original lot.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.
# Reporter pool + submit-day date (2026-11-24)

## Objective
Drafts open without a reporter (the pool owns them, field hidden);
whoever submits claims the draft (reporter + report date stamp the
submit day together). Report Date is also hidden in draft and stamped
on submit. A claimed draft stays its reporter's; only a manager
reassigns by hand.

## Decisions (user approved 2026-11-24/25)
- `reporter_id`: required + default removed (empty in draft allowed);
  invisible in draft, visible from submitted on.
- `report_date`: required + default removed; invisible in draft;
  stamped with submit day on every submit (resubmit re-stamps).
- `action_submit` writes reporter + report date = submitter/today.
- Guard helper `_is_pool_or_owner_write`: empty reporter + no reporter
  change = pool fill (any reporter); owner edits own; strangers only
  via submit-time self-claim (`ncr_button == submit` + vals reporter
  == caller). Forged reassigns still blocked; managers bypass as before.
- `back_to_draft` unchanged (no auto-clear; resubmit re-stamps).
- Cohort note: the 21 setup NCRs carry reporter=admin; a manager clears
  the field once in draft (editable since 245) or reassigns directly.

## Scope
- `matiamobility_qc` only: `models/ncr.py`, `views/ncr_views.xml`,
  `i18n/tr.po` (2 help updates), `tests/test_ncr_reporter_pool.py`
  (new, 5 tests), `tests/__init__.py`,
  `__manifest__.py` bump 19.0.1.3.245 -> 19.0.1.3.246.
- No stored-column change (required/default are app-level).

## Acceptance
- Draft without reporter saves; field hidden; any reporter may fill it.
- Submit stamps reporter + today; claimed draft rejects strangers;
  plain reassign by reporters blocked.
- `lint_i18n --strict` 0/0, `check_manifest_bump` clean, new tests green.

## Picking Operations kompakt rapor: MO Compact yapisi, tek Depo, barkodsuz (2026-11-24, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): IN formundaki Yazdir ciktisi cekirdekmis (onceki cevap); simdi yapi MO Compact'a benzesin, az yer kaplasin. Barkod olmasin. Bitis sutunu adi Depo olsun, MO Compact'taki gibi kisaltilmis lokasyon. Lot/seri varsa sutun gozuksun.
- Netlestirme (soru-cevap): rapor = Picking Operations (`stock.action_report_picking`); kapsam IN/OUT/RES tek Depo + INT From+To (RES/INT ayni `internal` kodunu paylasir, ayirim `sequence_code`); Lot sutunu kosullu; barkod tumu kalksın; baslik kompakt.
- Kapsam (`matiamobility_inventory` 19.0.1.2.13 -> 2.14, 6 dosya + plan): `models/stock_picking.py` YENI helper'lar (stored YOK): `_matia_compact_is_single_depot` (IN/OUT/RES/MO tek, INT cift), `_matia_compact_short_location` (MO `_strip_root` kopyasi, bagimsizlik icin; TR `WHTR/Stock` atar), `_matia_compact_depot_for_move` (IN/MO dest, OUT/RES source, genel ic-taraf), `_matia_compact_has_serial` + `_matia_compact_lot_for_move`, `_matia_compact_qty_for_move` (done'da quantity, acikta demand) + `_matia_compact_format_qty`, `_matia_compact_sorted_moves`, `_matia_compact_company_name`; `reports/stock_picking_compact.xml` YENI (paperformat + action override + internal layout + Urun/Miktar/Depo veya From-To/Lot-kosullu tablo, barkod HIC YOK); `__manifest__` data + bump; `i18n/tr.po` 10 kayit (Depot/Depo, From/Kaynak, To/Hedef, Lot/Serial, Source Document, Date, Partner, Operator, Product, Quantity); `tests/test_picking_compact.py` 4 test + `__init__`; `plans/picking_compact_report.md`.
- Kapi: py_compile OK, XML parse OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz (EXIT:0). Stored alan YOK (pencere riski yok) ama report/kod override staging otomatik `-u` icin bump verildi. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi IN/OUT/RES tek Depo (kisa) + INT From+To (kisa) + lotlu/lotsuz Lot sutunu + barkodsuzluk + MO-kompakt gorunum teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).
## RES ikonlari metinsiz + SBC'de MO linki yok (2026-11-25, kodlandi - CI/push bekliyor)

- Sikayet (kullanici, ekran goruntulu, onayli): RES satirinda ikon yaninda metin de basiliyordu (Fason Uretim Emri / Satinalma Emri); istenen metinsiz ikon. Ayrica SBC uretim emirlerine link olmayacak (MO + PO ikonu durur, SBC'ye ozel bir sey yok).
- Karar (kullanici, onayli): iki ikon da durur, metin kalkar (hover tooltip aynen); MO ikonu fason receteli MO'da gizli (`matia_mo_is_subcontract`), normal MO'da gorunur.
- Kok (cekirdek-kanitli, staging): liste butonu `string` + `title`'i ayri tasir (`processButton` + `ViewButton`); `string` kalkinca metin gider, `title` tooltip olur. SBC tespiti `mo.bom_id.type == "subcontract"` (wizard'in `find_bom` ile ayni kural; `mrp.production`'da `is_subcontract` alani YOK, `stock.move`'daki baska anlamdadir).
- Kapsam (`matiamobility_purchase` 19.0.1.9.5 -> 9.7, 6 dosya; 9.6 kardes PO Receive Status'a ayrildi, cakisma olmasin): YENI `stock.move.matia_mo_is_subcontract` (store=False, ayni batched compute; `title` icin yeni msgid yok — mevcut EN/TR aynen); view'da `string` -> `title` (2 buton) + tasiyici + MO `invisible` genislemesi (`or matia_mo_is_subcontract`); `tr.po`: 1 alan + 1 help (EN+TR); test `fields_get` listesine eklendi.
- Kapi: py_compile OK, XML parse OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama view/kod icin bump verildi (staging otomatik `-u` tetiklesin). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> staging otomatik `-u` sonrasi metinsiz ikon + tooltip + SBC satirda MO ikonu yoklugu teyidi (TR/EN), sonra prod Apps > matiamobility_purchase > Upgrade (manuel, ayri onayli).

## Picking kompakt Depo putaway duzeltmesi + Urun sade + Firma basligi (2026-11-25, kodlandi - push bekliyor)

- Ariza (kullanici, staging, onayli): IN ciktisinda Depo sutunu satirlarda "Stock" yaziyordu; beklenen putaway rafi (orn. Metal Storage/52D). Ayrica Urun hucresindeki aciklama satiri gereksizdi (sadece urun yeterli), basliktaki "Is Ortagi" yerine "Firma" daha anlasilir.
- Kok neden (kod): `_matia_compact_depot_for_move` IN/MO'da dogrudan `move.location_dest_id` yaziyordu; oysa hareketin genel varisi `WHTR/Stock`, raf putaway ile satirlara (`move.line location_dest_id`) isler. TR kisaltma `WHTR/Stock`'u `Stock`'a indirdigi icin ekranda "Stock" gorunuyordu.
- Duzeltme (`matiamobility_inventory` 19.0.1.2.14 -> 2.15, SADECE 4 dosya): (1) YENI `_matia_compact_line_locations` (satir tarafi: in=dest/out=source, iptal-haric, sira korunur); (2) YENI `_matia_compact_putaway_for_move` (cekirdekle ayni cagri: `location_dest_id._get_putaway_strategy`, satirsiz acik hareket tahmini); (3) YENI `_matia_compact_from_for_move` / `_matia_compact_to_for_move` (satir-gercek once, tahmin sonra, hareket son); `depot` IN/MO'da to, OUT/RES'te from kullanir; INT From/To sutunlari da ayni helper'lara baglandi (view). (4) Urun hucresinden `description_picking` kaldirildi (sadece urun); baslik `Partner` TR "Is Ortagi" -> "Firma" (kaynak aynen, `tr.po` tek satir).
- Test: 3 yeni (satir-onceligi, putaway-tahmini, cikis-satir-kaynagi) + mevcut 4 aynen. Kapi: py_compile OK, XML parse OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz, `git diff --check` temiz. Stored alan YOK (pencere riski yok) ama kod/view icin bump verildi (staging otomatik `-u`). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> staging otomatik `-u` sonrasi IN'de raf adli Depo (Metal Storage/52D tarzi) + aciklamasiz Urun + Firma basligi teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).

## Picking kompakt basliklar: Kontak + tipe-gore HEDEF/Kaynak + INT N/A (2026-11-25, kodlandi - push bekliyor)

- Geri bildirim (kullanici, staging, onayli): (1) ciktida hala "Is Ortagi" gorunuyordu (2.14'teki eski ceviri; 2.15 staging'e henuz inmemisti) — kalici cozum olarak baslik OUT'ta da kullanilacagi icin (firma/sahis fark etmez) ortak ad "Kontak" oldu; (2) INT'de muhatap bos kaliyordu — N/A basilir (ic transfer); (3) Depo sutun adi tipe gore: IN'de HEDEF, OUT/RES'te Kaynak, INT'te Kaynak+Hedef aynen.
- Duzeltme (`matiamobility_inventory` 19.0.1.2.15 -> 2.16, SADECE 5 dosya): YENI `_matia_compact_is_receipt()` (IN/MO dogru, OUT/RES/INT yanlis; baslik + hucre ayni karari kullanir, kayma yok) + `depot_for_move` buna baglandi; view'da `Partner` -> `Contact` basligi, muhatap hucresi `partner_id` yoksa `N/A`, tek-sutun basligi `single_depot` icinde receipt ise `Destination` degilse `Source`; INT From/To aynen; `tr.po`: `Contact`/`Kontak`, `Destination`/`Hedef`, `Source`/`Kaynak` (eski `Partner`/`Depot` kayitlari dustu, orphan yok).
- Test: `test_receipt_side_matrix` (5 dal) + mevcut 7 aynen. Kapi: py_compile OK, XML parse OK, `lint_i18n --strict` 0/0 (8 modul), `check_manifest_bump` temiz, `git diff --check` temiz. Stored alan YOK (pencere riski yok) ama kod/view icin bump verildi. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Not: "Is Ortagi" goruntusu bayat staging koduydu (2.14), kod hatasi degil; 2.16'da baslik zaten Kontak.
- Siradaki: push -> staging otomatik `-u` sonrasi Kontak basligi + N/A (INT) + IN/HEDEF + OUT-RES/Kaynak teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).

## RES Kaynak'ta "Stock": rezervasyonsuz satir genel kaynaga duser (2026-11-25, bilgi - kod YOK)

- Soru (kullanici, prod, ekran goruntulu): `WHTR/RES/26-00378` ciktisinda bazi satirlar raf (`Metal Storage/58A-59A`), M3C2LN03 vb. `Stock` gosteriyordu.
- Olcum (canli, salt-okunur): fis `confirmed`, 9 hareketin TAMAMINDA `move_line_ids` bos (rezervasyon yok) + `quantity=0`; `location_id` hepsinde `WHTR/Stock`. Kuant: M3C2LN03 (1030) yalniz 2 adet ve DOGRUDAN `WHTR/Stock`'ta (raf sifir); raf gosteren M2T2SN01 (395) 34 adet `WHTR/Stock/Metal Storage/58A-59A`'da.
- Hukum: rapor DOGRU. Kaynak sutunu = rezervasyon satiri varsa onun konumu, yoksa hareketin genel kaynagi. "Stock" = o urunun stogu gercekten genel Stock'ta (rafa koyulmamis), kod hatasi degil. Tahmin (removal-strategy) yazilmiyor bilerek: gercek rezervasyonla tutmayabilir.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI (salt-okunur okuma).
## Miktarlari Sifirla artik Toplandi tikini de temizliyor (2026-11-25, kodlandi - push bekliyor)

- Ariza (kullanici, staging, `WHTR/RES/26-00385`): `Miktarlari Sifirla` basilinca hicbir sey olmuyordu + `Uygunluk Kontrolu` gorunmuyordu.
- Olcum (staging, salt-okunur psql): emir `confirmed`, 23/23 acik satir `quantity=0` + `picked=true`, 0 `move_line`. Buton yalniz `quantity` sifirladigi icin no-op; cekirdek `show_check_availability` (`all(m.picked)`, `stock_picking.py:985`) yuzunden `action_assign` gizli (`invisible="not show_check_availability"`, view:118). `Picked` listede `optional="hide"` oldugu icin (`stock_picking_views.xml:309`, TR `Toplandi`) kullanici tiki goremiyordu.
- Duzeltme (`matiamobility_inventory`, SADECE `models/stock_picking.py` + test, schema/view/metin YOK): `action_clear_done_quantities` acik satirlarda `quantity=0` + `picked=False` yapar (inverse satir tiklerini de temizler; `done`/`cancel` + rezervasyona dokunulmaz). YENI `tests/test_clear_quantities.py` (2 test: miktar+pick temizligi, satirsiz/picked sekli).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0 (yeni metin YOK), `check_manifest_bump` SKIP (saf-Python, bump gerekmez), XML degisikligi YOK. Stored alan YOK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik pull + restart sonrasi 26-00385'te `Miktarlari Sifirla` sonrasi `Toplandi` tiklerinin kalkmasi + `Uygunluk Kontrolu` gorunumu teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).

## pp-04 Fatura-fiyat duzeltme (2026-11-26, yayinda main=`6dcb3b3`)

- Is (kullanici, onayli): fatura gercek fiyatiyla PO/fatura esitlenir; elde-kalan stok receipt-hedefli LC ile duzelir (tam havuz, `by_quantity`, PPV cost-line; Compute onizleme + tek Onayla).
- Kapsam: `matiamobility_purchase` (YENI `purchase_price_correction.py` + PO butonu + PPV data + tr.po 18 + 18 test + manifest 9.7→9.9). Review 10 tur temiz; GitHub CI kotasi yuzunden staging sunucusunda manuel kosumlar (FINAL-5: 63 test 0/0). Bump staging otomatik `-u` tetikler.
- Kod degisikligi (schema yok; view/data/depends var), commit + push edildi. Prod'da Apps > matiamobility_purchase > Upgrade manuel (ayri onayli).
- Stok hareketi test-amacli (scratch DB'ler drop edildi); 15'e yazma yok, prod'a yazma yok.

## pp-03 + receipt-status + CI-tags dogrulamasi (2026-11-26, main=`3d329fd`)

- Entegrasyon sonrasi staging dogrulama: dal-tabani agac 252/252 md5 birebir, `--test-tags /matiamobility_purchase` → 27 test 0 failed + 0 error (pp-03 12/12 + duzeltmeli `test_list_view` + oversupply/multi). Graceful stop; scratch DB/tmp/log temizlendi.
- Kod degisikligi (test + CI workflow; schema yok), commit + push edildi. Prod'da modul upgrade gerekmez.
- Stok hareketi test-amacli (scratch DB drop edildi); 15'e yazma yok, prod'a yazma yok.

## pp-03 Tahmini fiyat `price_unit` pin'i (2026-11-26, yayinda main=`2af247c`)

- Is (kullanici, onayli): PO 0/tahmini fiyatla onaylanir, mal kabul fiyatsiz gecer; alan karari `price_unit` tasir (ayri alan yok).
- Kapsam: SADECE test (`matiamobility_purchase/tests/test_pp03_estimated_price.py` 12 test + `__init__` import; davranis degisikligi YOK, bump YOK). Review 3 tur temiz (B1/B2/B3 + teshis 1-4 kapandi).
- CI kotasi (billing) yuzunden GitHub Actions HIC BASLAMADI; onayli yedekle staging sunucusunda manuel kosum: md5 birebir agac (251/251), RUN1 214 test 0 failed + 12 pre-existing qc error, RUN2 purchase 27 testte pp-03 12/12 YESIL (tek kirmizi pre-existing `test_list_view`, ayri bilet).
- Entegrasyon: `pp03-integrate` worktree'de main `0a3f986` + fast-forward `2af247c`, kapilar merge-SHA'da tekrar yesil (py/lint/bump/error-log), push main; dal (local+remote) + worktree'ler temizlendi.
- Kod degisikligi (schema yok), commit + push edildi. Prod'da modul upgrade gerekmez.
- Stok hareketi test-amacli (staging scratch DB'ler drop edildi); 15'e yazma yok, prod'a yazma yok.

## Fiyat-sonrasi maliyet pp-01 olcumleri + CI kotasi (2026-11-25/26, arastirma/olcum)

- pp-01 KAPANDI: 19.0 CE'de derin geriye-donuk cozum YOK; 18.0 `product_cost_price_avco_sync`/`purchase_stock_cost_update` 19.0'a migrate EDILMEMEME (katman mimarisi olu, port=yeniden yazim). `purchase_stock_price_unit_sync` (19.0.1.0.0, AGPL-3, depends `purchase_stock`) yalniz done hareketi PO fiyatiyla esitler — 5. OCA modulu olarak baglanabilir; Viindoo OPL-1 disari.
- Staging kanitlari (TR, company 1): fiyat 0/tahmini ile PO confirm + IN validate BLOKSUZ; fatura posted sonrasi hareket `value` OTOMATIK duzelir (`price_unit` donmus baz kalir); MO-LC finished-only + cift-sayim yok; done-LC iptali reddedilir; NCR internal sayima dahil; phantom patlamasinda ekstra dogrudan tuketen MO'ya. Kapanis girisi = server-action 460 `_cron_post_stock_valuation`, KOSULMADI.
- Kritik: LC validate'te kalan-orani temiz vakada tutuyor ama karisik tarihte basit formul CURUTULDU (~0.444 gozlendi, beklenen 0.8) → pp-05 "olc, tahmin etme" zorunlu.
- 19.0 tuzaklari: `remaining_qty` search'te `>` desteklemez (client-side filtre); `purchase.order.line.product_uom` YOK (`product_uom_id`); `product.product.detailed_type` YOK (`type`+`is_storable`); `hard_lock_date` MEVCUT (onceki "YOK" notu yanlisti, plan duzeltildi); LC satir modeli `stock.valuation.adjustment.lines`.
- CI kotasi: `workflow_dispatch` run 45701488457'de 3 job da HIC BASLAMADI (billing/spending-limit). Kod hatasi degil; onayli yedek = staging sunucusunda `/tmp/ci-manual-*` + gecici DB + CI komutunun aynisi + kosum sonrasi temizlik. Bu kip pp-03'ten itibaren tum biletlerde kullanilacak (GitHub kredisi duzeltilene dek).
- Staging artiklari: `PP01-TEST` + `PP01E-` kayitlari, 2 adet @0 stok kirliligi duruyor (sonraki olcumler bilmeli). Stok hareketi uretim-degil-test amacli; 15'e yazma yok, prod'a yazma yok.

## Sirketler arasi transfer SO->PO'ya gecti, wizard silindi (2026-11-26, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): TR'de SO acip musteri olarak US secilip onaylaninca US tarafinda PO olusmasi; Operasyonlar menusundeki "Sirket Transferi Baslat" aksiyonu ve penceresi kalksin; SO onayindaki OUT'ta secilen lot/seri US tarafinda IN'e tasinsin; OUT onaylanmadan bagli IN validate edilemesin.
- Kararlar (5 soru-cevap): yalniz SO->PO (cift tarafli: TR->US ve US->TR ayni kural); wizard kodu tamamen silindi; karsi PO taslak + elle onay; IN blok sert (UserError); fiyat SO'dan aynen (`price_unit` + `discount`, ayni para birimi).
- Kapsam (`matiamobility_intercompany` 19.0.1.2.2 -> 19.0.1.3.0, schema var): YENI `sale.order.x_intercompany_purchase_id` + `purchase.order.x_intercompany_sale_id` (stored, readonly); `action_confirm` SO'dan taslak PO acar (`ref_company_ids` eslesmesi; OCA-uretimlerde ve cift tiklamada skip); PO `_inter_company_create_sale_order` bagli PO'da mevcut SO'yu doner (cift SO yok); PO satir fiyat-senkrunu bizim PO'larda devre disi (SO kaynaktir, uzerine yazmaz); picking: teslimat tespiti iki bagla da calisir + urun-bazli satir eslesmesi (yeni yonde `auto_purchase_line_id` yok) + IN `_action_done` girisinde OUT-done kontrolu (hic done teslimat yoksa blok); wizard model/view/CSV/menu silindi; `tr.po` wizard kayitlari dustu, 6 yeni mesaj EN+TR; YENI `tests/test_intercompany_so_to_po.py` (4 test: olusturma+fiyat, normal musteride yok, cift-olusturma yok, IN blok).
- OCA notu (19.0 kati): `purchase_sale_inter_company` 19.0 yalniz PO->SO bilir; SO->PO OCA modulu 19.0'da YOK (18.0 PR merge'suz). Bu yuzden SO->PO bu modulde yazildi; OCA bagimliligi `auto_*` alanlari icin durur. Kurulum: iki sirkette de `so_from_po = False` (kod yedegi var, config asil).
- Kapi: `lint_i18n --strict` 0/0, py_compile OK, XML 3/3 OK, `check_manifest_bump` temiz. Stored alan 2 YENI (pencere kurali: push+upgrade pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi TR SO->US taslak PO + OUT lot->IN lot + OUT-oncesiz IN blok teyidi (TR/EN), sonra prod Apps > matiamobility_intercompany > Upgrade (manuel, ayri onayli).

## Sirketler arasi fiyatta SO->PO otomatik takip (2026-11-26, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): SO'da fiyat guncellenince taslak PO'daki fiyat da otomatik guncellensin.
- Kapsam (`matiamobility_intercompany` 19.0.1.3.0 -> 19.0.1.3.1, schema var): YENI `purchase.order.line.x_intercompany_sale_line_id` (stored, satir 1:1 eslesme; ayni urun birkac satirda olsa dogru satir bulunur); SO `write` sonrasi `price_unit`/`discount` taslak/RFQ PO'ya aynen yazilir (sudo, para birimi esitse); onayli PO fiyatini korur + saticiya hatirlatma duser; senkron savepoint'li, satis yazimini asla bozmaz; PO->SO OCA senkronu bizim PO'larda zaten devre disi oldugu icin dongu yok. Yeni kullanici metni YOK (mevcut msgid'ler yeniden kullanildi). YENI 2 test (taslakta guncellenir / onaylida korunur).
- Kapi: `lint_i18n --strict` 0/0, py_compile OK, `check_manifest_bump` temiz. Stored alan 1 YENI (pencere kurali: push+upgrade pes pese). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi SO fiyat degisikliginde taslak PO'nun guncellendigi + onayli PO'nun korunup hatirlatma dustugu teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## OUT-once-PO-sonra sirasi: IN geriye donuk doluyor (2026-11-26, kodlandi - CI/push bekliyor)

- Ariza (kullanici, staging, onayli arastirma): `WHUS/IN/26-00014` bosta kalmisti; OUT `WHTR/OUT/26-00017` lot `bbb` ile `done` olmus ama IN'e satir gelmemisti. Olcum (staging salt-okunur psql): OUT 13:05:09'da `done`, PO 13:05:18'de confirm (9 sn sonra) -> senkron aninda acik IN yokmus, `UserError` + OUT uzerinde uyari aktivitesi. Ayrica aktivitedeki PO adi bostu (`_notify` yalniz eski `auto_purchase_order_id` bagina bakiyordu).
- Kok neden (akis sirasi, kod eksigi): senkron yalniz OUT-validate aninda teslimat->giris yonunde calisiyordu; OUT once giderse doldurulacak fis henuz yoktu.
- Duzeltme (`matiamobility_intercompany` 19.0.1.3.1 -> 19.0.1.3.2, schema YOK): (1) `purchase.button_confirm` sonrasi acik IN, bitmis bagli OUT'lardan ceker (`_pull_intercompany_from_done_deliveries`; eslesme/hatalar mevcut `_fill` + aktivite yoluyla, satis yazimini/confirm'i asla bozmaz); (2) `_notify` yeni bagi da cozuyor (bos PO adi kapandi); (3) `migrations/19.0.1.3.2/post-migrate.py` ayni cekmeyle takili acik IN'leri upgrade'de toplar (26-00014 dahil; teslimati bitmemis IN'lere dokunmaz). Yeni test `test_out_first_then_po_confirm_fills_receipt` (lot'lu OUT-once akisi uctan-uca).
- Kapi: `lint_i18n --strict` 0/0 (yeni kullanici metni YOK), py_compile OK, `check_manifest_bump` temiz. Stok hareketi test-disi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` (migration 26-00014'u doldurur) sonrasi IN'de `bbb` lotu + OUT'taki uyari aktivitesinin kapandigi teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## Satir-eslesme hatasi: `move_ids` AttributeError (2026-11-26, kodlandi - CI/push bekliyor)

- Ariza (kullanici, staging): `WHTR/OUT/26-00018` done, `WHUS/IN/26-00015` bosta; IN'deki aktivite: `[P3CPPG21] ...: 'stock.move' object has no attribute 'move_ids'`. OUT yine PO-confirm'den once gitmis (15:06:48 vs 15:06:52), yani cekme yolu calismis ama satir eslesmesinde patlamis. Onceki `26-00014` de ayni sebeple bosta kalmis (3.2 migrasyonu da ayni hataya carpmis).
- Kok neden (kod): `_get_intercompany_purchase_line` yeni yonde fis *hareketini* donuyordu, cagiran `purchase_line.move_ids` okuyunca `AttributeError` veriyordu. Yani SO->PO yonunde lot kopyasi HIC calismamis.
- Duzeltme (`matiamobility_intercompany` 19.0.1.3.2 -> 19.0.1.3.3, schema YOK): helper artik satin alma *satirini* doner (once `x_intercompany_sale_line_id` birebir, yoksa urun eslesmesi; legacy `auto_purchase_line_id` kolu aynen). Ayni cekme+migrasyon deseniyle takili IN'ler upgrade'de dolar (26-00014 + 26-00015). Mevcut `test_out_first_then_po_confirm_fills_receipt` bu dali kapsar.
- Kapi: `lint_i18n --strict` 0/0 (yeni kullanici metni YOK), py_compile OK, `check_manifest_bump` temiz. Stok hareketi test-disi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` (3.3 migrasyonu iki IN'i de doldurur) sonrasi IN hareketlerinde lot + eslesme + uyari aktivite kapanisi teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## Taslak PO'da uyarı sustu (2026-11-26, kodlandi - CI/push bekliyor)

- Soru (kullanici, onayli): OUT onaylanmadan PO olusmasa daha mi saglikli olur (chatter'daki not gorunmesin)? Karar: PO erken gelsin (alici önden gorur, paralel yurutur), ama PO taslakken uyarı dusmesin. Gerekce: normal sira (PO-onay -> OUT) zaten sessiz doluyor; OUT-once sira da cekmeyle sessiz cozuluyor; geriye kalan tek gurultu taslak-PO uyarisiydi.
- Duzeltme (`matiamobility_intercompany` 19.0.1.3.3 -> 19.0.1.3.4, schema YOK): acik IN yoksa ve PO henuz `purchase` degilse sessiz don (log info), yalniz onayli PO'da fis yoksa uyar. Test `test_out_first_then_po_confirm_fills_receipt` taslak sessizligi de denetler.
- Kapi: `lint_i18n --strict` 0/0 (yeni kullanici metni YOK), py_compile OK, `check_manifest_bump` temiz. Stok hareketi test-disi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> staging otomatik `-u` sonrasi OUT-once akisinda PO chatter'inda uyari cikmadigi + IN'in doldugu teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## Satir ekleme/silme/miktar da aynalaniyor (2026-11-26, kodlandi - CI/push bekliyor)

- Is (kullanici, onayli): onay sonrasi SO'ya eklenen urun PO'ya yansimiyordu; fiyat gibi satir ekleme/cikarma ve miktar degisikligi de aynen yansimali.
- Duzeltme (`matiamobility_intercompany` 19.0.1.3.4 -> 19.0.1.3.5, schema YOK): (1) `create` sonrasi yeni satir taslak/RFQ PO'ya eklenir (urun/miktar/fiyat/indirim + satir bagi; onayli PO'da hatirlatma); (2) `unlink` taslak PO satirini dusurur (onaylida hatirlatma; yeni msgid EN+TR); (3) `write` senkronu miktar (`product_uom_qty` -> `product_qty`) ve urun (`product_id` + ad) kapsar. Hepsi savepoint'li, satis yazim/silmesini asla bozmaz; dongu yok (PO yazimi SKIP flag'li).
- Test: 6 yeni (draft'a ekleme/silme/miktar/urun + onayliya ekleme/silme korumasi). Kapi: `lint_i18n --strict` 0/0, py_compile OK, `check_manifest_bump` temiz. Stok hareketi test-disi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> staging otomatik `-u` sonrasi SO'ya satir ekleme/silme/miktar degisiminin taslak PO'ya dustugu + onayli PO'nun korunup hatirlatma dustugu teyidi (TR/EN), sonra prod Upgrade (manuel, ayri onayli).

## Iptal satirlarinda kalan `picked` dogrulamayi sessizce no-op yapiyordu (2026-12-08, kodlandi - CI bekleniyor)

- Ariza (kullanici, prod): `WHTR/RES/26-00429` uzerinde miktar girilip "On Teslimat Olustur" onaylaninca hicbir sey olmuyordu: durum `assigned` kaliyor, backorder olusmuyor, sadece picking'e `date_done` yaziliyordu (HTTP 200, ~0.01 sn, sifir yazma).
- Kok neden (cekirdek-kanitli, prod log + DB): Odoo 19 yalniz `picked` satirlari dogrular; `_pre_action_done_hook` acik satir isaretli degilse `picking.move_ids.picked = True` yazar ve bu yazim `cancel` durumundaki hareketlere de dokunur. `_compute_picked` cancel'i atladigi icin bayrak kalici kalir (`_action_cancel` temizler, sonraki validate yeniden yazar). Sonraki dogrulamada `has_pick` true gorunur, cekirdek auto-pick atlanir, kullanicinin girdigi satir `picked=false` kalir -> `moves_todo` bos -> satir done olmaz, backorder olusmaz. Kanit: picking 199'da 12 iptal satiri `picked=true` (2 Aralik fazla gonderim duzeltmesi); ayni gun 06:48'de sorunsuz bolunen 238'de 0 iptal satiri.
- Duzeltme (`matiamobility_inventory` 19.0.1.2.16 -> 2.17, SADECE 4 dosya + plan): YENI `_matia_clear_cancelled_picks` (yalniz `state == 'cancel' and picked`) + `button_validate` override'i dogrulama basinda cagirir; zehirlenmis pickingler ek veri yazimi olmadan kendini onarir, acik satirlarin secimi korunur. Yeni kullanici metni YOK -> `tr.po` degismedi.
- Test: YENI `tests/test_picked_cancel_guard.py` (3 test: yalniz-iptal temizligi, zehirli pickingde uctan uca 5 done + 5 backorder, duz akista davranis ayni).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stored alan YOK (pencere riski yok) ama kod degisikligi icin bump verildi (staging otomatik `-u`). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik `-u` sonrasi 26-00429'da miktar + On Teslimat'in 5 adedi Subcontracting'e gecirip kalan 30'u backorder'a dusurdugu teyidi (TR/EN), sonra prod Apps > matiamobility_inventory > Upgrade (manuel, ayri onayli).

## Form ici liste limiti 40 -> 200 (2026-12-08, kodlandi - CI bekliyor)

- Is (kullanici, onayli): transfer emirlerindeki satir listesi 40'ta kesiliyordu (orn. WHTR/RES/26-00445 62 satir); MO bilesen listesindeki limit (200) transferlere ve PO satirlarina da uygulanacak.
- Kok neden (cekirdek-kanitli, prod web kaynagi): gomulu x2many listelerinde <list> etiketinde limit yoksa web katmani 40'a dusuruyor (web/static/src/views/fields/field.js: limit: archInfo.limit || 40). stock.view_picking_form icindeki move_ids listesi ve purchase.purchase_order_form icindeki order_line listesi limitsizdi. "Sinirsiz" desteklenmiyor (limit=0 da 40'a duser).
- Duzeltme (matiamobility_inventory 19.0.1.2.17 -> 2.18 + matiamobility_purchase 19.0.1.9.9 -> 9.10, SADECE 4 dosya): iki yeni inherit view - stock.view_picking_form -> //field[@name='move_ids']/list limit=200, purchase.purchase_order_form -> //field[@name='order_line']/list limit=200 (MO move_raw_ids ile ayni deger). Yeni kullanici metni YOK -> i18n/tr.po degismedi. Stored alan YOK.
- Kapi: XML parse OK, lint_i18n --strict 0/0, check_manifest_bump temiz, lint_error_log temiz. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: push -> CI yesili -> staging otomatik -u sonrasi 62 satirlik transferde listenin tam gorunumu + PO formunda 40 ustu satir teyidi (TR/EN), sonra prod Apps Upgrade (manuel, ayri onayli).

## pp-05 derin maliyet duzeltme: plan + iskelet + ilk test dongusu (2026-11-26, kodlandi - CI/staging orchestrator'da)

- Is (bilet `pp-05-derin-maliyet-duzeltme`, dali `feat/pp-05-derin-maliyet` @ `6dcb3b3` tabanli worktree): PO'da "Fiyati isle" (`Process Price`) butonu; fark havuzu (d x net alinan) pp-04 helper'larindan yeniden kullanilir (kopya YOK), receipt LC (TAM havuz, `by_quantity`) + MO LC'ler (B; `by_quantity`, yan-urun `by_current_cost_price` + `cost_share`) + C seviyesi (tuketilen B x birim ekstra); cap A>B>C + `visited_mo_ids`; tek Onayla receipt->B->C sirali validate (TEK transaction, commit YOK); idempotent (iki oneekli booked okuma).
- Kapsam (`matiamobility_purchase` 19.0.1.9.9 -> 9.10, schema YOK): YENI `models/purchase_deep_cost.py` (`action_process_price` + on-kosullar + FIFO yuruyus + LC ureticiler + chatter) + YENI `models/purchase_deep_cost_math.py` (odoo'suz saf matematik: kurus-en-buyuk-paya, taban-sigdirma, etiket kur/coz, agirlikli ortalama) + `models/purchase_price_correction.py` (2 genelleme: `_pp04_booked_pool` iki onek sayar + PO-fiyat yazimi `_pp04_write_line_prices` helper'a cikti, pp-04+pp-05 ortak kullanir) + view'da `Process Price` butonu + `i18n/tr.po` 16 kayit EN+TR + YENI `tests/test_pp05_deep_cost.py` (11 test: zincir/kesim/Ton-Kg/iade-ters/sifir-alti/acik-MO/unbuild/idempotent/pp-04-once/TR-guard) + `plans/pp-05-derin-maliyet.md`.
- On-kosul alan adlari odoo-reference 19.0 ile dogrulandi (`res.company`: `anglo_saxon_accounting`, kilit tarihleri, `_get_user_fiscal_lock_date`; `product.category`: `property_cost_method`/`property_valuation` (`periodic`/`real_time`); `stock.landed.cost`: `target_model`/`mrp_production_ids`/`description`; `stock.move`/`mrp.production` alanlari; `uom.product_uom_ton` xmlid mevcut).
- Kapi (yerel, hepsi YESIL): matematik `python` ile red/green (tum assertler gecti); py_compile OK; XML parse OK; `lint_i18n --strict` 0/0 (2 uyari kapatildi: po'daki "Deep cascade"->"Deep price cascade" + uydurma tek-placeholder msgid kaldirildi); `check_manifest_bump` temiz; `lint_error_log` temiz; `git diff --check` temiz.
- Odoo runtime DOGRULANAMADI (bu oturumda MCP/live-erisim yok): 11 test + kilit/LC/maliyet davranislari staging kosusunda orchestrator tarafindan deger-kanitlanacak. Aciklar `plans/pp-05-derin-maliyet.md` sonunda (O1-O3): `_get_user_fiscal_lock_date` imzasi + `target_model=mfg` + `by_current_cost_price` staging teyidi; pp-04 covered mesaji pp-05 sonrasi; fason SBC deseni.
- Push edilmedi: orchestrator karari bekler (devam: CI/staging deger-kaniti + merge).

## pp-05 review duzeltme turu: 4 BLOCKING + 2 polish kapandi (2026-11-26, kodlandi - CI/staging orchestrator'da)

- Kapsam (dali `feat/pp-05-derin-maliyet`, HEAD `7fd42ac` uzerine, schema YOK, bump 9.10->9.11): B1 `_pp05_build_plan` toplulastirma — tuketim satir uretiminden ONCE `(mo_id, product_id[, lot_id])` anahtariyla toplanir (qty+pool; lot = en buyuk katki veya lot-takipte alt-satir); guard `(mo_id, product_id)` + stage-basi ayri set (visited yalniz stage'ler arasi, elmas zincirde MO hem B hem C olabilir). B2 `_pp04_booked_pool` cost-line adi `want_names` setiyle (EN literal + `_(...)` cevrilmis) — TR UI'da uretilen satirlar artik gorunur. B3 sayim-eksigi once `old_stock`, artan `layer_left`'ten duser (clamp ≥ 0). B4 `_pp05_b_consumption` A seviyesini aynalar: `since` oncesi B stoku reconstruct (`_pp05_stock_before` yeniden kullanilir) + FIFO ile ye, yalniz kalani ata; ortak `_pp05_fetch_moves` helper (iki yuruyus ayni deseni kullanir). P1 olu kod silindi (`split_largest_remainder` + `weighted_average` — kullanim yok; karar: SIL, LC-basina-tek-satir yuvarlamayi baypas eder, B-orani inline hesaplanir). P2 `models/__init__.py` 5. satir kaldirildi (submodule importu `purchase_deep_cost` icinden geliyor).
- Test: 3 yeni (11 byproduct `by_current_cost_price` + 12 lot-takip B ureten-lot eslesmesi + 13 cok-satirli-tek-MO 200 = B1 regresyonu; eski kodda 100 cikardi). pp-04 regresyonu yerelde KOSULAMADI (Odoo runtime yok) — staging kosusunda orchestrator bakacak.
- Kapi: py_compile OK, math `python` green, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (bump 9.11, staging otomatik `-u` tetikler), `lint_error_log` temiz, `git diff --check` temiz.
- Push edilmedi: orchestrator karari bekler.

## pp-05 3. tur: MO basina tek LC (2026-11-26, kodlandi - CI/staging orchestrator'da)

- BLOCKING (takip-review): `_pp05_execute_plan` satir-basina LC uretiyordu; iki urunlu MO -> 2 LC (bilet "MO basina tek LC" ihlali; `test_13` kirmizi).
- Fix (`matiamobility_purchase` 9.11 SABIT, schema YOK): execute'da B/C satirlari MO basina gruplanir (`groups_b/groups_c`, insertion-order'li dict); `_pp05_make_mo_lc(rows, ...)` tek LC acar, urun-basina ayri cost line (urun-pinli ad aynen; `_pp05_mo_booked` cost-line seviyesinde eslesir, idempotency bozulmaz); split MO basina tek (`_pp05_split_for_mo` aynen); sifir-taban cizgilerde sirayla uygulanir (toplam tabani delemez). `test_13` B assertion'i toplam-bazli guncellendi (tek LC + 2 satir: 100+100=200; `[:1]==200` tek-satir varsayimiydi, cok-urunlu LC'de aritmetik olarak mumkun degil — niyet korunur: pay kaybi yok). Receipt assertion `[1000.0, 1000.0]` aynen.
- Kapi: py_compile OK, `lint_i18n --strict` 0/0 (yeni msgid YOK), `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: schema/migration YOK, yalniz metot govdesi + test; 9.11 sabit), `lint_error_log` temiz, `git diff --check` temiz.
- Staging notu: registry/data degisikligi YOK (saf Python) — kod pull + restart yeterli, `-u` gerekmez.
- Push edilmedi: orchestrator karari bekler.

## pp-05 4. tur: `_finish_mo` sihirbaz duvari (2026-11-26, kodlandi - staging orchestrator'da)

- Ariza (staging): 13 pp-05 testinden 11'i `button_mark_done` sonrasi MO `to_close`'da kaliyordu (`'to_close' != 'done'`). Uretim kodu MO tamamlamaya dokunmuyor (sadece okur).
- Kok neden (kod-kanitli): `matiamobility_manufacturing.button_mark_done` override'i (`mrp_production.py:564`) tekil sirket-ici MO'da cekirdek kapatma yerine kontrollu uretim sihirbazini aciyor; test helper'i action dict alip MO'yu acik birakiyordu.
- Fix (SADECE `tests/test_pp05_deep_cost.py`, uretim kodu YOK): `_finish_mo` + test_12 ouline `with_context(skip_produce_wizard=True).button_mark_done()` ile cekirdek tamamlamaya alindi (override'in kendi bypass'i, satir 588; modulun multi-select testi ayni standart akisin testte tamamlardigini kanitlar). Sihirbaz kullanici yolu aynen durur.
- Faz etiketi karari: DEGISTIRILMEDI (`post_install + matiamobility_purchase` aynen). Gerekce: pp-04 birebir ayni etiketle FINAL-5'te cift-kosumsuz 18/18 yesil; kanitsiz `-at_install` repo konvansiyonunu bozar. test_04 faz-2 ERROR surerse orchestrator traceback'i getirsin — birincil supheli: negatif receipt LC'nin `button_validate`'i (pp-05 negatifleri aninda validate eder; uzman C2 "gecer" diyor, hakem staging).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (SKIP'siz: tests/ degisikligi schema sayilmaz, 9.11 sabit), `lint_error_log` temiz, `git diff --check` temiz. TDD kirmizi staging loguyla kuruldu (11x wall); yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 5. tur: `mrp_landed_costs` depends eksikligi (2026-11-26, kodlandi - staging orchestrator'da)

- Ariza (staging, `KeyError`): `stock.landed.cost` uzerinde `mrp_production_ids` alani YOK; pp-05 MO-hedefli LC uretemiyor. Kok neden: alan cekirdek `stock_landed_costs`'ten DEGIL `mrp_landed_costs` modulunden geliyor (staging'de kurulu oldugu icin pp-01 olcumu gormus); ne modul depends'inde vardi ne test `-i` listesinde.
- Fix (SADECE `__manifest__.py`): depends += `mrp_landed_costs` (`stock_landed_costs` yaninda) + bump 19.0.1.9.11 -> 19.0.1.9.12 (depends degisikligi registry'yi etkiler, staging otomatik `-u` tetiklesin; schema YOK, pencere riski yok).
- CE-mevcudiyet kaniti (canli DB'ye bakilmadi, MCP yok): odoo19-core reference (19.0 CE kaynagindan) `mrp_landed_costs — Landed Costs On MO` modulunu listeler (depends: `stock_landed_costs, mrp`; `stock.landed.cost`'a `target_model` + `mrp_production_ids` ekler) + plan §9.1'de prod'da `installed` teyitli. Canli `ir.module.module` salt-okunur teyidi orchestrator'da.
- Dogrulama beklentisi (kosulmadi): depends'e eklenince `-i` kurulumda `mrp_landed_costs` OTOMATIK kurulur -> `mrp_production_ids` alani gelir -> `_pp05_mo_booked` search'i calisir. Yerel kanit: manifest AST parse + depends sirasi (`mrp_landed_costs`/`stock_landed_costs` bitisik) OK.
- Kapi: AST parse OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (SKIP'siz, bump var), `lint_error_log` temiz, `git diff --check` temiz.
- Push edilmedi: orchestrator karari bekler.

## pp-05 6. tur: staging 3 bulgu (2026-11-26, kodlandi - staging orchestrator'da)

- (1) Anglo gate: fixture sirketinde `anglo_saxon_accounting` acik (scratch default) tum testleri blokluyordu. Fix: setUpClass'ta pinlendi (`anglo_saxon_accounting=False`; gercek TR sirkette kapali — pp-01 kanitli).
- (2) test_03 `ValueError: Invalid field 'uom_po_id'`: Odoo 19 `product.product/template`'ten `uom_po_id`'yi KALDIRDI (repo error-log 2026-11-09 deseni + odoo-functional "no `uom_po_id`" hukmu); 19 mekanizmasi satir-seviyesi UoM (`product_uom_id`) + ceviri. Fix: write'tan `uom_po_id` dustu (`uom_id` -> kg aynen; taze fixture, islem yok).
- (3) Idempotency raise KALSIN (karar, pp-04 ile tutarli): ikinci kosu `UserError("...already match...")` bilgi mesaji degil, sozlesme. Kilit: test_08 `assertRaisesRegex(..., "already match")`'e yukseltildi + test_09'a ikinci-kosu blogu eklendi (raise + LC sayisi sabit). Dosyadaki "test_09" test_08'in idempotency kilidiydi; simdi ikisi de kilitli.
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz (SKIP'siz: yalniz tests/, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi staging loguyla kurulu; yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 7. tur: kesim + listeleme + unbuild + guard (2026-11-26, kodlandi - staging orchestrator'da)

- (1) Kesim: `po_line.move_ids` ayni urunun bagsiz fislerini de iceriyor (hata imzasi `[3,4]` yalniz boyle mumkun: `since` eski fisten aliniyordu) + ayni-saniye baglarinda id sirasi belirsizdi. Fix: receipt kumesine dogrudan `purchase_line_id` pini + (date, id) tie-break (`is_after_cutoff`, saf-math; reconstruction ve yuruyus AYNI kumeyi okur).
- (2) Acik-MO listesi: sifir-tuketimli acik MO'lar `qty<=0` dalinda gorunmezdi (siniflandirma qty'den ONCE olmali). Fix: MO siniflandirmasi (`_pp05_prefetch_consumers` ile tek seferde isitilmis state/unbuild) qty kontrolunden once; ayni desen B-seviyesine de uygulandi.
- (3) Unbuild: test baglantisiz (orphan) unbuild aciyordu; `mo_id` MO<->unbuild arasindaki TEK bag (19.0 reference: required degil, settable) ve gercek akis (MO-form Unbuild) onu kurar. Fix: test `mo_id` baglar (uretim guard'i aynen dogru calisiyordu). Urun/lot eslemeli fuzzy alternatif bilerek REDDEDILDI (asiri-dislamaya yol acar).
- (4) pp-04/pp-05 etkilesimi: atan guard pp-05'in kendi bos-delta raise'iydi (pp-04 degil). Fix: receipt-booked artik MO bacaklarini bloklamaz (build_plan'da delta; covered bayragi); raise YALNIZ hicbir sey uretilmeyip her katman booked ise (idempotent re-run). Secenek (a)/(b) yerine mimari karsilik: guard receipt-kapsamina indi, MO bacaklari guard'siz ilerler. pp-04 dosyasina DOKUNULMADI (test_12/17 aynen).
- Kapi: py_compile OK, math cutoff green (yerel), `lint_i18n --strict` 0/0, `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz metot govdesi + test, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi staging loglariyla kuruldu; yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 8. tur: `search_read` `date` eksigi (2026-11-26, kodlandi - staging orchestrator'da)

- Ariza (staging, 12/12 kirmizi): `_pp05_stock_before:615` (`move["date"]`) -> `KeyError: 'date'`. FIFO `search_read` cagrisi `date` alanini donmuyordu (fields listesinde yoktu; `order="date, id"` siralama okumayi getirmez).
- Fix (SADECE `models/purchase_deep_cost.py`): iki `stock.move` `search_read` fields listesine `date` eklendi (`_pp05_fetch_moves` + `_pp05_stock_before`).
- Tam tarama (AST ile, 3 cagri): fetch `[date, product_uom, quantity, raw_material_production_id, scrap_id, origin_returned_move_id, is_inventory, location_id, location_dest_id]` — yuruyusteki 9 erisim + prefetch + `_pp05_to_stock_uom` + `is_after_cutoff` tamam; stock_before `[date, product_uom, quantity, location_id, location_dest_id, is_inventory, origin_returned_move_id]` — 6 erisim tamam; move.line `[lot_id, quantity]` — tek erisim tamam. `id` search_read'de otomatik gelir. `scrap_id` fetch'te durur (hurda, `inventory`-usage konuma giden akista kayitsiz tuketim olarak islenir — davranis degisikligi yok).
- Kapi: py_compile OK, AST fields-audit OK, `lint_i18n --strict` 0/0, `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz fields listesi, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi staging loguyla kuruldu (12x KeyError); yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 9. tur: kesim olcutu id-sirasi (2026-11-26, kodlandi - staging orchestrator'da)

- Kok neden (kanitli cikarim): `stock.move.date` PLANLANAN tarihtir, icra sirasi DEGIL. Datetime kesim iki turda zit yonde patladi (6. tur: eski MO dahil [3,4]; 7. tur: walk tam bos []): planlanan tarih fiiliyattan once de sonra da olabiliyor. Receipt `date_done` (gercek) ile move `date` (plan) kiyaslanamaz.
- Fix: kesim olcutu olusturma sirasi (`id`) — bu akislarda id == fiziksel sira. `_pp05_fetch_moves(product, first_id)` + `_pp05_stock_before(product, uom, first_id)`: domain `id >= first_id`, sira `id`; reconstruction ve yuruyus AYNI kumeyi okur. A-seviyesi: first = min receipt move id; B-seviyesi: min uretim cikti move id (`out_ids`). `since`/datetime yuruyus yolundan tamamen cikti; `is_after_cutoff` silindi (olu kod).
- test_07 sozlesme duzeltmesi: unbuild'li MO + bos remainder = kitaplanacak LN yok -> `True` + "nothing to book" chatter doner (eski `result["domain"]` beklentisi yanlisti).
- Sinir (kayitli): fason-negatif-stok akisinda fişten once tuketim (id kucuk) yuruyuse girmez; planin "kesim mal kabul tarihidir" kuraliyla tutarli.
- Kapi: py_compile OK, math green (helper kaldirildi, kalanlar intact), `lint_i18n --strict` 0/0, `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz yuruyus mantigi + test, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi staging kaniti + muhakeme; yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 9. tur: acik-MO gorunurlugu (2026-11-26, kodlandi - staging orchestrator'da)

- Ariza (staging, 89 testte tek kirmizi): fonksiyon dogru (acik MO'ya LC yok) ama chatter acik-MO adlarini icermiyordu.
- Kok neden: acik MO'nun hamleleri `done` degil; fetch `state == done` oldugu icin yuruyus onlari hic gormuyordu (siniflandirma-once-qty deseni yetmezdi).
- Fix (`_pp05_fetch_moves` domaini `not in (draft, cancel)`): done hamleler miktar matematigini surdurur (done qty tasiyan tek kaynak); acik hamleler qty=0 ile yalniz siniflandirmaya girer (acik/unbuild listesi). Davranis degisikligi YOK: atif/katman matematigi ayni, cancel/draft MO'lar listeye girmez.
- Mesaj: mevcut "Open MOs" bolumu genisletildi — "kapanista guncel maliyeti otomatik alir" anlami eklendi (plan §7: acik MO'lar kapanista guncel degeri otomatik alir). Yeni msgid + TR + occurrence (eski msgid dustu, stale yok).
- Tutarlilik mikro-duzeltmesi: eski-stok yeme siniflandirmadan ONCE (A + B yuruyusu); kismi-tuketimli acik MO'nun done kismi reconstruction ile ayni kumeyi okur.
- Kapi: py_compile OK, `lint_i18n --strict` 0/0, `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz yuruyus + mesaj, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. test_06 formati karsilanir (isim chatter'da); yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 9. tur: bill-posting otomatik duzeltmesi (2026-11-26, staging kanitli - kodlandi, staging orchestrator'da)

- Olcum (scratch DB `ci_manual_pp05g`, salt-okunur): fatura post'u receipt hareketlerini 1000 -> 2000'e cekiyor (cekirdek `_set_value`, bill post hook'unda; OCA degil — `purchase_stock_price_unit_sync` kurulu DEGIL). Zincir: receipt LC 1000 + B 200 + C 200 = booked 1400 != havuz 1000; A=300 (olculen 3 kayit tutarli: 8 kalan @300), B=544.44 (tuketilen 1 A'nin 244.44 degeri: 8@300+10@100 ortalamasi + LC10 100), C=600. COZUM: receipt bacagi donmus bazdan netler.
- Fix (SADECE `purchase_deep_cost.py` + testler; pp-04'e DOKUNULMADI): (1) YENI `_pp05_layer_auto` (pinned receipt moves: live - frozen - done LC adjustments; upward-only; refund'da 0) + `receipt_delta = pool - auto - embedded - ppv_booked` (negatif + booked => skip, reversal yok); embedded = (gercek - tuketim Maliyeti) x qty (B/C payi degismedi, sadece C orani + receipt embedded kullanir); B-skip: ciktisi kalmayan MO'ya LC yok (phantom kayit yok; C orani sha-re'lerden bagimsiz calisir). (2) Invaryant kod+docstring'de: pool == auto + embedded + receipt + ppv_booked.
- B=544.44 aciklamasi: fatura-sonrasi tuketim gercek fiyattan (@200) kaydedildigi icin B tabani zaten dogruydu (444.44 = 244.44 A + 200 A2); uzerine frozen +100 (LC10) eklendi. C ayni: taban 400 (dogru) + 200 = 600. Fazla kayit, eksik degil: B/C bacagi frozen payi aynen yazar (round-3/9 testleri korunur); receipt bacagi netler.
- Testler (11 yeni/guncel kilit): test_01 bill-oncesi (True + 0 LC + A 200 + C 400 + auto 1000 + invaryant); test_03/06 True + deger + chatter (receipt yok); test_12 bill-sonrasi siraya alindi; test_13 receipt beklentisi kaldirildi (B 2-satir aynen); test_14 YENI (bill-sonrasi tasarim akisi: receipt 0 + B yok + C 200 + A/C degerleri + invaryant 1000=800+200+0). test_04-po2 upward-clamp ile guvende (drop tam iade eder); refund guard test_04-po1'i korur.
- Kapi: py_compile OK, `lint_i18n --strict` 0/0 (1 yeni msgid EN+TR + occurrence), `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz mantik + test, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi: staging log + zincir DB; yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## pp-05 10. tur: B bacagi embedded paya gecti (2026-11-26, kodlandi - staging orchestrator'da)

- BLOCKING (takip-review): B bacagi frozen pool yaziyordu; bill-sonrasi tuketim zaten gercek fiyatta oldugu icin uzerine +100/+200 cift-kayit (olcum B=544.44 vs ~444 taban; C tabaninda da ayni risk).
- Fix (SADECE B satiri: `make_mo_lc` artik `row["embedded"]` yazar; C orani zaten embedded'liydi, receipt zaten netliyordu; kablolama + test iskeleti round-10'dan hazirdi): tuketim gercek fiyattaysa B 0 yazar (ve skip edilir), tahminiyse frozen payi aynen yazar. pp-04'e DOKUNULMADI.
- Test siralamasi (tum assertion'lar AYNI): test_02/08/09/11/13'te `_post_bill` MO sonrasina alindi (test_12 emsali, docstring'li) — boylece tuketim tahmini fiyattan olur, embedded == frozen olur, B LC'leri + C orani + idempotency raise aynen calisir. test_01/03/04/05/06/07/10/12/14 degismedi (bill-oncesi veya tuketimsiz akislarda embedded sifir/None davranisi ayni).
- Kapi: py_compile OK, `lint_i18n --strict` 0/0 (yeni metin YOK), `check_manifest_bump` SKIP (`SKIP_MANIFEST_BUMP=1`, gerekce: yalniz B satiri + test sirasi, schema YOK, 9.12 sabit), `lint_error_log` temiz, `git diff --check` temiz. Kirmizi: staging log + zincir DB; yesil staging kosusunda teyit edilecek.
- Push edilmedi: orchestrator karari bekler.

## Repo public'e cevrilti: CI kredisi sorunu cozuldu (2026-12-04, yayinda)

- Karar (kullanici, onayli): kod gizliligi onemli degil; 3 kural gecerli (sunucu kirlenmesin + prod zarar gormesin + az token). Public repo ucunu de sagliyor: testler GitHub bilgisayarinda kosar (sunucuya sifir dosya, prod'a erisim yok), kurulum tek tiklama.
- On-kontrol (salt-okunur): `.env` ilk committen beri ignore'lu, tarihcede SSH key/pem/ppk/log yok, `connect_ssh.ps1`'de sifre yok -> public'e engel yok.
- Islem: `gh repo edit ecanidemir/matiamobility --visibility public` (kullanici yazili onay verdi) -> `visibility: PUBLIC` teyitli.
- Dogrulama (run 47308407917, workflow_dispatch): billing 0-step fail YOK; lint-report success, planning success, test 297 test kostu (0 failed, 13 error). Kredi engeli kalkti.
- ACIK (ayri biletlik): test job'i 13 pre-existing error ile kirmizi — quarantine_submit 2 (stok yok), reporter_pool 3 (stock.move create AccessError), rework_lot_close 7, clear_quantities setUpClass 1. Public cevirmeyle ilgili DEGIL, main'deki kod/test sorunu. Merge kapisi (`wait_ci`) yesil verene kadar `main` push'lari staging'e bozuk kod cekmez ama CI kirmizi kalir.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI (sunucuya hic girilmedi).

## IN transferinde lot etiketinden lot formuna gecis (2026-12-15, matiamobility_inventory 19.0.1.2.23)

- Istek (kullanici): IN transferinde seri/lot no'lari tıklanabilir olsun, lot sayfasi acilsin, aciklama hizlica girilebilsin. Netlestirme (kullanici): hedef Operasyonlar sekmesindeki lot etiketleri; acilis pop-up.
- Cozum (yalniz view, yeni JS/Python YOK): `stock.view_picking_form` inherit'inde `move_ids` listesindeki `lot_ids` alanina `options="{'edit_tags': True, 'create': [('parent.use_create_lots', '=', True)]}"` eklendi. Formda `widget="many2many_tags"` cekirdekte `form.many2many_tags` (Many2ManyTagsFieldColorEditable) olarak cozulur; `edit_tags` secenegi etiket tiklamasini cekirdek `openMany2xRecord` ile lot formu dialoguna cevirir. `color_field` verilmedigi icin mevcut tiklama zaten renk secici acmiyordu -> davranis kaybi yok.
- Lot formu: mevcut lotta `display_complete=True` (id var) -> "Description" grubu gorunur, `note` duzenlenebilir; stock user `stock.lot` uzerinde write yetkili (ACL 1,1,1,1).
- Schema YOK (stored alan yok); bump yalniz staging auto-upgrade'i tetiklemek icin (19.0.1.2.22 -> 19.0.1.2.23).
- Kapi: XML parse OK; `lint_i18n --strict` 0 hata/0 uyari; `check_manifest_bump` temiz (models/ degismedi). Staging upgrade sonrasi arch teyidi yapilacak.

## IN lot etiketi duzeltmesi: gomulu listede form.many2many_tags uygulanmaz (2026-12-15, matiamobility_inventory 19.0.1.2.24)

- Ilk deneme (`edit_tags` options) sahada ETKISIZDI (kullanici: "nerede ben goremedim"): gomulu `<list>` alt gorunumundeki alanlar list ArchParser ile `viewType="list"` cozulur; `form.many2many_tags` (Many2ManyTagsFieldColorEditable) yalniz form baglaminda secilir. Listede duz `many2many_tags` kullanilir: `edit_tags` yok sayilir, etiket tiklama yalniz renk popover'ini dener, `color_field` yoksa hicbir sey olmaz.
- Cozum: `lot_tags_open` alan widget'i (`Many2ManyTagsField` alt sinifi; `getTagProps` -> `onClick` -> `useOpenMany2XRecord` ile `stock.lot` formu dialogu). `lot_ids` widget'i buna cevrildi; `create` options aynen durur. Yeni alan/şema YOK, i18n metni YOK (dialog basligi cekirdekten).
- Ders: form view'a yazilan widget ozellestirmesi gomulu list/kanban alt gorunumlerinde gecerli DEGIL; orada kullanilacak widget ayrica kaydedilmeli.
- Kapi: node syntax OK, XML parse OK, `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Staging `-u` + restart sonrasi kullanici Ctrl+F5 ile teyit edecek.

## SO/PO/INT Excel satir import (2026-12-16, merge edildi - `inv-line-import`)

- `matiamobility_inventory` icinde ortak parser + 3 wizard: SO/PO/INT formlarina 2 kolonlu .xlsx (parca kodu + miktar, baslik otomatik-algilamali). Ev sahibi inventory (kullanici karari); manifest `sale`+`purchase` depends, `openpyxl` external, version .24 -> .26.
- Canli sema bulgulari (staging `fields_get`, ezber disi): `purchase.order.line` vergi alani `tax_ids` (`taxes_id` 19'da YOK, MCP sessiz 0 doner); satir UoM `product_uom_id` (SO+PO), `stock.move.product_uom` DURUYOR. UI-ayna deseni: sale'de once qty+UoM sonra satir-basi `_onchange_product_id`; purchase'ta once `onchange_product_id` sonra `product_qty` (onchange qty'yi sifirlar).
- CloudPepper: ayni-branch `update_module_branch` disk kodunu yenilemez (no-op); dal DEGISTIRME (main<->branch) pull'u zorlar; pull sonrasi `-u ... --stop-after-init --no-http` (odoo kullanicisiyla) + `restart_instance` manuel sart.
- Review notu: ilk satir bozuksa header sanilip atlaniyordu (blocking) -> cift-sart header karari (kod-kelime VE miktar-sayisal-degil); 1000 satir limiti eklendi.


## 2026-12-17 — GKK şartname aktarımı (staging)
- Kaynak: C:\Users\enes\Desktop\gkk (153 .docx, tamamı standart 4 tablolu MTRFR5101 şablonu; tablo-3 = kontrol kriterleri, tablo-2 = gömülü ürün fotoğrafı, 152/153 dosyada görsel var).
- Staging (test-matia, DB test-matia) aktarımı tamamlandı: 142 üründe kontrol planı (toplam 517 kriter satırı) + ürün fotoğrafı + product.document (qc_doc_type=gkk). Scriptler: scratch/gkk_import_staging.py (idempotent: plan/fotoğraf/doküman varlık kontrolü), scratch/gkk_verify_staging.py.
- Kaynak klasörde kalan 11 dosya: 7 kodu Odoo'da olmayan ürün (E1STRB15, M1TRDN01, N1FTEW41, N1GLRN04, N1LBRN02, N1PGRN10, P3CPIN01) + 4 genel şartname (001 boya, 002 kataforez, 003 cıvata + mükerrer kataforez kopyası). Aktarılan 142 dosya gkk/aktarilanlar/ altında.
- T1TRRN01 (Dikiş İpi): kaynak docx'te gömülü görsel yok; fotoğraf bilerek boş.
- Prod aktarımı henüz yapılmadı; staging doğrulaması sonrası ayrı onaylı iş.


## SO satır listesi limiti 40 -> 200 (2026-12-18)
- İş (kullanıcı): "SO, PO gibi emirlerde 1-40 arası gösteriliyor, MO'larda 200 yapmıştık aynı şekilde yapalım." Bulgu: MO `move_raw_ids`, transfer `move_ids` ve PO `order_line` zaten `limit=200` (`1d42ee4`, 2026-12-08; PO view staging'de aktif). Eksik yalnız SO idi; kök neden aynı (gömülü x2many `<list>` limitsizse web 40'a düşürür).
- Düzeltme (`fa7ce20`, matiamobility_sale `19.0.1.0.0 -> 19.0.1.0.1`): yeni inherit view `view_order_form_lines_limit` (`sale.view_order_form` -> `//field[@name='order_line']/list` limit=200). Canlı kanıt (staging çekirdek arch): `order_line` içinde tek `<list string="Sales Order Lines">` var, xpath tek eşleşme. Yeni kullanıcı metni yok, i18n değişmedi.
- Kapı: bağımsız review bloklayıcısız; dal CI `50309627750` 3/3 yeşil; FF merge + main CI `50310285703` 3/3 yeşil. Bilet `sale-so-lines-limit-200`.
- Not: `matiamobility_sale` iki ortamda da henüz kurulu değil; limit, modül Apps > Install ile gelince görünür (Install adımı `sale-so-price-apply` biletinde). PO canlıda hâlâ 40 görünüyorsa sebep kod değil tarayıcı cache / upgrade tazeliğidir.

## 2026-12-21 — Vergi dairesi: base registry kaldırıldı, Nilvera alanı kullanılıyor
- Partner vergi daireleri base `x_vergi_dairesi_id` alanından çekirdek `l10n_tr_tax_office_id` alanına kod eşleşmesiyle taşındı (31 kart; kendi şirket kartındaki Sarıyer korundu). Script: `scripts/migrate_tax_office_to_nilvera.py` (dry-run varsayılan).
- matiamobility_base 19.0.2.2.5: `l10n.tr.tax.office` modeli, alan, view, seed CSV ve ACL satırları kaldırıldı; post-migrate yetim kayıtları temizliyor. Dört il-dışı ofiste extended kod il öneki olmadan eşleşti (örn. 006253 -> 253).
- Not: şirket kartında Kurum Kimliği alanı ticaret sicil no içindir; MERSİS ve ticaret sicil kodları partner etiketleri (MERSISNO/TICARETSICILNO) olarak tutulur.


## 2026-12-22 — GKK staging refresh sonrası tekrar aktarım
- Staging DB refresh'i 142 GKK planını/fotoğrafları/dokümanları sildi (kriter kütüphanesi 23 kanonik kayıt olarak korundu, modül 19.0.1.3.404).
- `scratch/gkk_reimport_staging.py` ile tekrar aktarıldı: 142 plan, 517 satır (507'si criterion_id ile kanonik kütüphaneye bağlı; 10 ürüne özel satır serbest metin), 142 gkk dokümanı, 141 fotoğraf (T1TRRN01 görselsiz). Kriter eşlemesi migration 19.0.1.3.263 GROUPS varyant haritasından AST ile alınır; satır isimleri kanonik TR'ye normalize edilir.
- Kaynak: Desktop\gkk\aktarilanlar (142 .docx). Kökteki 11 dosya (7 kodu olmayan + 001/002/003 + mükerrer kataforez) hâlâ atlanıyor.
- Ders: staging refresh DB-içi aktarım verisini götürür; dosyalar yerelde durduğu sürece script idempotent tekrar koşulabilir.


## 2026-12-22 — GKK prod aktarımı
- Prod (matia.cloudpepper.site, DB matia.cloudpepper.site) ön kontrol: modül 19.0.1.3.404, plan 0, kütüphane 23 kanonik.
- `scratch/gkk_reimport_staging.py` URL/DB argümanlı hâle getirildi; prod koşusu: imported=142, skipped=11, errors=0, 507 satır criterion_id bağlı. Doğrulama: aktif plan 142, satır 517, gkk dokümanı 142, fotoğraf 141 (T1TRRN01 hariç).


## 2026-12-22 — Kaynak talimatları + Doküman Takibi filtre dersi
- 24 kaynak talimat PDF'inden 19'u (kodu Odoo'da olanlar) product.document tip=instruction, qc_revision dosya adından, attached_on_mrp=bom ile staging+prod'a aktarıldı; matriste Instruction ✓ + rev görünüyor. 5 kod (M2H1WN04/50/60, M3L1WN02, M2T1WN02) Odoo'da yok, aktarılmadı.
- Ayrı Production Instructions sayfası iptal edildi (kullanıcı kararı); geliştirme Doküman Takibi üzerinde.
- Ders: qc_has_* durum alanları stored değil (compute, batch search) → search view filtre domain'inde "Unsearchable field" ParseError. Filtre/gruplama tasarımı (stored compute vs search= fn vs olduğu gibi) kullanıcı kararında; filtreler geri alındı (19.0.1.3.406).


## 2026-12-22 — Doküman Takibi matrisi: aranabilir durum filtreleri
- stored olmayan qc_has_* alanlarına search= fonksiyonları eklendi (stored compute yerine): filtre çalışır, gruplama Grup/İş Merkezi/Kategori stored alanlarında kalır (kullanıcı kararı).
- Matris: revizyon sütunları kaldırıldı; satır butonları Plans / Instruction (PDF popup) / Drawing (PDF popup) / Docs. Filtreler: Has/No Instruction, Has/No QC Plan (Manufactured), No Photo.
- Staging doğrulama: talimatlı 19, talimatsız üretim 19, planlı 142, plansız üretim 27; popup aksiyonları çalışıyor (19.0.1.3.407, commit c94034d). Prod kod upgrade bekler (Apps).


## 2026-12-22 — Kit montaj talimatları aktarımı
- Desktop\gkk\kit_montaj altındaki 23 kit montaj talimatı PDF'i (MTRWI13xx) kaynak talimatlarıyla aynı desende product.document tip=instruction olarak staging+prod'a aktarıldı; 23/23 kod eşleşti, matriste Instruction ✓ + rev görünüyor.
- import_welding_instructions.py artık klasör argümanlı (argv[3]); işlenenler <klasör>/aktarilanlar altına taşınır.
- Toplam talimatlı ürün: kaynak 19 + kit 23 = 42.


## 2026-12-22 — Elektronik zincir faz 1+2 (talimat + tracking planları)
- 14 elektronik üretim talimatı staging+prod'a instruction dokümanı olarak aktarıldı (2 genel talimat atlandı). E2SWAN02'de kit talimatı + elektronik talimat birlikte duruyor (farklı dokümanlar: MTRWI1319 4sf vs MTRWI1412 16sf).
- Plan tipi eklendi (19.0.1.3.408): incoming (mevcut 142 GKK) / production_tracking; UNIQUE(template,type,version); freeze MO kontrollerinde tracking planını seçer. Satıra Yöntem (description) alanı + check'e traceability_info/rework_note snapshot alanları.
- 14 takip formu PDF'i tablo geometrisiyle (PyMuPDF find_tables + kelime-hücre eşlemesi) ayrıştırıldı; staging'de 14 production_tracking planı oluştu (orijinal PDF'ler plana ekli). Bilinen eksikler: Main Box test 19, MB kablo 58-60.
- Prod tracking planları modül upgrade'i (Apps > matiamobility_qc) sonrası oluşturulacak. MO kapısı + rework tekrar testi sonraki faz.
- Kapsam: 3 halkalı zincir yalnız elektronik iş merkezi MO'ları (13 ürün Elektronik Alanı + E2SWAN02 Montaj ama takip formlu).


## 2026-12-25 - Picked lot seciminde sahte stok eksigi (WHTR/MO/26-00049-002)
- MO 62 toplam / 14 uretiliyor; Outer Wheel Rubber'da 14 adet picked lot satiri (2x242900 + 12x265100) rezerve tutuyordu, quant toplam 26 / rezerve 14 / serbest 12. Hata stokta degil, produce wizard kapilarindaydi.
- Kok neden: _check_availability ve _snapshot_reserved_lots yalniz unpicked own share sayiyordu; picked secimin rezervasyonu usable'dan dusulup 12 < 14 sahte eksik uretildi. 26-00085 fix'i yalniz _check_form_lot_stock'a uygulanmisti; kardes kapilar atlanmisti.
- Duzeltme (16540ce, manifest .77): own satirlar picked+unpicked sayilir, credit held rezervasyonla cap'li; snapshot picked form satirlarini icerir; consumed-lot fallback ayni semantik. _matia_own_reserved_qty global degismedi. test_34/test_35.
- Test dersi: Odoo 19'da reserved_quantity move-line'lardan hesaplanan stored computed alan; satir qty write'i senkronlar, SQL restore recompute'da ezilir, stoksuz lot satiri quant uretir. own>held ancak quant kapsami disi lokasyondaki satirla kurulur (CI 51789214721/51789915292/51790448912 kirmizi, 51791016755 + main 51793726735 manufacturing yesil).
- Deploy: kullanici onayiyla main'e FF push (16540ce); staging DB gozlem aninda .76 (auto-upgrade gecikmesi), prod Apps Upgrade manuel bekliyor.


## 2026-12-25 - Picked lot rozeti Exp yerine Uygun (mfg-picked-display-availability)
- Ayni MO'da (WHTR/MO/26-00049-002) gate fix'i sonrasi uretim gecti ama Outer Wheel Rubber satir rozeti turuncu Exp 13.10.2026 gosteriyordu; diger satirlar Uygun idi.
- Kok neden: _matia_covered_run_qty yalniz unpicked own share sayiyordu; forecast partial dali (covered>=need) ve header durumu ayni hesaba baktigi icin ikisi de Exp'de kaldi.
- Duzeltme (8bf1c27, manifest .78): yeni _matia_own_held_qty picked+unpicked own share'i held rezervasyonla cap'li sayar; covered + non-partial header ayni helper'i kullanir. Consume guard ve serial kapisi bilincli degismedi. test_36/test_37, CI manufacturing yesil (51795563693/51796063417 + main 51797220016).
- Deploy: kullanici onayiyla main FF (fdd73f5..8bf1c27). Staging DB gozlemde yine .76 (auto-upgrade tetiklenmedi, #92 deseni); prod Apps Upgrade kullanicida (.76 -> .78).


## 2026-12-25 - Partial-covered Exp rozeti: tarih temizleme + header upgrade (mfg-picked-display-exp-date)
- .78 sonrasi bile Wheel Rubber rozeti turuncu Exp 13.10.2026 idi; prod kaniti: forecast_availability=62 (grant calisiyor) ama forecast_expected_date dolu, header state=expected.
- Kok neden: partial grant yalniz availability setliyordu, tarihi birakiyordu; core widget tarihi oncelikli gosterir. Header override yalniz bare available'i dusuruyordu, expected'i yukseltmiyordu. test_36 kacirdi cunku testte future incoming yokken core tarihi setlemiyor.
- Duzeltme (1cd8482, manifest .79): grant'te forecast_expected_date=False; header partial+all-covered durumunda expected->available (metin Available/Uygun, tr.po eklendi). test_38/39 gercek future incoming ile (date_start receipt sonrasi = expected iliskisi). CI zinciri: action_confirm yok (_action_confirm), incoming assigned, core availability future incoming'i sayar - uc test varsayimi CI'da duzeltildi, final manufacturing yesil.
- Deploy: kullanici onayiyla main FF (20a8750..1cd8482). Staging DB yine .76 (auto-upgrade hic tetiklenmedi gozlemlerde); prod Apps Upgrade kullanicida (.76 -> .79).


## 2026-12-25 - Picked lot top-up: run buyuyunce ayni lot + diger lotlardan tamamlama (mfg-picked-lot-topup)
- Prod: 14->18 artisinda Uygunluk Kontrolu unpicked satirlari 18'e rebuild etti ama pure-lot picked satirlar (Rubber 2+12, Inner Tube 14) 14'te kaldi. Kok neden: _matia_assign_partial_run pure-lot move'lari secimi korumak icin disliyordu; core assign da picked'i atliyor.
- Duzeltme (b08208d, manifest .80): phase1 shortage'i secili lotlarin ayni-lokasyon-subtree kaynakli free'sinden DOWN rounding + savepoint'li write ile artirir; phase2 kalan shortage'i secili olmayan lotlardan (FEFO sira, exact location yeni satir, picked=False) tamamlar. Group free NET (negatif-free quant'lar dusulur) - gross-positive bug review'da yakalandi.
- Kritik CI bulgusu: _phase2_sort_key stock.lot.expiry_date varsaydi; alan ne CI DB'de ne prod'da var (product_expiry kurulu degil) - prod'da crash ederdi. Guard: yalniz 'expiry_date' in lot._fields ise oku.
- Diger test dersleri: uom.uom.rounding readonly/non-stored computed - testte gercek rounding okunup expected DOWN ile hesaplanmali; incoming move._action_confirm() (public action_confirm yok); reserved_quantity satirlardan computed oldugu icin SQL/write ile held ayristirilamaz.
- Deploy: kullanici onayiyla main FF (4b5c8ae..b08208d), manufacturing CI yesil. Staging DB hala .76 (auto-upgrade hic tetiklenmedi gozlemlerde), prod Apps Upgrade kullanicida (.76 -> .80).

- 2026-12-28 | RES oversupply: PO satiri tamamen alinmis (qty_received=product_qty) + 2 done fason MO varsa stock_picking.py:167-174 len(mos)!=1 guardi yaniltici Subcontract MO not found mesaji veriyor. M3E2PB10 ornegi: PO/26-00077 satir 1433 88/88 alinmis, MO SBC/26-00803 (76) + SBC/26-00857 (12) done; RES/26-00483 move 52199 M3E2MN06 demand 12 quantity 20. Cozum adayi: collector qty_received>=product_qty ise net block mesaji uretmeli.
- 2026-12-28 | RES oversupply vaka-2: M3S1PB02 PO/26-00077 satir 1452 (35 adet, 12 alinmis); fason MO zinciri SBC/26-00822-002 (5,done) + -004 (7,done) + -005 (23,confirmed). stock_picking.py:163-174 len(mos)!=1 guardi backorder zincirinde 3 MO gorup Subcontract MO not found veriyor; acik tek MO -005 secilmeliydi. Ayrica qty_received>0 guardi (satir 193) buyutmeyi ikinci kez blokluyor. RES/26-00485 move 53921 M2S1WN03 demand 18 quantity 24.

## 2026-12-30 replenishment 143 denetimi
Prod'da 152 aktif orderpoint'in tamamı trigger=manual, min/max=0; replenishment ekranı forecast-negatif urunleri gosterir (143 IST + 1 SLC TEKRMD06). Talep kaynaklari: MO bilesen tuketimi 146 hareket, fason resupply 124 hareket. 103 urunde acik tedarik yok; 21 urun istenmeyen isaretli + yuvarlanmis miktarli. Detay: docs/replenishment-rapor-2026-12-30.md, kanit scratch/replenishment_143.csv.
