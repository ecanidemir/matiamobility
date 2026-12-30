# Proje Kurallari (Project Rules) — matiamobility Odoo Hub

Bu projede (Odoo 19 CE, CloudPepper, iki instance: prod `matia.cloudpepper.site` + staging `test-matia.cloudpepper.site`, tek server) calisirken asagidaki kurallara **kesinlikle** uymalisin.

## 1. Kodlama Standartlari (Odoo Python + XML)

- **Odoo 15 kalibi YASAK**: `tree` view YOK (`list`), `attrs/states` YOK (`invisible/readonly/required` python-expr), Owl1 YOK (Owl2), JSON-2 transport vardir.
- **Odoo 20 kalibi YOK**: `ir.access.csv` YOK (19'da `ir.model.access.csv` + `ir.rule`), `_sql_constraints` YASAK (19'da kaldirildi, model yuklenmez) — `models.Constraint("UNIQUE(x)", _("msg"))` kullan.
- **Python Docstring**: Her model, method ve wizard class'i docstring icermeli. `@param`, `@return` ve methodun amaci aciklanmali.
- **Hardcoded Deger Yasa**: URL, DB adi, kullanici adi, API anahtari gibi degerleri koda gomme. Tum baglanti bilgileri `.env` dosyasindan okunmali (`MATIAMOBILITY_ODOO_*` degiskenleri).
- **Hata Yonetimi**: XML-RPC cagrilari, SSH komutlari ve Odoo `write`/`create` islemleri `try-except` icine alinmali. Hatada kullaniciya net mesaj ver.
- **`_(...)` Kullanimi ve Cift Dil (EN + TR, ZORUNLU)**: Tum kullanici-yonelik string'ler (Python `_("...")`, field `string=`/`help=`, `_description`, `models.Constraint`, XML view/menu/action/report/template metinleri, OWL JS `_t("...")` ve OWL XML sablonlari) **kaynak kodda Ingilizce (`en_US`)** yazilmali ve modülün `i18n/tr.po` dosyasinda eksiksiz Turkce (`tr_TR`) karsiligi bulunmalidir. Kullanici Ingilizce dilinde calisirken Ingilizce, Turkce dilinde calisirken Turkce gormelidir; kaynak koda dogrudan Turkce metin gommek veya `i18n/tr.po` guncellemesini atlamak YASAKTIR. Not: Odoo 19'da `.po` kayitlarinda `#. module: <modul_adi>` ve `#:` occurrence satirlari zorunludur (`ir.model.fields` kullanilir, `ir.ui.field` degil).
- **`@api.depends` Tamligi**: Computed field'lar icin `@api.depends` listesi OKLANAN tum field'lari icermeli. Eksik depends -> stale stored field.
- **Supheli API/alan**: Her supheli alan/yapi icin `fields_get` veya kucuk `search_read` ile dogrula. Ezberden API/alan adi yazmak YASAK.
- **Font Awesome / Material**: 19'da Font Awesome durur ama yeni kodda Material isimleri tercih edilir (20-hazir).

## 2. Kritik Dosya ve Fonksiyonlar

- **`matiamobility_base/`**: Ortak altyapi (sirket/depo/lokasyon iskeleti, server actions, automations, cron, access). Henuz yazilmadi — ilk modul buradan baslar.
- **`matiamobility_archive/`**: Salt-okunur Odoo 15 arsivi (F4/F5). Uretim mantigi buraya yazilmaz.
- **`noupdate="1"` kayitlari**: Infra-as-code ilkesi geregi infra kayitlari `noupdate="0"` tutulur. `noupdate="1"` ise, degisiklikler upgrade'te uygulanmaz — once manifest/data stratejisini gozden gecir.
- **Computed field'lar**: `stored=True` ise ve guncellenmiyorsa, Server Action ile `modified()` tetikle.

## 3. Guvenlik

- **Hassas Veriler**: API anahtarlari, sifreler, SSH key path'leri asla koda gommeyin. `.env` dosyasindan okuyun. `.env` `.gitignore`'da.
- **Loglama**: Debug log'larinda `ODOO_PASSWORD`, API key, SSH key icerigi ASLA yazdirma.
- **Yazma Onayi**: Prod (`odoo_19`) yazma tool'lari `ask` ile korunur: **her prod yazma oncesi kullanici onayi** alinir. Staging (`odoo_staging`) test ortamidir, onay gerekmez; yine de veri silme/toplu update oncesi sor.
- **SSH Restart Onayi**: `systemctl restart odona-*.service` gibi yikici komutlardan once kullaniciya sor. Tercih: `cloudpepper` `restart_instance` (panel Restart ayni isi yapar; "Update now" DEME, GECERSIZ — deploy `git push main` -> webhook otomatik pull'dur).
- **CloudPepper vs SSH ayrimi (ZORUNLU)**: Log kuyrugu / `odoo.conf` / server stats / backup / modul-deploy / audit icin ham `ssh_cloudpepper` DEGIL `cloudpepper` kullan (`tail_instance_log`, `find_log_errors`, `read_odoo_config`, `get_server_stats`, `list_managed_modules`, `get_audit_logs`). SSH yalnizca `cloudpepper`'in vermedigi ham komutlar icindir (`ps`, dosya sistemi, manuel `odoo-bin -u`, `psql`).

## 4. Module Yapisi ve Deployment

- **Modul Yerlesimi**: Her ozellestirme ilgili `matiamobility_*` modulu icinde olmali. Kod kok dizine degil, modul klasorune.
- **Manifest `data` sirasi**: `security/ir.model.access.csv` -> `security/*_security.xml` -> `views/*` -> `data/*` -> `wizards/*`. ACL view'lardan once yuklenmeli.
- **External Python Dependencies**: Yeni paket gerekiyorsa `__manifest__.py`'de `external_dependencies: {"python": ["paket"]}` tanimla. `requirements.txt` kullanilmiyor (auto_requirements toggle kapali).
- **Deploy Akisi (webhook, manuel tetikleme YOK)**: `git push origin main` -> CloudPepper webhook'lari **staging ve prod'a otomatik pull** yapar. Staging: `auto_upgrade ON` -> manifest `version` bump'i olan moduller otomatik `-u` alir. Prod: `auto_upgrade OFF` -> kod gelir, modul upgrade'i manuel (Odoo UI -> Apps -> Upgrade veya `odoo-bin -u <modul>`). Panelde "Update now" tetiklemek GEREKMEZ; bump yoksa staging `-u` calismaz.
- **Manifest `version` bump (ZORUNLU, unutulmaz)**: staging `auto_upgrade ON` iken manifest `version` artisi olmadan `-u` calismaz (`ir.module.module` karsilastirmasi); bumpsiz push staging'de sessizce uygulanmaz/gecer. Kural (daraltma yok): `matiamobility_<mod>/` altinda kod/asset degisen HER commit ayni commit'te `__manifest__.py` `version` artirir (19.0.1.0.x -> bir ust; ornek 19.0.1.0.12 -> 19.0.1.0.13) — schema/data degisikliginden bagimsiz; yalniz Python/view/asset degisikligi de dahil. Kacis yalniz acil durum: `SKIP_MANIFEST_BUMP=1 git commit ...`. Otomatik kapi: `scripts/check_manifest_bump.py` (modul altinda `.py/.xml/.js/.css/.scss/.csv` staged degisimi + version ayni = FAIL). tests/ altindaki degisiklikler de bump gerektirir (modul altinda kod sayilir; ayri istisna yok).
- **Deploy Penceresi Guvenligi (KRITIK)**: kod restart ile upgrade arasi pencerede registry yeni kodu bilir, DB bilmez. Yeni **stored** alan bu pencerede her okumada `UndefinedColumn` patlatir, Apps dahil tum backend kilitlenir. Kurallar: (a) salt-UI tercihleri (konum/genislik/katlama) stored alan YAPMA, localStorage kullan; (b) stored alan sartsa deploy'u upgrade ile pes pese yap, araya kullanim sokma; (c) toparlanma: alani geri alan push + panel Update + restart upgrade'siz duzeltir (kolon henuz olusmadiysa).

## 5. Script Yazimi

- **Script Klasoru**: Tum audit/test/migration script'leri `scripts/` icinde (`scripts/migrate_from_15/` 15'ten okuyup 19'a yazan import scriptleri). Kok dizine koyma.
- **Env Okuma**: Script'ler `.env`'i manuel parse etmeli (`MATIAMOBILITY_ODOO_*` kullan). `python-dotenv` harici bagimlilik ekleme.
- **Kaynak sistem (Odoo 15)**: `MATIA_*` User-env ile salt-okunur XML-RPC okunabilir. 15'te alan adi `company_id` (19'da `company_ids`) — surume gore alan adi kullan.
- **Gecici Dosya Temizligi**: Bir debug/audit script'i is bittiginde sil veya `scratch/`'e tasi. `scripts/`'de cop script birikmesin.

## 6. Odoo 19 CE Kisitlari

- **Sürüm**: Odoo 19 Community Edition (AGPL). Enterprise/SaaS/Odoo.sh ozelliklerinden bahsetme.
- **Studio YOK**: Tum ozellestirmeler Developer Mode -> Technical Settings veya Python/XML ile yapilmali.
- **EE-only moduller**: `studio`, `hr_payroll_attendance`, `sign`, `documents`, `planning` referans verme. Sonuc bos doner.
- **Core ORM API**: `compute`, `_inherit`, `super()`, `store=True`, `compute_sudo`, `depends` CE/EE arasinda aynidir.
- **3rd-party politikasi**: temiz kalir; ihtiyac varsa ONCE OCA/kaynak taramasi (bos dal, lisans, depends). Canli 3rd-party kod repoda durmaz (prosedur + pin `docs/thirdparty.md`'de). Kaynak yoksa `matiamobility_*` yazilir. Projetgrup kapsam disi (karar sakli). Muhasebe + e-belge goc disi (Nilvera faz-2).

## 7. Kullanici Iletisimi

- Teknik terimleri aciklarken kullaniciyan anlayacagi net bir dil kullan.
- "Ben yapamam", "Bilgim yok" demek yerine "Su dosyayi inceleyerek cozum uretebilirim" seklinde proaktif ol.
- Yikici islemlerden once (dosya silme, service restart, canli DB write) kullaniciya sor.
- Muhasebe kaydini etkileyen her karar ONCE diger modele sorulup teyit alinarak netlesir (daimi kullanici kurali, F1'den tasinan).

## 8. Veri Butunlugu ve Dosya Yonetimi (KRITIK)

- **Overwrite Yasa**: `discovery.md`, `CHANGELOG.md`, `README.md`, log dosyalari gibi kumulatif dosyalara ASLA overwrite yap. Once oku, sonra sonuna ekle.
- **`__manifest__.py` `data` listesi**: Manifest'teki `data` listesi Odoo module yukleme sirasinin tek gercegidir. Kafana gore yeni dosya ekleme — once manifest'i guncelle.
- **Atil Dosya Temizligi**: Bir yontemden vazgecildiginde, o yontem icin uretilmis eski script'leri ANINDA sil. Projede cop dosya birakma.
- **F1 state dosyasi**: `docs/f1_setup_state.md` F1 ile kapandi (arsiv). Yeni fazlar icin ayni semayla yeni state dosyasi ac, eskisini degistirme.

## 9. Dökümantasyon ve Kayit Tutma

- **Discovery**: Her seans `docs/discovery.md`'yi oku; kalici bulguyu sona ekle (overwrite YOK).
- **Yeni Skill/Kural**: Projede ogrenilen her yeni kural veya yontem, oturum kapansa bile unutulmayacak sekil bu dosyaya veya ilgili skill dosyasina islenmeli.
- **Plans**: Yeni feature implementasyonu oncesi `plans/` altina plan yazilmali.
- **Hata Hafizasi (ZORUNLU, atlanamaz)**: Her düzeltilen dev hatası (kod, SSH, MCP, yapıştırılan traceback dahil) icin:
  1. Once `ctx_search` ile parmakizini ara + `.agents/memory/HOT.md`'yi oku.
  2. Sonra tek satir yaz: `.agents/memory/errors-log.md`'ye ekle. Kalici ders ise `ctx_memory` (action `write`, kategori CONSTRAINTS/PROJECT_RULES/...) ile Magic Context hafizasina kaydet. Max 1-2 satir: `parmakizi | kök neden -> çözüm`. Secret ASLA yazma. Tercihen `log_error` tool'u (`/log-error`) dosya kaydini yapar.
  3. 3+ tekrar eden hata `HOT.md`'ye terfi eder (≤30 satir, 30 gün).
  4. `powershell -File scripts/lint_error_log.ps1` pre-commit'te Kapı 3 olarak her committe kosar ve temiz olmali (format + secret + mukerrer parmak izi); tarihi bugunden eski kuratesiz `[auto]` satiri FAIL, bugunku WARNING'dir - `log_error` curated satiri yazarken ayni fingerprint'i iceren `[auto]` satirini otomatik siler.
  Detay icin global `error-memory` skill'ini yükle. Magic Context otomatik recall ve historian terfisini yapar.
- **Secretli Komut Kurali**: `$env:SECRET` iceren komut ASLA cift tirnakli `-Command "..."` icine gomulmez (dis shell once genisletir, hata ciktisina duser). Test icin `cmd /c "(set VAR= && ...)"` kalibi kullan. Sizan anahtar aninda rotate edilir.
- **i18n Kapisi (ZORUNLU, push oncesi)**: `python scripts/lint_i18n.py` 0 hata vermeli. Script kaynak kodda Turkce metin, `i18n/tr.po`'da eksik/bos ceviri ve `#. module:`/`#:` occurrence eksikligini yakalar. Yeni modul acildiginda `i18n/tr.po` dosyasi da acilir. Detay kural: §1 "Cift Dil (EN + TR)".
- **Skill-First Yazim (ZORUNLU, atlanamaz)**: Odoo Python/XML yazmadan ONCE `odoo19-core` reference'ta ilgili sayfayi oku (`field_registry.md` -> modul sayfasi) + ilgili skill'i yukle + supheli her alan/yapi icin `fields_get`/RNG veya core ornekle dogrula. **Gecit:** her model import'undan once staging `fields_get` ciktisi plana eklenir; fields_get'siz merge YOK. Ezberden API/alan adi yazmak YASAK. Her oturum basinda `.agents/memory/HOT.md`'yi oku, bu oturumun yazimlarinda HOT desenlerine aykiri kalip kullanma; ihlal canli ortamda patlamadan once local `py_compile`+XML parse ile yakalanmali.
- **User-env + Restart**: OpenCode `{env:...}` process env okur, proje `.env`'sini OTOMATIK YUKLEMEZ. Degerler Windows Kullanici-duzeyi env'de tutulur; **her env degisikliginde `taskkill /F /IM OpenCode.exe` + tam yeniden acilis sarttir** (`service restart` yetmez).
- **ps1 BOM/ASCII**: BOM'suz UTF-8 .ps1, Windows PowerShell'de ANSI okunur; em-dash/curly-quote U+201D parse hatasi uretir -> .ps1'i ASCII-only tut veya UTF-8 BOM ile yaz.

## 10. Worktree ve Gecici Alan Düzeni (2026-12-30)

- **Gercek branch worktree (standart)**: Host session worktree'leri platform varsayilani managed root'ta acar (`~/.local/share/opencode/worktree/<hash>/<name>`; `worktree.directory` ayari bilincli yok — 2026-12-30 kullanici karari); agent'in kendi actigi gecici worktree shell `git worktree add` ile yalnizca `_temp`'e acilir. `worktree_create` araci Code Mode execute-sandbox kapisina takiliyor (2026-12-30'da kanitlandi, opencode.json permissions onu yonetmiyor) — kullanma, shell yolunu kullan. Repo kardesi `wt-*` / `matiamobility-wt-*` ad-hoc dizin ACMA; ayni branch ikinci worktree'ye acilamaz (git lock) - yeni turda NUMARA ARTIRARAK yeni dizin yerine mevcut kayitli worktree'yi reuse et. Cleanup scripti `_temp` registered worktree'lerini session sayip korur.
- **Repo disi gecici alan (tek adres)**: dogrulama kopyasi / scratch agaci gibi gecici isler yalnizca `C:\work\20-projects\odoo\_temp\<ticket>-<slug>` altinda; is bitiminde ayni turda SILINIR (silme teslimin parcasidir). `_temp` altinda sira numarali dizin uretme; ayni slug varsa once onu temizle veya reuse et.
- **mkdir-only hazirlik YASAK**: hedef dizini elle olusturma; `git worktree add` / worktree araci dizini kendisi olusturur. (25-28 Ara dersi: 27 bos `matiamobility-wt-qcsteps*` kabugu bu yuzden birikti.)
- **Periyodik temizlik**: koordinasyon turlarinda `pwsh -File scripts/cleanup_worktrees.ps1` kos (once kuru raporu incele, sonra `-Apply`). Script kayitli stale worktree'leri + `wt-*`/`<repo>-wt-*` kardesleri ve `_temp` cocuklari arasindaki dogrulanmis BOS loose dizinleri siler; icerikli loose dizine dokunmaz.
