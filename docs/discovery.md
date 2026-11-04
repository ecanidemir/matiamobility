# Discovery - matiamobility Odoo 19 (temiz proje)

> Her seans bu dosyayı OKU, kalıcı bulguyu SONA ekle (overwrite YOK).

## Server (2026-11-04)

- IP 199.247.4.124 (fra), Debian 13, sistem Python 3.13.5.
- Site `matia.cloudpepper.site`, Odoo 19.0, servis active (SSH ile teyitli).
- SSH: `root` + `matiamobility_cloudpepper` anahtarı. Yollar `README.md`'de.

## Kararlar (matia projesinden taşınan)

- Hedef 19 CE fresh install; 20'ye hazır stack ama 20 kurulmaz.
- Temiz kalır: Projetgrup/OCA/3rd-party YOK; ihtiyaçlar `matiamobility_*` yazılır.
- Muhasebe + e-belge göç dışı (Sovos dışarıda, Nilvera faz-2).
- 15 kapanacak: arşiv 19 DB'sinde (`matiamobility_archive`), kapanış günü full dump + HTML.
- Infra-as-code: `noupdate="0"`, modül tek gerçek (`plans/odoo19_migration.md` §5b).

## İlk kurulum (2026-11-04, SSH teyitli)

- Servis `odona-matia.cloudpepper.site.service` active, PostgreSQL 17-main, Odoo 19.0 FINAL.
- DB adı `matia.cloudpepper.site` (`odoo.conf`: `db_name`, `list_db=False`, `workers=2`, `proxy_mode=True`).
- Admin login `admin` (id 2, tek aktif kullanıcı); şirket `My Company` (id 1, henüz TR unvan verilmedi),
  para birimi TRY (id 31) + ülke Türkiye (id 224) doğru.
- `.env` oluşturuldu (URL/DB/username/transport dolu, PASSWORD kullanıcıda).
- Windows OpenSSH notu: `.ssh/id_ed25519` ACL'i `icacls /inheritance:r + /grant:r "enes:(R)"` ile kilitlendi, yoksa ssh reddeder.
- Env notu: OpenCode `{env:...}` process env okur, proje `.env`'sini OTOMATİK YÜKLEMEZ (matia da aynı: `MATIA_*` Windows Kullanıcı-düzeyi env'de). Çözüm: `.env` → `[Environment]::SetEnvironmentVariable(k,v,'User')` ile 5 değişken Kullanıcı düzeyine yazıldı; **ancak `service restart` YETMEZ** (Desktop ana process'i eski env ile yaşar) — tam çözüm `taskkill /F /IM OpenCode.exe` + yeniden aç. Her User-env değişikliğinde tam restart şart.
- Parola notu: ilk verilen parolada sondaki `.` eksikti → XML-RPC `False`, JSON-2 `401` verdi. Doğru parola + **xmlrpc** ile MCP→Odoo OK. (JSON-2 + doğru parola kombo'su test edilmedi; `.env` TRANSPORT=`json2` yazıyor ama aktif Kullanıcı-env `xmlrpc` — bilerek orada.)
- CloudPepper MCP (`cloudpepper` remote, OAuth kullanıcıda) bağlandı: server `Cloudpepper 199.247.4.124` (available), instance `matia.cloudpepper.site` (started, id `01a1a84c-...`).

## F1 smoke (2026-11-05, MCP salt-okunur)
- `res.company`: 1 kayıt (`My Company`, TRY) — TR unvan henüz verilmedi.
- `stock.warehouse`: 0, `stock.location`: 0 — Stok uygulaması kurulu DEĞİL.
- Kurulu modül: 14 (base only); `l10n_*`, `stock*`, `mrp*` YOK. `res.users`: sadece `admin` aktif.
- Sonuç: bağlantı yeşil ama F1 exit (l10n_tr + depo/lokasyon iskeleti) için app kurulumları bekliyor.

## GitHub + CloudPepper attach (2026-11-05)

- Repo: `ecanidemir/matiamobility` (private) oluşturuldu + ilk push yapıldı (`8b4361f`, 8 dosya; `.env`/`.ssh`/`scratch` gitignore'da).
- `.env.example` + `.gitignore` argerobotik düzeninden alındı.
- Attach BLOKLU: private repo'ya workspace GitHub App erişimi yok (`attach_git_addons` → App cannot access). Çözüm kullanıcıda: GitHub → Settings → Applications → CloudPepper → Configure → repo erişimine `matiamobility` ekle. Sonra attach + `set_module_auto_deploy` (webhook AÇIK, auto-upgrade KAPALI — kullanıcı kararı) ben yapacağım.
- Kararlar (kullanıcı): private repo; webhook ON; auto-upgrade OFF (argerobotik modeli, manuel Upgrade).
- 2026-11-05: deploy-key ile attach KABUL edildi (SSH URL, branch main, module id `01a1a874-...`). Worker QUEUED — `list_managed_modules` henüz boş; `set_module_auto_deploy` (webhook ON / auto-upgrade OFF) modül görününce uygulanacak. Instance `started`, Odoo core `19.0`.
- 2026-11-05: API attach'ı sonuç vermedi (modül listeye düşmedi). Panelden `Add Git repository` denendi → `Permission denied (publickey)`: panel API'den FARKLI deploy key kullanıyormuş. Paneldeki key GitHub'a eklendi → Retry BAŞARILI. Modül `01a1a878-...` listede (branch main). Ayar: webhook ON, auto-upgrade OFF, auto_requirements ON. Akış hazır: `git push` → auto-pull → manuel Upgrade (panel Update now / Apps).
- 2026-11-05: GitHub webhook (push → CloudPepper URL) repo'ya eklendi. Test push'u (`848368b`) diskte doğrulandı (`extra-addons/matiamobility.git-*/docs/discovery.md` içinde) → **hat YEŞİL**. Not: sunucudaki kopya dotfile/dotdir içermiyor (`.agents`, `.env.example`, `.gitignore` yok) + `git archive` çıktısı (`.git` yok) — ekstra güvenlik katmanı.
