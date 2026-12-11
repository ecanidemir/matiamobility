# AGENTS.md - matiamobility Odoo 19 Hub

> **Bu proje Odoo 19 CE (Community) kullanır.**
> Odoo 15 kalıplarını KULLANMA: `tree` view YOK (`list`), `attrs/states` YOK
> (`invisible/readonly/required` python-expr), Owl1 YOK (Owl2), JSON-2 transport vardır.
> Odoo 20 kalıplarını KULLANMA: `ir.access.csv` YOK (19'da `ir.model.access.csv` +
> `ir.rule`), `models.Constraint` ZORUNLU (`_sql_constraints` 19'da KALDIRILDI — model registry'e girmez, staging loguyla kanıtlı),
> Font Awesome 19'da durur ama yeni kodda Material isimleri tercih edilir (20-hazır).
> Şüpheli her API/alan adını `fields_get` veya küçük `search_read` ile doğrula.

## Purpose

Yeni temiz Odoo 19 CE kurulumu (`matia.cloudpepper.site`, CloudPepper, Debian 13).
Kaynak sistem (Odoo 15): `C:\work\20-projects\odoo\matia` (arşiv + export, salt-okunur sayılır).
Göç planı: `../matia/plans/odoo19_migration.md`

**Kapsam (3rd-party politikası):** temiz kalır; ihtiyaçta ÖNCE OCA/kaynak taraması
(boş dal, lisans, depends kontrolü). Canlı 3rd-party kod repoda durmaz —
prosedür ve pin tablosu `docs/thirdparty.md`'de. Kaynak yoksa ihtiyaç
`matiamobility_*` yazılır. Projetgrup kapsam dışı (karar saklı). Auto-toggle'lar OFF.

## Otomatik akis secimi (komut adi hatirlamak yok)

Kullanici "yeni modul", "ozellik ekle", "modulumuze ekle", "alan/wizard ekle" gibi bir istek verdiginde
komut adi bekleme; `modul-gelistirme` skill'ini yukle ve uygula:
- **Yeni modul** -> `.opencode/commands/new-module.md` kurallariyla iskelet.
- **Mevcut modul** -> plan + `odoo_staging` (tercih) veya `odoo_19` MCP `fields_get` dogrulamasi + degisiklik.
- Kapilar: `python scripts/lint_i18n.py --strict`, `python scripts/check_manifest_bump.py` (schema degisikliginde),
  ilgili testler. Deploy: `git push main` -> webhook staging+prod'a otomatik pull; staging auto-upgrade ACIK (bump'li moduller otomatik `-u`), prod auto-upgrade KAPALI (modul upgrade'i Apps'ten manuel).

## Is bitisi raporu (KISA, sabit format)

Is bitince deploy talimati YAZMA; tek cumle yeter. Su sablonlardan birini kullan:

- Schema/data degisti: `Manifest 19.0.1.2.65 -> 19.0.1.2.66, commit + push edildi. Staging otomatik upgrade olur; prod'da Apps > <modul> > Upgrade.`
- Sadece kod/view: `Kod degisikligi (schema yok), commit + push edildi. Prod'da modul upgrade gerekmez.`
- Push edilmedi: `Push edilmedi: <tek cumle neden>.`

Yasak: "panel Update now", `odoo-bin -u ...` komutu, uzun deploy anlatimi, adim listesi. Kullanici sadece "push edildi mi, bump var mi" bilgisini ister.

## Critical Workflow

- **Infra-as-code:** tüm temel ayar `matiamobility_base` modülünde, `noupdate="0"`.
  UI'dan infra değişikliği yapılmaz; değişiklik XML + version bump + Upgrade ile gelir.
  Detay: göç planı §5b.
- **Deploy (webhook, manuel tetikleme YOK):** `git push origin main` → CloudPepper webhook'ları
  **staging ve prod'a otomatik pull** yapar. **Staging:** "Auto upgrade module(s) on update" AÇIK →
  manifest `version` bump'ı olan modüller otomatik upgrade edilir. **Prod:** auto-upgrade KAPALI →
  kod gelir, modül upgrade'i manuel (Odoo UI → Apps → Upgrade veya `odoo-bin -u <modül>`).
  Bump yoksa staging `-u` çalışmaz: schema/data değişikliğinde version artırmak zorunlu.
- **Memory ritüeli:** hata ayıklamadan önce `ctx_search` + `.agents/memory/HOT.md`;
  her düzeltilen hatayı `log_error` ile kaydet (secret asla). Kalıcı hafıza Magic Context'te oturumlar arası taşınır.
- **Discovery (tasarruf kuralı):** `docs/discovery.md` (197 KB) otomatik context'e YÜKLENMEZ. İşe başlarken son 15 bölümün başlıklarını `grep -n "^## " docs/discovery.md` ile listele, ilgili olanları `read` ile oku; tam dosyayı asla context'e sokma. Kalıcı bulguyu dosyanın SONUNA ekle (overwrite YOK). Eski kayıtlar `docs/discovery/archive-<tarih aralığı>.md` altında (append-only).
- **Alt ajan ekonomisi:** child her seferinde kendi system prompt + tool şemalarını (~16k token) baştan öder. Küçük/doğrudan işleri PARENT'ta yap; geniş tarama, uzun test/log çıktısı, bağımsız review gibi işleri child'a ver ve child 3 satırlık özet döndürsün. İnce rapor geldiyse YENİ child açma — aynı `sessionID` ile follow-up at (okumaları orada durur). Karar/gate içeren işlerde güçlü model, mekanik taramada flash model.
- **Yıkıcı işlem öncesi onay:** veri silme, toplu update, canlı write.
- **Çift dil (EN + TR) — DEĞİŞMEZ KURAL:** kullanıcının ekranda gördüğü HER metin
  (buton, alan etiketi, `help`, wizard, hata/uyarı, chatter, bildirim, menü, rapor,
  QWeb/OWL şablonu, export başlığı) kaynak kodda **İngilizce (`en_US`)** yazılır ve
  modülün `i18n/tr.po` dosyasında **Türkçe (`tr_TR`)** karşılığı bulunur. Kullanıcı
  hangi dilde çalışıyorsa o dili görür. Kaynak koda Türkçe metin gömmek, `_()`/`_t()`
  sarmalamayı atlamak veya `tr.po`yu güncellememek YASAK. Kapı:
  `python scripts/lint_i18n.py` → 0 hata olmadan commit/push yok. Repo hook'u
  kurulu olmalı (`powershell -File scripts/setup_githooks.ps1`, bir kez yeter);
  pre-commit her committe `--strict` koşar, hata varsa commit durur
  (acil durum `--no-verify`, kural yine geçerli).

## Repository Structure (hedef)

- **`matiamobility_base/`**: ortak altyapı (şirket/depo/lokasyon iskeleti, server actions,
  automations, cron, access). Henüz yazılmadı.
- **`matiamobility_archive/`**: salt-okunur 15 arşivi (F4/F5).
- **`scripts/migrate_from_15/`**: 15'ten okuyup 19'a yazan import scriptleri.
- **`plans/`**, **`docs/`**: planlar ve kalıcı notlar. **`scratch/`**: geçici denemeler.

## Verification & Auditing

- **Workflow:** her degisiklikte `.agents/workflows/dev_flow.md` adimlarini izle (planla -> gelistir -> dogrula -> dokumante et -> deploy -> post-deploy dogrula). TUI'da `/dev-flow` komutu ayni akisi calistirir.
- **Review:** buyuk degisikliklerde `@odoo-reviewer` subagent ile salt-okunur denetim iste.
- **i18n kapisi (ZORUNLU, her push oncesi):** `python scripts/lint_i18n.py` 0 hata vermeli. Script
  (a) kaynak kodda Turkce metin (harf veya ASCII Turkce kelime), (b) `i18n/tr.po`'da eksik/bos `msgid`
  cevirisi, (c) `#. module:` / `#:` occurrence satiri eksik kayit arar. `matiamobility_*` modullerinin
  HER birinde `i18n/tr.po` bulunmak zorundadir.
- **Memory ritüeli (ZORUNLU):** hata ayıklamadan once `ctx_search` + `.agents/memory/HOT.md`'yi oku (argerobotik'ten taşınan 10 desen dahil); her düzeltilen hatayı `log_error` tool'u ile kaydet (`.agents/memory/errors-log.md`'ye tek satır; kalıcı ders ise `ctx_memory` ile Magic Context hafızasına). TUI'da `/log-error <parmak-izi>` ayni kaydi yapar; oturum hataları `error-logger` plugin ile otomatik ham loglanır (`[auto]` satırları `/log-error` ile kürate edilir). Detay: `.agents/rules.md` §9 ve global `error-memory` skill. Secret asla loglama.
- **No-Update Records:** infra kayıtları `noupdate="0"` tutulur (infra-as-code). Farklı bir `noupdate="1"` kaydıyla karşılaşırsan değişiklik upgrade'te uygulanmaz — önce manifest/data stratejisini gözden geçir.
- **Remote Audit:** `scripts/` altında XML-RPC audit scriptleri yaz; canlı doğrulamayı `odoo_19` MCP ile salt-okunur yap.
- **Testing:** No automated test suite exists. Verify changes manually in Odoo or via scripts in `scratch/`.

## MCP Servers (Auto-Selection)

Bu projede tanimli MCP serverlar vardir. Kullanici prompt'tan hangisinin
gerekli olduguna SEN karar ver; "use X" yazmasini bekleme. Asagidaki karar
matrisini takip et:

- **Kod degisikligi / dosya okuma / yazma** (`matiamobility_*/`, `scripts/`) -> yerlesik `read`/`edit`/`write`/`glob`/`grep` araclari (`fs_modules` MCP'si kaldirildi)
- **Repo / PR / issue / commit islemleri** (GitHub) -> `github` (global/user-seviye)
- **Odoo / Python / framework dokumantasyonu, API ornegi** -> `context7` (global/user-seviye)
  - **CE/EE ayrimi:** Once `/odoo/odoo` (versions: `__branch__19.0`, Odoo 19 CE
    gercek kaynak kodu) dene. `/websites/odoo_saas-19_1` Odoo Online (EE) docs;
    sadece CE'de bulunmayan modullere referans vermediginden eminsen kullan.
  - Framework API'leri (compute field, `_inherit`, `super()`, `store=True`,
    `compute_sudo`, `depends`) CE/EE arasinda aynidir.
- **CloudPepper sunucu yonetimi (HAM komut — sadece `cloudpepper`'in vermedigi isler)** -> `ssh_cloudpepper`
  - `systemctl restart/stop`, `ps`, dosya sistemi, manuel `odoo-bin -u`, `psql`. Log kuyrugu / `odoo.conf` / server stats icin ONCE `cloudpepper` dene (`tail_instance_log`, `read_odoo_config`, `get_server_stats`).
  - Service restart gibi yikici islemlerden ONCE kullaniciya sor (tercih: `cloudpepper` `restart_instance` — panel Restart ayni isi yapar; "Update now" DEME, GECERSIZ).
- **Odoo DB sorgulama / veri okuma-yazma** -> `odoo_staging` (test-matia, serbest) / `odoo_19` (prod, yazma onayli)
  - Odoo 19 CE. EE-only modullere sorgu atma, sonuc bos doner.
  - Prod yazma `ask` (kullanici onayi); staging yazma serbest. Veri silme/toplu update icin yine sor.
  - `aggregate_records` `__count` measures Fault verir — dagilim icin `search_read` kullan.
- **CloudPepper platform isleri (ONCE bunu dene)** -> `cloudpepper` (remote, OAuth)
  - Durum: `list_instances`, `get_instance_status`, `get_server_stats`, `get_server_version`. Log: `tail_instance_log`, `find_log_errors`. Git modul: `list_managed_modules`, `list_git_branches`, `update_module_branch`, `set_module_auto_deploy`. Backup: `create/list/rename_backup` + schedule/provider. Postgres: `get_slow_queries`/`get_query_plan`, `get_index_health`. Diger: `read_odoo_config`, `get_audit_logs`, `check_domain`.
  - Kurallar: server Odoo major'a pinli (19'a 19 — `create_instance` oncesi `get_server_version` ile eslesme kontrolu); async islerde 2-3 dk arayla poll (`provisioning` normaldir); login linki uretmez (dashboard `My CloudPepper -> Log in as`); yikici isler typed-name + cogu staging-only.
- **Public GitHub'da Odoo ornegi arama** -> `gh_grep` (global/user-seviye)
  - Arama sorgusuna **"odoo community edition"** qualifier'i ekle.
- **Python tip kontrolu** -> `pyright` (global/user-seviye)
- **Iki instance var (tek server):** prod `matia.cloudpepper.site` (`odoo_19`, yazma `ask`) + staging `test-matia.cloudpepper.site` (`odoo_staging`, parent: prod, yazma serbest). Staging testleri icin `odoo_staging` kullan; prod'a yazma yalnizca kullanici onayi ile.

### Kullanim Kurallari

1. **Birden fazla MCP ayni is icin uygunsa**, en dar kapsamli olani tercih et
   (orn. dosya okuma icin yerlesik `read`, raw SSH uzerinden `cat` degil; log/conf/stats/backup/modul-deploy icin ham SSH degil `cloudpepper`).
2. **MCP baglanti hatasi teşhis prosedürü** (ASLA "sunucu kapali" diye
   varsayim yapma) — sirayla uygula:
   1. Hata mesajinin TAMAMINI oku. `WinError 10061` genelde MCP server'in
      localhost port'una baglanilamadigini gosterir, hedef Odoo'nun degil.
   2. `odoo_19`/`odoo_staging` bos donuyorsa config/env sorunudur: User env'de
      `MATIAMOBILITY_ODOO_*` var mi, degerler `.env` ile ayni mi?
   3. Hedef servisi dogrudan teyit et: `ssh_cloudpepper` ile
      `systemctl status odona-matia.cloudpepper.site.service` calistir.
3. **Env variable injection**: opencode.json'daki `{env:VAR}` substitution'lari
   PowerShell process'inin environment'ina baglidir. `.env` OTOMATIK yuklenmez.
   Her User-env degisikliginde `taskkill /F /IM OpenCode.exe` + tam yeniden acilis sarttir.
4. **OpenCode her zaman proje kokunde calistirilmali**: opencode.json traverse
   ile bulunur. Bu repo disinda calistirilirsa MCP server'lar baslatilmaz.
5. **MCP araci basarisiz olursa**, ayni isi built-in araclarla (`read`,
   `grep`, `glob`, `shell`) dene. Hata mesajini kullaniciya goster.
6. **Yikici islemlerden once onay al**: dosya silme, service restart, canli DB write.
7. **Credential'lari asla loglama** — `ODOO_PASSWORD` vb. degerleri ciktiya dahil etme.

## Environment & SSH

- **Server:** 199.247.4.124 (fra), Debian 13. Prod site `matia.cloudpepper.site`,
  servis `odona-matia.cloudpepper.site.service`, DB `matia.cloudpepper.site`.
  Staging: `test-matia.cloudpepper.site` (parent: prod, ayni server).
- **SSH Key:** repo `.ssh/id_ed25519` (Windows ACL kilitli tutulur).
  `scripts/connect_ssh.ps1` `.env`'deki SSH_* degerleriyle baglanir.
- **Remote Odoo Topology (CloudPepper, native — NO Docker):**
  - Runtime: Odoo 19 CE, `systemd`. Venv `<site>/venv/bin/python3`, binary `src/odoo-bin`.
  - Logs: ONCE `cloudpepper` `tail_instance_log` / `find_log_errors`; ham `tail -f <site>/logs/odoo-server.log` sadece cloudpepper yetmezse.
  - Common: `ps aux | grep odoo-bin`; `tail -f <site>/logs/odoo-server.log`.
  - Manager: `/usr/local/bin/cloudpepper-agent`. Deploy: `git push main` -> webhook otomatik pull (staging auto-upgrade ACIK, prod'da modul upgrade'i manuel).
- **Credentials:** `.env` (git-ignored), sablon `.env.example`. Secret asla loglanmaz, koda gomulmez.
