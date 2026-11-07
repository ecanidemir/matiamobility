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
- Parola notu: ilk verilen parolada sondaki `.` eksikti → XML-RPC `False`, JSON-2 `401` verdi. Doğru parola + **xmlrpc** ile MCP→Odoo OK (`.env` ve Kullanıcı-env `xmlrpc`'ye hizalandı). JSON-2 + doğru parola kombo'su test edilmedi.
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

## F1 rehberli kurulum (2026-11-05, ilk rehber oturum)

- MCP'de SADECE 19 (`default`) bağlı; 15 MCP'de yok ama `MATIA_*` User-env mevcut → 15'ten salt-okunur XML-RPC okunabiliyor (bu oturumda şirket/depo/kullanıcı çekildi). Röle oturuma gerek yok.
- Sıra kararı: multi-company (15 deseni) → Faz C önce, sonra B. 15 gerçekleri: TR unvan + US Inc., depolar IST/WHTR + SLC/WHUS, 8 aktif user (@matiamobility.com).
- Kurulan: stock + mrp + l10n_tr (yalnızca `Türkiye - Accounting`; Nilvera/e-İrsaliye KURULMADI, faz-2). Modül 14→59. tr_TR aktif. Kullanıcılar F2'ye ertelendi (karar).
- Hata dersi: aggregate_records `__count` measures Fault veriyor → dağılım için search_read kullan (errors-log + Mem0'a işlendi).
- Restart prosedürü: panelden (`My CloudPepper → instance → Restart`) veya deploy sonrası `Update now`; Odoo servisi `odona-matia.cloudpepper.site.service`. F1'de restart gerekmedi.

## 15 config envanteri (2026-11-05, F2 hazırlık — salt-okunur çekildi)

- Kategori (8): Manufactured/Purchased/Subcontracted = fifo + real_time; All/Saleable/Spare/Expenses/Deliveries = standard + manual (Spare'da FIFO çıkış kuralı var). Şablon: 1084 fifo / 90 standard.
- Operasyon tipleri (13): her depoda Receipts/Internal/Delivery/Returns/Manufacture + NCR (IST'de Resupply Subcontractor fazladan). 19'da şu an 6 (Receipts/Delivery/Manufacturing × 2); Internal/Returns/NCR/Resupply F2 + base modül işi.
- UoM: 24 aktif. Fiyat listesi: `Pricelist TRY` (TRY) + `Price List` (USD). NCR lokasyon: `NCR Alanı` (IST) + `NCR Storage` (SLC).

## F1 kapanış (2026-11-05, rehber oturum sonu)

- Kapsam: 2 şirket (TR/US) + 2 depo (IST/SLC) + stock/mrp/sale/purchase/contacts + l10n_tr/l10n_us + 10 kategori (AVCO/standart, TR periyodik/US perpetual, FIFO) + TR/US hesap eşleşmeleri (çift model teyitli) + mail (giden+gelen) + 3 yedek planı. Modül 14→76, kategori 3→10.
- Smoke: şirket=2, depo=WHTR+WHUS, kategori=10, modül=76, kullanıcı=admin, tr_TR aktif. Ertelenen: kullanıcılar (F2), catchall Google teyiti, US Cash (gereksiz).
- İlke kararları: OCA/3rd-party yok; her muhasebe kararı çift-model teyitli; yazma izni kalıcı açık ama her yazma ayrı onaylı.
- F2'ye kalan: 15'ten master veri (ürün/BOM/partner/UoM/fiyat), 8 kullanıcı, NCR + Internal/Returns/Resupply (base modül), banka + kilit tarihleri, transfer fiyat marjı + mali müşavir kapanış provası.

## MCP + skill + rules idealizasyonu (2026-11-05, argerobotik referanslı)

- argerobotik yapısı uyarlandı: opencode.json (fs_modules + ssh_cloudpepper + plugin + instructions genişledi; postgres/staging tek instance notuyla yok), 14 skill + lock(18), /dev-flow + /log-error + odoo-reviewer, rules.md + dev_flow + AI.md, log/error-logger plugin, 3 script; f1-kurulum inline komutu kaldırıldı (F1 kapalı).
- argerobotik tecrübesi taşındı: 106 satırlık errors-log tarandı, 10 taşınabilir desen HOT.md'ye (11 satır) + Mem0'ya (10/10) yazıldı; arge'ye özgüler (mbom/QC/fason/staging) elendi.
- Doğrulama: opencode.json + skills-lock.json JSONC geçerli, lint temiz (5 log + 11 HOT), secret taraması temiz (.env.example'da yalnızca boş şablon değerler).
- Yürürlük için gerekli: `taskkill /F /IM OpenCode.exe` + tam yeniden açılış (yeni fs_modules/ssh/plugin sunucuları ancak o zaman ayağa kalkar); açılışta MCP listesinde odoo_19 + cloudpepper + fs_modules + ssh_cloudpepper görülmeli.
- errors-log formatı lint'e hizalandı (5 satırın başındaki `- ` kaldırıldı, içerik aynı).

## Restart sonrası yapılandırma denetimi (2026-11-05)

- Canlı test 4/4 yeşil: fs_modules (read OK), odoo_19 (2 şirket doğru isimle), ssh_cloudpepper (`active`), cloudpepper (instance `started`). Restart başarılı, yeni sunucular ayakta.
- Sarkan referanslar kapatıldı: `setup_new_machine.ps1` + `install_env_loader.ps1` uyarlanıp eklendi (MATIAMOBILITY/MATIA env listesi, postgres bölümü çıkarıldı); DryRun TAMAM. README SSH yolu repo key'e hizalandı.
- Kalan minör notlar: `dtg-base` lock'ta var yerelde yok (argerobotik'te de aynı — remote çözülüyor, sorun değil); fs allowed-dir olarak proje kökünü raporluyor (built-in read ile aynı erişim, gerileme yok); yeni dosyalar henüz commitlenmedi.

## F2 M2 envanteri (2026-11-05, 15 salt-okunur + 19 MCP)

- `docs/f2_setup_state.md` açıldı (F1 şeması: Sabitler + M1-M4 fazları; Kararlar/Açık sorular boş; Doğrulama logunda 2 satır). `docs/f1_setup_state.md` arşiv, dokunulmuyor.
- 15 gerçekleri (`scratch/m2_inv15.py`, şifre loglanmaz): UoM 24 aktif; kategori 8 (All + 7 alt; Manufactured/Purchased/Subcontracted fifo+real_time; All/Saleable/Spare standard+manual); template 1174 aktif + 9 arşiv; tracking none 1022 / lot 139 / serial 13; type storable 1096 / consu 68 / service 10; kategoriye göre Purchased 575, Subcontracted 364, Manufactured 145, Spare 69, All 12, Deliveries 5, Expenses 4, Saleable 0; supplierinfo 1563 (şirket TR 1393 / US 109 / şirketsiz 61); pricelist 2 (TRY 2 item, USD 121 item).
- 19 karşı taraf (MCP salt-okunur): şirket 2 doğru; kategori 10 (All+9, F1'den); ürün/supplierinfo/pricelist 0; UoM 20 (Minutes, ml, KWH, Pack of 6 gibi 19-varsayılanları var; 15'ten cm, in³, fl oz US, qt US, ft³, m³, km, mi eksik; `t`→`Ton` eşleşmesi teyit bekliyor).
- 19 API farkı (fields_get ile kanıtlı, ezber değil): `uom.category` modeli 19'da YOK; `uom.uom`'da `category_id`/`uom_type` YOK, yerine `factor` (Absolute Quantity) + `relative_factor`/`relative_uom_id` var. `product.template.type` 19'da `consu/service/combo` (15'te `product/consu/service`); `tracking` ve `property_valuation` (periodic/real_time) aynı. UoM create adımı fields_get'li yazılacak (HOT odoo19-xml-ezber-kalibi).
- MCP notu: yanlış/olmayan alan adıyla `search_records` `success:true + count:0` dönüyor (hata vermiyor) — 0 sayımlarında önce alan adını fields_get ile doğrula.
- Operasyonel ders (errors-log + Mem0'a işlendi): `$env` secret içeren komut çift tırnaklı `-Command "..."` içine gömülmez (dış shell genişletip hata çıktısına düşürür); değer içermeyen kısa komut + process env okuyan scratch scripti kullan.

## Tema staging (2026-11-05, B yolu — pinli thirdparty)

- Karar: `thirdparty/` altında pinli kopya (submodule YASAK — CloudPepper `git archive` submodule içini boş getirir). `web_responsive` OCA/web 19.0 @ `80f85e9` (tek dizin, depends: web/web_tour/mail); `muk_web_appsbar` Store zip'i kullanıcıdan bekleniyor. MuK tam tema EE ister, CE'de parça (AppsBar/Colors) kullanılır.
- Push `1c4df05` prod diske indi (`thirdparty/` görünüyor, kurulmadı — güvenli); test-matia çekmesi gecikti, panelden Update now gerekebilir. Sıradaki adım: test-matia'da Apps List + kurulum (canlı write — ayrı onaylı).
- 2026-11-05 20:18 UTC: CloudPepper MCP (bu oturumda yeni açıldı) ile staging update yapıldı: `update_module_branch` (test-matia, main refresh) → pull + restart, servis active, `thirdparty/` diskte doğrulandı. Manuel SSH kopyası agent pull ile ezildi (aynı commit, sapma yok). Hata dersi: MCP yok varsayımıyla el işçiliğine girmeden önce katalog/ad-alanı tekrar aranmalı (errors-log + Mem0'a işlendi).

- 2026-11-05 20:3x UTC KRİTİK BULGU: Odoo `addons_path` girdisinde depth-1 manifest yoksa girdiyi `invalid addons directory ... skipped` ile atar (prod logunda da var). `thirdparty/` altı görünmezdi; dahası `matiamobility_base` henüz manifestsiz olduğundan extra-addons baştan beri İKİ instance'ta da inertmiş. Çözüm: canlı addon repo kökünde (`web_responsive/`, commit `9103dcf`). Ders errors-log + Mem0'a işlendi; `matiamobility_base` yazılırken manifest ŞART (yoksa modül yüklenmez).
- 2026-11-05 20:26 UTC: `web_responsive` 19.0.1.1.1 staging'e kuruldu (CLI `-i`, tr.po dahil yüklendi), servis active, 79→80 modül teyitli. Bakılabilir: test-matia → fullscreen app menü + `is_redirect_home` kullanıcı tercihi.
- 2026-11-05 20:4x UTC: repo kökü temizlendi — `web_responsive/` silindi (`481c60e`), canlı kaynak OCA modülü (`web.git-*/web_responsive`, agent `addons_path`'e otomatik ekledi). Tek kaynak + `installed` teyitli. Kural: 3rd-party kod repoda durmaz; OCA varsa direkt modül (`dirs`), yoksa (MuK zip) ayrı thirdparty repo.

## Prod eşitlemesi S2P (2026-11-05, staging → prod doğrudan kopya)

- Sıra (kullanıcı onaylı): taze prod yedeği (`01a1adcf`) → Apps List + `matiamobility_base` 1.2.0 kurulumu (1053 daire) → OCA `web.git` attach + `web_responsive` 19.0.1.1.1 (staging ile aynı sürüm) → ürün 1157 → kontak 415 → maliyet 1329. Prod 79→81 modül. TCMB çalışması stash'te bekletildi (ortak repo+main iki diske de iner — push kazası önlemi).
- Sonuç: tmpl aktif 1049/arşiv 108 + partner aktif 404/arşiv 17 iki tarafta birebir; E3PCM203 TR 6951.2 / US 195.0 iki tarafta OK. Supplierinfo/pricelist iki tarafta da 0 (kapsam dışı, eşit). Scriptler: `scripts/migrate_from_15/s2p_{products,partners,costs}.py` (ilişkiler isim/kod ile eşlenir, klon-orijinal 6 kayıt atlanır).

## TCMB kur (2026-11-06, base 2.0.0)

- Reviewer bulguları düzeltildi: xpath `//sheet` staging'de doğrulandı; depends account→base (gereksizdi); backfill tüm TRY şirketlerine yazar, tatil günleri skipped. Commit `08060d4` push → iki disk çekti.
- Staging testi: upgrade 2.0.0 OK, cron kaydı aktif/günlük, canlı çekme USD 0.02001645 (05.11), backfill 4 gün = 3 created + 1 skipped + 0 error, EUR aktivasyonu sonrası EUR 0.01780903 yazıldı.
- Prod: taze yedek `01a1aff0` (~21MB) sonrası upgrade 2.0.0 OK, canlı çekme USD aynı kur, cron aktif. Günlük işleyecek.

## Tedarikçi + fiyat (2026-11-06, 15 → staging)

- Kapsam (kullanıcı onaylı): supplierinfo 1549/1563 (14 düşen: 7 taşınmaz + 7 master-dışı arşiv), pricelist 2 aktif liste + 123 sabit fiyat satırı.
- İki hata yakalandı: (1) M4'te silinen 2 mükerrer karta giden 127 satır Fault verdi → aynı adlı gerçek karta otomatik tamir (`m2_supp_price.py` içinde); (2) ilk tur şirket alanını çekmeden yazdı (1422 satır şirketsiz) → geriye dönük onarım 1363 düzeltme. Ders: `search_read` alan listesi eksikse `dict.get` sessizce None döner — şirket/ülke gibi ayrıştırıcı alanlarda okunan alanları sayımla çaprazla.
- Doğrulama: supp 1549 (TR 1384 + US 106 + boş 59), para TRY 1212/EUR 133/USD 204 (15 ile fark -14 ✓); USD liste + TR şirket kartındaki 3 satır 15 fiyatlarıyla birebir. Prod'a geçiş kullanıcı onayında bekliyor.
- Prod (2026-11-06): yedek `01a1b04f` sonrası `--prod --write` 1549 + 2 liste/123 item, 0 fail; dağılım staging ile birebir (şirket kartları ad-eşleşmesiyle bağlandı).

## Rota onarımı (2026-11-06, product_selectable bulgusu)

- 19 BULGUSU: `product_selectable=False` rotalar write'ta sessizce düşer (hata yok); M2'de 1157 ürünün rotası boş kalmış. Kanıt: selectable kapalıyken write True dönüp boş okundu, açılınca tuttu. Ders errors-log + Mem0'da.
- Düzeltme (`m2_routes.py`): Buy/Manufacture/Resupply-on-Order açıldı + master rota yazıldı (M3M2MN10 özel: Manufacture+Resupply). Staging: 1157 ok, 1049 aktif + 108 arşiv rotalı, test ürünü silindi. Prod dry-run temiz, yazma bekliyor.
- M3M2MN10 notu: rota yargısında üst fason BOM (M3M2PB10→Lehmann) kontrol edilmeden konuşuldu, düzeltildi — where-used kuralı errors-log'da.

## 3-kural teyidi + Resupply (2026-11-06)

- K1 (Buy+purchase_ok→tedarikçi): doğrulandı; tek gerçek eksik N1LBRN25 (kaynakta da yok, manuel). Kitler sale-only, kapsam dışı.
- K2 (Manufacture→BOM): 5 sapma (Cup holder, Foot Plates, Handle Weld ×2, Tray) — Manufacture staging'de kaldırıldı; Weld'lerin üst kodları M2H1SN50/60 (15'te aktif BOM'lu, staging'de arşivli — tutarlı).
- K3 (fason bileşen→Resupply): 15'te 314/315 doğru; staging'e 314 eklendi (`m2_routes.py --resupply-only`, mevcut rotanın yanına). Toplam 315/315.
- AÇIK: 3 aktif üründe 15 sale_ok=True iken staging False (M2 kuralı vs 15 gerçeği) — kullanıcı kararında.
- Karar (2026-11-06): Cup holder / Foot Plates / Tray satışı açılmayacak (staging sale_ok=False kalır, M2 kuralı geçerli).

## M3 BOM (2026-11-06, 15 → staging)

- Kapsam: 504/506 aktif BOM (2 düşen doğru: kodsuz TekRMD + arşiv M2WHAN02) + 1456 satır (91'i düşen BOM'ların) + 146/146 operasyon + 6 iş merkezi. Fason taşeronların tamamı eşleşti, bekleyen BOM yok.
- İş merkezi: TR 750 TL (kullanıcı kararı), SLC 30$; takvim şirket bazında, tz Europe/Istanbul.
- İki hata: (1) varyant haritası ilk turda yalnız BOM başlıklarıyla kuruldu → 327 fail; satır ürünleri eklenince retry temiz. (2) Paylaşılan BOM + şirketli merkez (E2BCAN03/SLC) 19'da geçersiz → BOM operasyonun şirketine çekilir (`m3_bom.py` içinde).
- Prod dry-run'u + prod yazması kullanıcı onayında.

## M3 onarımlar (2026-11-06)

- Arşiv kuralı: ürünü arşivli 17 BOM arşivlendi (TEKRMD04 dahil); kural scripte eklendi.
- Süre: 19'da `time_cycle` hesaplanır (yazılamaz), geçmişsizken manuele düşer; manuele yazılmadığı için hepsi 60'tı. 15 `time_cycle_manual` değerleri yazıldı (145 onarım), mod `auto` kaldı, "son N" (3/10) 15'teki gibi. Dağılım artık temiz (3/5/6/7/8/10/15/20...).

## Staging üretim denetimi (2026-11-06, prod öncesi)

- 8 başlık: satırsız 0, arşiv-üründe aktif BOM 0, taşeronsuz fason 0, süresiz/merkezsiz op 0, aktif rotasız ürün 3 (bilinenler), BOM-ürün şirket farkı 499 (15'te 500 — kalıtsal, ihlal değil).
- Operasyonsuz 2 normal BOM (M2H1SN05, M2CHWN02): 15'te de operasyon yok — tek adımlı montaj, sadık aktarım.
- Operasyon kuralı (kullanıcı): maliyet Gerçek zaman + Hesaplanmış + son 3 iş emri. 15'te maliyet alanı yok (19 default actual ✓); tek batch-10 (N2TRAN06) 3'e çekildi; kullanıcının eklediği 2 op (Metal İşleme-020, Kaynak-015) ayarlarıyla doğru. Toplam 148/148 uyumlu; kural scripte sabitlendi.

## M3 prod (2026-11-06)

- Sıra: yedek `01a1b184` → İş Emirleri → rota (1157 + resupply 314) → BOM (6 WC + 504 + 1456 satır + 146 op, 0 fail) → kullanıcının 2 staging op'u prod'a eklendi. Prod=staging (148 op).

## NCR (2026-11-06, tasarım bekliyor)

- Karar: standart/OCA kalite yok; `matiamobility_ncr` custom yazılacak (ayrı oturum, `plans/ncr_module.md` girdi dosyası).
- 15 gerçekleri: 206 transfer (203 done), 206/206 HTML not formu, 147 kayıtta 193 ek, 274 hareket satırı. 19 CE'de Quality yok (doğrulandı).

## Operasyon tipleri (2026-11-06)

- Returns: 15'te depo açılışıyla otomatik gelmiş (standart); 19'da ayrı tip yok (16.4'te kalktı, Return butonu + ters transfer). Default akışta kalınacak.
- SLC Internal: F1 depo ayar kaydında OdooBot otomatik arşivlemiş; staging'de geri açıldı. Kural: depo ayarı sonrası tipler kontrol edilir.
- SLC fason: 15'te de pasif + US fason BOM yok → 19'da bir şey yapılmadı.
- SLC Resupply Subcontractor arşivlendi (15'te de pasif; bağlı 3 kural uyuyor, kullanan ürün yok).

## Kilit tarihi (2026-11-07)

- 19'da `period_lock_date` yok; `fiscalyear_lock_date` (+tax/sale/purchase/hard) var. Mali yıl kilidi 01.01.2026 iki şirkete, staging+prod'a yazıldı. Banka: IBAN yok, açılmadı.

## Kapanış hazırlık (2026-11-07)

- Lot/seri: 3948/3951 staging'de (3 düşen: taşınmaz ürünler).
- Lokasyon: 150 internal açıldı (NCR hariç; Subcontracting eşdeğerliği not edildi). PowerShell `>>` log bozmuştu, temizlendi.
- Ödeme koşulları: 4 eksik açıldı (14/70 gün + 2 split; 19'da balance→percent, days→nb_days, option→delay_type).
- Vergi: web+plan karşılaştırması — tevkifat seti 19'da hazır (132→23, 133→24), %10→35; %18 karşılığı yok, güncel %20'ye çekilecek (3 satır arşivde kalıyor, işlem yok).

## Kapanış belgeleri (2026-11-07, staging)

- Taslak (açık işler): PO 54 + MO 274 + SO 13, 0 fail. Kısmi üretim/teslimat sıfırdı; Hizmet satırları düştü.
- Arşiv (iptal, hareketsiz): PO 134 + SO 141 + MO 1455, 0 fail. Dersler: 19 satır vergisi `tax_ids`/`product_uom_id`; iptal metodu None-dönüşü başarıdır (state ile doğrula); stale ortak tamiri cutover'a eklendi.
- Prod yazması kullanıcı onayında. 15 dondurma bekliyor (sayılar oynuyor).

## Kapanış TR düzeltmesi (2026-11-07)

- TR'de 13 açık SO'nun 12'si teslimli + 1'i sadece nakliye satırlı çıktı; taslakların 13'ü de US'miş. Kural düzeltildi: taslağa girmeyen HER belge arşivlenir → TR 13/13 arşivde. Final: taslak PO 54/MO 274/SO 13, arşiv PO 136/SO 149/MO 1455.
- Tarih/para onarımı: taslak+arşivde 15 tarihleri yoktu (761 belgeye yazıldı); arşiv SO'da para/liste de yoktu (S00168: USD+Price List düzeltildi, 148 onarım). Dağılım: arşiv SO USD 114/TRY 35, arşiv PO TRY 96/USD 31/EUR 9.
- Vergi onarımı: 19 ürün varsayılan vergisini satırlara otomatik yazıyordu (15'te boşken). Taslak+arşiv PO/SO'da vergi açıkça yazılıyor (yoksa boş). Dağılım: PO 34/731 + boş/526 + 35/8 + 24/3 + 23/1; SO 31/3 + boş/646 — 15'le tutarlı.
- Numara/sayaç: 2071 belge 15 numarasına döndü (S00168→SO/26-00078 ✓); SO/PO/MO + 9 operasyon sayacı 15 formatında (yıl aralıklı, devam numaralı).
- Durum eşitleme: 15'te onaylı 13 SO + 54 PO + 185 MO staging'de onaylandı. Ders: PO onayı fason ÜE otomatik açar; SBC sayacı gerideyse isim çakışır → 4 üretim/fason sayacı max+1'e çekildi (arşiv dahil).

## NCR modulu v1 (2026-11-07, kodlandi - staging testi bekliyor)

- Modulu yazildi: matiamobility_ncr (19.0.1.0.0): NCR baslik+satir, wizard, 5 karar, degerlendirme kapisi, paralel NCR, TR+EN, QWeb form+etiket. Kod oncesi fields_get + canli kaynak (stock_scrap.py, picking/move metotlari) + odoo-reviewer denetimi tamam (kritik yok, 7 bulgu kapatildi).
- 19 BULGUSU: NCR lokasyonu 19 DBde YOK (15ten tasinmamis) -> post_init_hook depo basina NCR olusturur; MOda lot_producing_id YOK -> mamul bagi move_finished_ids ile.
- Siradaki: git push -> staging kurulum + 5 karar uctaan-uc testi + M4 dry-run (206/274/193). Prod yazma ayri onayli.

## QC karari (2026-11-07)

- NCR, QCnin parcasi: tek modul matiamobility_qc (plan + kontrol + NCR). Menu Kalite. Plan sablon bazinda versiyonlu, kontrol MO basina bir (bolunmus seri MOlar ayri), irsaliyede satir/urun/lot basina bir. Kalan satirdan tek tusla NCR.
- Kurulum beklemede (kullanici karari); push yok.

## QC plan formati (2026-11-07)

- Format: qc_plans/<SABLON_KODU>/plan.md (Markdown + ## Kriterler) + opsiyonel cizim.pdf. Script: scripts/qc_plans_import.py (--write/--export/--only/--prod; staging varsayilan). Revizyonda eski pasif + yeni rev, kaynak md + PDF ekte. Plan PDF baskisi modulde (revizyon damgali).

## QC tam denetim (2026-11-07)

- odoo-reviewer 12 baslik buldu: 6 kritik (yetim stok silme, create/copy bypass, kapanis stok kontrolu, vendor dest, wizard yetki sarmalama) + tr.po 40 ceviri + buton gruplari + rapor duzeltmeleri kapatildi. py_compile + XML temiz.
- Bilincli kararlar: verdict tavsiye (gecen de NCR acabilir), submitted once taslaga doner, kopya yok, create taslak (migrasyon flag istisna).
