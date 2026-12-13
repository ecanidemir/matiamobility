# Orkestrasyon kalıcı notları (matiamobility)

## Ortam / erişim
- User-env: `MATIAMOBILITY_ODOO_*` = PROD (`matia.cloudpepper.site`); `MATIA_*` = Odoo 15 kaynak. Staging: `odoo_staging` MCP (`https://test-matia.cloudpepper.site`, DB `test-matia`, aynı kullanıcı/parola; yazma serbest). `odoo_19` = prod (yazma `ask`). Worktree scriptleri staging env kullanır.
- GitHub Actions kotası yetersizse 3 job da "not started" döner (kod hatası değil). Onaylı yedek: staging sunucusunda `/tmp/ci-manual-*` + geçici `ci_manual_*` DB + workflow test komutunun aynısı + sonrasında DB/dizin temizliği. Prod DB/restart yapılmaz.
- Kredi kısıtı (2026-11-26 07:xx): geçici olarak yalnız `opencode/hy4-flash-free` kullanıldı; KULLANICI KREDİ ALDI (model) — artık `opencode-go/muse-spark-1.3-contributor` kullanılabilir. Yeni alt ajanlarda model AÇIKÇA geçilir; ücretsiz model yalnız kullanıcı tekrar kısıt bildirirse.
- CI KOTA YOK (2026-11-26, kullanıcı): `gh workflow run/dispatch` + `wait_ci` KULLANILMAYACAK (cevap gelmez). Tum dogrulamalar staging sunucusunda manuel kosu ile (dal-tabani agac + md5 + ayni test komutu + temizlik). Kota donusu kullanici bildirecek.
- CI GERI DONDU (2026-12-04): repo public yapildi, kota engeli kalkti (run 47308407917: lint-report + planning yesil; test 0 failed + 13 pre-existing error — main'deki kod/test sorunu, pp-04/pp-05 disi). `gh workflow run/dispatch` + `wait_ci` YENIDEN gecerli yol; manuel staging yedek konumda.
- OTURUM TALİMATI (2026-11-26, kullanıcı): gri alan sezildiğinde BİRİKTİRME, o anda prompt'uyla birlikte DOĞRUDAN SOR (uzman modele veya kullanıcıya — hangisi uygunsa). Soru sormak için tur/ayar beklenmez.
- CI kapsama tuzağı: `.github/workflows/odoo19-tests.yml` `test` job'u purchase/inventory modüllerini kurar ama `--test-tags` yalnız base/qc/manufacturing — purchase testleri çalışmaz. "CI komutunun aynısı" ile doğrulama yanıltıcı olur; manuel testte `/matiamobility_purchase` tag'i AYRICA koşulmalı. Bilet: `ci-test-tags-purchase-gap`.
- Staging dosya transferi: repo `.ssh` key'i ile `scp` CALISIR (manuel base64 relay'e gerek yok; onceki "scp bloklu" varsayimi yanlisti). `su odoo` nologin verir → `runuser -u odoo` kullan.
- /tmp KANIT KAYBI dersi (2026-12-09): pp04n agac + test log bir koordinasyon turu icinde yok oldu (tmpwatch veya kardes oturum suphelisi; DB kaldi). Kritik kanit (fail imzalari, degerler) TESPIT ANINDA bilete islenecek; /tmp + scratch DB kalici arsiv DEGILDIR. Temizlik onayi verilirken "kimin ihtiyaci var" degil "bilet kaydi tamam mi" sorulacak.
- STAGING ARTIK TEMIZLIGI (2026-11-26, koordinasyon): eski kosu DB + /tmp agac/log/tar kalintilari temizlendi (`ci_manual%` 0, /tmp temiz). Kural: her kosu SONRASI worker temizlik ister + orchestrator bagimsiz dogrular (rapor + `ls`).
- UYARI (tutanak): b13b2b1'de date-fix'e ragmen ayni hatayi veren bir kosu raporu geldi — agac SHA'si dogrulanamadi (olasi bayat agac); gecerli hukmun tek kaynagi md5-dogrulamali taze kosudur.
- Staging temizlik deseni: DB drop + /tmp silme her kosu SONRASI zorunlu; desen TUM artefakt adlarini kapsamali (`/tmp/ppXX*`, `*.tar`, `*.sh`, `*.log`, `*-md5*.txt`, nohup ciktilari) — eksik patern artik birakir.
- Cherry-pick notu: baska worktree'de checkout'lu dali baska worktree'den rebase ETME (worktree kilidi); tek commit'lik degisiklikte cherry-pick + review temizdir; orijinal dal superseded olarak kalir (`-D` zorlanmaz).
- Stall tespiti: child session created/updated zamanı sabit kalıp sunucuda süreç/DB/tmp izi yoksa worker'ı değiştir; eski oturumu recovery için bırak, aynı biletle yeni free-model worker aç.

## Başarısız yaklaşımlar (tekrar ödeme)
- "Staging erişimi yok" hükmü: bir worker `odoo_19` MCP'yi staging sandı ve boş döndü; oysa önceki tur aynı kimlikle XML-RPC kullanmıştı. Erişim hükmü vermeden önce repo'daki çalışan desen + önceki tur yöntemi okunmalı; aynı oturuma düzeltme verip retry yeterli.
- Worker testleri lokalde Odoo runtime olmadan "CI'da koşacak" diye bırakabilir; kırmızı/yeşil kaniti olmadan teslim sayılmaz. Bu durumda sunucu içi manuel kosum zorunlu.
- Review bulguları implementer self-review ile kapanmaz; her teslimde bağımsız `code-reviewer` + (kotaysa) manuel test kaniti gerekir.

## CI kapısı (kalıcı kural, 2026-12-04 — yarım iş yasağı)
- `dev_flow.md §5` dal-akışı + §5-madde-9 main-izlemesi TÜM oturumlarda zorunlu: doğrudan main'e push YOK (hotfix hariç, kullanıcı onaylı); `qc-*` dal → push → `wait_ci` yeşili → merge → main push → `wait_ci -Branch main` yeşili → o zaman `done`.
- Kırmızı main'de yeni merge YOK; önce fix-forward bilet, yeşil sonra normal akış.
- Branch protection BİLEREK YOK (doğrudan main push + webhook deploy akışını bozar; kapı prosedüreldir). Tekrar önerme.
- Bilet `done` hükmü için CI kanıtı şart: koşu ID + 3 job sonucu (test/planning/lint-report) bilete işlenir.
- PUSH SONRASI KURAL (2026-12-04 dersi, iki kez ıskalandı): izleme sözü YETMEZ — `wait_ci` (veya `gh run watch`) push ile AYNI turda koşulup sonucu görülmeden kapanış mesajı yazılmaz. "Takip edeceğim" deyip tura kapatmak YASAK.

## pp-01/pp-03 notları (2026-11-25)
- pp-01 kararı: 5. OCA modülü `purchase_stock_price_unit_sync` bağlanır + özel "Fiyatı İşle" (§7). 18.0 AVCO-sync modülleri 19.0'a migrate edilmemiş; port yeniden yazım.
- pp-03 alan kararı: tahmini fiyat `price_unit`'te, ayrı alan yok; 0-fiyat confirm/validate bloksuz.
- pp-03 ENTEGRASYON (2026-11-26, main=`2af247c`): test-only 12 test, review 3 tur, GitHub CI kota nedeniyle staging sunucusunda manuel koşu (md5 birebir, 12/12 YEŞİL), fast-forward + kapı tekrarı + push main, dal/worktree temizliği. Bump yok → staging `-u` tetiklenmez.
- pp-05 tuzakları: `remaining_qty` search `>` desteklemez; `product_uom_id`; `type`+`is_storable`; basit kalan-oranı karışık tarihte çürütüldü (ölç/tahmin etme).
- Eski worktree'ler (`calm-*`, `curious-lagoon`, `hidden-circuit`, `planning-19`, `proud-tiger`, `wt-qc-*`, `inv-product-pdf-*`, `qc-ncr-ux-*`, `wt-qc-fix2`) önceki oturumlardan; bu orchestration'da açılmadı ve dokunulmadı. Sahiplik/aktivite teyit edilmeden temizlenmez.
- `opencode.worktree_remove` yalnızca kendi envanterindeki worktree'leri görür; bu orchestration'da shell ile açılan worktree'ler araç listesinde yok → temizlik için Git native `git worktree remove <path>` (force YOK, dirty ise reddeder) kullanıldı; önce `git status` + SHA + delil kaydı doğrulandı.
- ALT-AJAN ARIZASI (2026-12-11): `general` + `researcher` dahil TÜM subagent başlatmaları `invalid_request_error: only "auto" is supported for tool_choice` ile düştü (3/3). Provider tarafı sistemsel kırık; tekrar deneme YOK (yeni kanıt yok). Mod: parent-direct — audit/implementasyon/analiz parent'ta doğrudan, bağımsız review ATLANIR (kayıt düşülür, "review geçti" iddia edilmez). Düzelince normale dön.
