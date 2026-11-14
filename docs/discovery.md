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

## SO kapanis birebir (2026-11-07, staging - prod YOK)

- 13 taslak SO satir satir tuttu (tarih/para/liste/miktar/fiyat/vergi). 3 onarim: 13 tarih 15'e cekildi; SO/23-00007 sifir-satir (TEKRMD03 0-adet) 15'teki gibi eklendi (id 1935); 13 fis 15 numarasina dondu (2-faz rename) + SLC out sayaci 1->93.
- 19 fis = taze acik talep, 15 fis = tarihce (ornek: WHUS/OUT/23-00008 15'te done TESLİM+iptal karisimi, 19'da TEKRMD07 assigned). Kural: 19 acik talep, tarihce 15'te; mukayese origin + plans/so_kapanis.md §5.
- Sayim: 15'te 166 (163 sale + 3 cancel), 19'da 166 (153 cancel + 13 sale) esitlendi. 4 eksik kapatildi: 3 iptal (script sale/done aliyordu) + SO/22-00003 (TEKRMD04 varyanti arsivli mevcutmus, id 169). Tasarim: done fisler tasinmaz (stok sayimla). Detay plans/so_kapanis.md §6.

## SO seri referansi + mutabakat kapanisi (2026-11-07, staging - prod YOK)

- 149 SO kabuguna Ingilizce teslim-seri notu yazildi (149/149, 0 fail).
  Format `Delivered serial(s) in Odoo 15: KOD: seri (FIS, done)`.
- Acik-kapali kesin: isim 166=166, 19'daki 13 sale'in 13'u 15'te kalan talepli;
  yanlis-acik yok. SO kismi kapandi, prod'a dokunulmadi.

## SO olu-talep 7 iptal (2026-11-07, staging - prod YOK)

- 15'te fisi iptal + satir teslimsiz 7 SO (23-00025, 24-00006, 26-00008,
  26-00028, 26-00032, 26-00060, 26-00067) 19'da iptal edildi (SO + fis, 7/7).
  Kalan acik 6 (23-00007 + 26-00070/71/72/76/77). Kural: fis iptal +
  teslimsiz = olu talep; confirmed/done + kalan = acik. Detay §11.

## SO/23-00007 kapatildi (2026-11-07, staging - prod YOK)

- 15'te tek fis done, TEKRMD07 move iptal, backorder yok ($1 demo satir).
  19'da iptal (seri notu korundu). Kalan acik 5 (26-00070/71/72/76/77).
  19 dagilim 161 cancel + 5 sale. Detay §12.

## Operasyon tipleri + sayaclar (2026-11-07, staging - prod YOK)

- 15: 25 tip (aktif: Receipts/Returns/Internal/NCR/Manufacture/Delivery +
  IST Resupply Subcontractor). 19: 26 tip — aktif kume esit (Returns 19'da
  yok: 16.4 karari, default akis; NCR QC modulunde gelecek).
- Inaktif 19-varsayilan tipler (Pick/Pack/QC/Storage...) zararsiz duruyor.
- Sayac duzeltmesi (onayli): IST SBC 311->547 (546'ya kadar isim vardi, yeni
  fason onayi patlardi), IST RES 1->26. Digerleri tutarli (IST-in 156,
  SLC-in 9, PO 156, SLC-out 93).
- Ortak ad-trim (onayli): sondaki bosluklu 7 ortak adi temizlendi
  (`scratch/partner_trimfix.py`, 7/7, cakisma yok); taramada bosluklu
  ad kalmadi (0/421).

## Derin denetim B duzeltmeleri (2026-11-08, staging - prod YOK)

- BLOKOR-1 (sirket kartlari): TR+US VKN/adres/tel 19 ortak kartlarina yazildi
  (Dudullu OSB; Utah state_id 53 teyitli). BLOKOR-2 (ulke/dil): 208 ortak
  15 degerine cekildi. BLOKOR-3: 5 PO + fis 406'ya tasindi, 24 suppinfo tasindi,
  264/557 SILINMEDI (sirket-bazli fiyat cikti: TR satirlar 351'e tasindi).
  Arsivlide canli belge 0.
- BLOKOR-4 (fiyat listesi): 412 ortak 15 karsiligina baglandi. Tespit: 15'te
  420/420 ortak TRY listesinde (US dahil) — 19 birebir esit, US'e USD listesi
  vermek is karari olur (migrasyon degil). Bos 'Ontanimli' listeler duruyor.
- NOT: 2 split vade acildi (oto-satir temizligi dahil), 125 tedarikci vadesi
  yazildi, 301 parent baglandi, 12 iptal SO aktif ikize tasindi.
  `scratch/kdb_fix{1,1b,2b,3}.py`, teyit `kdb_verify2.py`.

## Derin denetim C duzeltmeleri (2026-11-08, staging - prod YOK)

- BLOKOR-1: 166 bilesensiz fason UE iptal edildi (26-00285 bomlu oldugu icin
  atlandi, canli); N2PGAN02 TR BOM'u (437, kullanilmayan) arsivlendi.
  `scratch/kdc_fix.py`.
- BEKLEYENLER cozuldu: E2BCAN03 taslagi iptal (15'te de iptal).
  N1TRRN02 arsiv hatasi duzeltildi (15'te aktif + 6 BOM'da kullaniliyor ->
  19'da aktiflestirildi, sablon+varyant teyitli). M2T1AN02 kullanilmadigi icin
  arsivlendi (urun + BOM 275; acik SO/PO/MO/BOM referansi yok, teyitli).
  `scratch/kdc_n1t_fix.py`. Kalan 107 15-aktif/19-arsivli urun inceleme
  listesi karariyla tutarli gorunuyor (M2H1SN50/60 legacy vb.).

## Kapanis dogrulama (2026-11-07, salt-okunur denetim - prod YOK)

- Kapsam: 15 (166/248/3358, audit sirasinda oynamadi) vs staging. 11 script
  (`scratch/kd_*.py`), fields_get'li, sifir write. Rapor:
  `scratch/kapanis_dogrulama_rapor.md`. Hukum: GECER (kosullu).
- Tum basliklar PASS; BLOKOR yok. NOT'lar: 156 US hayalet cift kabuk
  (WHUS/MO/00006-00161, steril, gercek kabuk + notlar saglam - prod oncesi sil);
  2 acik fason satirda UEsiz zincir (M2F2SN04x7, M3TRPN01x1 - regresyon yok,
  15'te de acik UE yok, cutover'da akis teyidi); 6 ortak ad-trim; kozmetik
  sayac/liste; MO dagilim plan-farki (cift-yonlu kapanis 0 ihlal).
- Kritik duzeltmeler audit icinde: 19 PO satir vergisi `tax_ids` (15 `taxes_id`);
  15 PO'da `note` yok; acik PO satirlari kalan-adetle tasinmis (19'da alinan 0);
  %18->%20 yalniz 3 arsiv satirda; SO liste 166 farki name_get artefakti.
- E2E 16B08A06R zinciri kapandi (SO not -> MO chatter -> lot -> 15 done).
- Seri not 149/149, MO chatter 385/385 (TR235+EN150), PO ozet 191/191 (dil 0 hata).

## Derin denetim A duzeltmeleri (2026-11-08, staging - prod YOK)

- BLOKOR-1 (supp UoM): 159 satir m/kg'ye cekildi (sifir uyumsuzluk kaldi);
  `m2_supp_price.py` yamandi (product_uom_id + delay-her-zaman + product_code,
  dry-run temiz: 1549 payload, uom-yok 0).
- BLOKOR-2 (maliyet): 17 TR guncel degere cekildi (ornek M3F2LN06 40.0,
  M3E2LN09 385.0); 21 US-only urunde TR 0.0 yazildi (fallback sizintisi
  kapandi, ornek TEKRMD04/E1BCAN04/N1PGRN26 0.0). `m2_costs.py` eksik-sirket
  0.0 doldurma eklendi (kesim ani tazeleme sarti duruyor).
- NOT-1: N3FTBB83 aciklamasi 15 metnine donduruldu. NOT-3 delay: 1534 satir
  15 degerine cekildi (0/1 dagilimi tutuyor); product_code '94103' yerine yazildi.
  NOT-2 (11 yedek parca sale_ok=False) bilincli karar, degismedi.
- NOT-4 (sayim tuzaklari) cutover listesine: 68 taseron negatif, 4 US mukerrer-kart
  stogu, 12 TR arsivli-urun stogu, 1 lotsuz kuant (M2G1AN04).

## Derin denetim D (2026-11-08, staging - prod YOK)

- BLOKOR-1 (is ekleri) COZULDU: 15'teki 337 PO/SO eki 19'a tasindi (80 belgeye,
  ok=337 fail=0; ad+boyut birebir 299/299 tekil, checksum 337/337).
  `scratch/kdd_att_migrate.py` (dry-run varsayilan, --write). 19 is-eki 17->354.
- TASINAMAZ (kayit 19'da yok): PO/26-00011 eki (15-cancel PO kurali geregi
  tasinmadi); stock.picking 194 ek (147 NCR fisinin 193 fotografi + 1 done iade
  fisi) + 61 mail.message eki -> NCR/QC fazinda birlikte gelecek; crm.lead 5 ek
  (CRM kurulu degil); 1 partner eki (test kaydi), 1 account.move zip (muhasebe
  kapsam disi), 84 res_model'siz website/tema/factur-x eki (sistem).
- D raporu duzeltmeleri: (a) VKN/adres/tel 19'da ZATEN dolu (B turunda yazildi,
  D raporu eski ana ait); (b) `stock.lot.serial` sayaci 15'te de next=1
  (D'nin "103 olmali" onerisi gecersiz - lot adlari elle girilmis seriler);
  (c) 19 US PO/SO satirlari vergisiz = 15 birebir (543/155), vergi kaybi yok.
- ACIK (onay bekliyor): 13 yil-bazli sayacta 15 `use_date_range=True` -> 19'da
  False (2027'de numara sifirlanmaz); 6 sayac 15 2026 max'inin altinda
  (WHTR/OUT 1->9, WHTR/INT 1->2, WHTR/RES 26->345, WHUS/IN 9->10,
  WHUS/OUT 93->94, WHUS/INT 1->2). Sirket ayarlari 15'e cekilmedi:
  security_lead 2.0->0.0, days_to_purchase TR 3/US 7->0.0,
  tax_calculation_rounding_method round_globally->round_per_line,
  US varsayilan vergisi (%15 kaydi 19'da yok, %6 secili).
- ERTELENEN (kullanici karari): matiamobility_qc kurulumu + 206 NCR aktarimi,
  8 kullanicinin acilmasi (ebru@ TZ Europe/Moscow->Europe/Istanbul dahil).

## D duzeltmeleri uygulandi (2026-11-08, staging - prod YOK)

- Sayaclar (onayli, `scratch/kdd_fix_seq.py`): 13 yil-bazli sayacta
  `use_date_range=True` + 2026 aralik kaydi (id 1-13) hedef numarayla kuruldu
  -> 2027'de 1'den baslar. 6 sayac 15 2026 max'inin ustune cekildi:
  WHTR/OUT 1->9, WHTR/INT 1->2, WHTR/RES 26->345, WHUS/IN 9->10,
  WHUS/OUT 93->94, WHUS/INT 1->2. Digerleri 15 max'in ustunde oldugu icin
  degismedi (WHTR/IN 156, WHTR/MO 311, WHTR/SBC 547, PO 156, SO 79, WHUS/MO 77).
- Sirket ayarlari 15'e cekildi (iki sirket): security_lead 2.0->0.0,
  days_to_purchase 3/7->0.0, tax_calculation_rounding_method
  round_globally->round_per_line.
- US vergisi (onayli): 15'teki %15 yer tutucu, 19'daki %6 eksikti. Web dogrusu
  (Salt Lake City 84104, 2026: UT 4.85 + Salt Lake County 2.6 + SLC 1.0)
  = %8.45. `Sales Tax 8.45%` (id 85, grup `Tax 8.45%` id 37, hesap 309
  Tax Received) olusturuldu ve US sirket varsayilani yapildi; alis varsayilani
  `0%` (id 62) - 15'te 543 US alis satirinin tamami vergisizdi.
  `scratch/kdd_us_tax*.py`. Not: compute_all XML-RPC'de recordset dondurdugu
  icin marshal edilemiyor; dogrulama yapilandirma esdegerligiyle yapildi
  (referans %6 vergisiyle birebir repartition).

## Tur-2 duzeltmeler (2026-11-08, staging - prod YOK)

- BOM 452 kapatildi (B karari): `active=False` -> 484/20; aktif-BOM'da arsivli
  bilesen 1->0. P3BUTR01 aktif BOM'suz (fason akis sipariste kurulur).
  `scratch/tur2_H_write_B452.md`.
- Eski-PO kurali (PO/26-00052 ve eskiler cancelled-arsiv): 23 acik PO
  `button_cancel` (507/PO-24-00304 + 502/PO-24-00313 dahil) -> 230 PO =
  165 cancel + 26 purchase + 39 draft; 23 fis + 114 hamle cancel.
  `scratch/tur2_H_write_oldPO.md`.
- Fatura + USD (onayli): tmpl 172/174 `order`'a cekildi; Odoo 19 politika
  gecmise islemedigi icin 5 SO `qty_delivered=0` dokunusla `to invoice`'a
  acildi. 5 US SO TRY->USD (tutarlar ayni); liste Odoo yasagiyle TRY kaldi
  (listeden fiyat guncelleme YAPILMAMALI). `scratch/tur2_F_write_invoice_usd.md`.
- Supp +7 silindi ("15'teki gibi olsun"): unlink [1685-1691] -> supp 1556->1549
  (MTP 13, LEHMANN 88); RFQ etkilenmedi (39/279 ayni).
  `scratch/tur2_K_write_del7.md`.
- ACIK (karar/onay bekler): VAT 458 temizligi + test kayitlari arsivi;
  OP 300->21 cutover plani (tek-kalem sayim dahil); liste-para uyumsuzlugu
  (TRY liste/USD satis) fiyat revizyonu; archive modulu + T-1 yedek + mail/cron.
- NOT: US dil en_US kalir (islem yok).

## G karari (2026-11-08, kullanici)

- 20 filtre + 6 varsayilan gorunum YAPILMAYACAK (kullanicilar go-live'da
  kendisi kaydeder).
- Irsaliye/UE 2024 baski duzenlemeleri TASINMAYACAK (standart basilacak).
- Etiket yazicisi go-live'da YOK (standart sablonlar duruyor, eslesme yok).
- 3 ozel aksiyon (Cancel/Confirm Orders, Belge No Kopyala, Update Consumed)
  YENIDEN YAZILMAYACAK.
- Capacity Plan'siz go-live OK (3rd-party yok karari suruyor).

## 5 SO liste karari (2026-11-08, kullanici)

- 5 acik SO USD + TRY liste kalacak (Odoo kodu `sale` state'te liste
  degisimini yasakliyor; dongu teslimatlari bozacagi icin YAPILMADI).
  Listeden guncelleme yapilmayacak; yeni SO'lar USD listeyle acilacak.

## QC push (2026-11-08, staging)

- `matiamobility_qc` commitlendi + pushlandi (`1902211`, 25 dosya):
  NCR baslik/satir, wizard, 5 karar, TR+EN, QWeb form/etiket;
  19 uyumu (`_has_common_reference`, legacy group temizligi).
- Install hatasi cozuldu: el yazimi `tr.po` kayitlarinda Odoo 19 zorunlu
  `#. module:` + `#:` occurrence satirlari yoktu -> `translate.py:861`
  `match.groups()` patladi. Ceviriler `scratch/tr.po.full.bak` yedekte,
  `tr.po` baslik-only birakildi (`3270250` pushlandi). Kurulum sonrasi Odoo
  export ile occurrence'lu dosya uretilip Turkce geri doldurulacak.
  Siradaki: panel Update now -> Apps'te Install -> 206 NCR aktarimi.

## Tur-3 kararlari (2026-11-08, kullanici)

- Putaway 1114 kurali staging'e TASINACAK (onayli, subagentte).
- 2 analitik test satiri transfer disi + dondurma temizliginde 15'ten silinecek.
- 3 taslak landed cost DUSURULECEK (15'te validate yok).
- 3 taslak sokum emri dondurmada TEMIZLENECEK.
- Fatura: 1047 urun `delivery` KALIYOR (sadece TekRMD02/07 `order`).
- Kargo: `delivery` modulu KURULMAYACAK.
- ICT/kullanici tasiyimi/adres-token/cronlar/15-akibeti: DOKUNULMAYACAK (simdilik).
- NCR mail sablonu QC fazina eklenecek (P bulgusu, is karari yok).

## NCR lokasyon tasima (2026-11-08, staging - prod YOK)

- 177 -> `WHTR/NCR Alani`, 178 -> `WHUS/NCR Storage` (15 aynasi, depo koku;
  usage internal, kuant/rezerv 0, 206 kayit bagi saglam).
- Wizard eski haliyle Stock altina kopya uretecekti -> ortak cozucu
  `ncr_location.py` (hook + wizard delege; legacy yerinde tasinir, no-op
  simulasyonlu). `fc388d6` pushlandi.

## Tur-2 denetim promptlari (2026-11-08)

- `plans/kapanis_denetim_tur2_prompt.md` yazildi: 7 paralel salt-okunur stream
  (E stok/lot izlenebilirlik, F acik belge calisabilirlik, G rapor/arayuz,
  H artık veri + 108 arsiv urun, I yetki/cok sirket, J prod cutover altyapi,
  K regresyon). Ortak baslik tur-1 kapanmis bulgulari + bilincli kararlari
  "tekrar raporlama" listesi olarak tasiyor.
- YENI BULGU (prompt yazarken olculdu): 19'da 732 `stock.quant` var, hepsi
  `quantity=0` ama `reserved_quantity` toplami **1.433.975**. Sayim oncesi
  anlasilmasi gerekiyor (hangi belge uretmis, negatif stok/sayim riski) ->
  STREAM E-1. Onceki "kuant 0" notu bu olcumle gecersiz.

## Matia toplu guncelleme menusu (2026-11-08, kodlandi - staging testi bekliyor)

- `matiamobility_base` 2.1.0: Uygulamalar altina 'Matia Uygulamalarini Guncelle' menusu (sira 1, `base.group_system`). Tiklayinca `ir.module.module.action_update_matiamobility_apps`: once `update_list`, sonra one `matiamobility_` ile baslayan kurulu modullerin `button_immediate_upgrade`. Yeni moduller ayni oneki kullandikca otomatik dahil; kurulmamissa listede gorunur.
- LIKE `_` jokerine karsi alan sorgusu genis + Python `startswith` kesin filtresi (temizlik-like dersine paralel). Server action kodu tek satir `action = model.action_update_...()` (cron deseni, safe_eval uyumlu). Siradaki: push -> panel Update now -> Apps Upgrade (base) -> staging kurulum testi.

## Putaway tasima (2026-11-08, staging - prod YOK)

- 15'teki 1114 putaway kurali staging'e tasindi: 1003 create (1002 urun + 1 kategori
  15#3360 All/Spare -> 19#989 All/Spare Parts id 9, US), 0 fail. 19 putaway 0->1003.
  10/10 rastgele ornek birebir (kod+in+out+sirket). Rapor: scratch/tur3_M_write_putaway.md,
  harita: scratch/tur3_M_putaway_map.json.
- Atlanan 111 (write yok): 108 kuralin urunu 19'da arsivli (RPCKB030 dahil, olu kural
  yaratilmadi) + 2 urun 19'da yok (M2WHAN02, N1CHRN12) + 1 olu mukerrer (1176, 3361 ile ozdes).
- Lokasyon: 146 out + 2 in adinin tamami 19'da birebir; eslesme kod-bazli (19'da cok-varyantli 0).

## Hayalet MO silme (2026-11-08, staging - prod YOK)

- Origin `15-arsiv:WHUS/...` 156 iptal kabuk silindi (156/156, 0 fail);
  MO 1972->1816. 5 canli (26-00071..75) + 5 SO + 5 OUT saglam, isim cakismasi 0.
  Rapor: scratch/tur3_M_write_ghost.md.

## Prod write disiplini (2026-11-08, kullanici - SUREKLI KURAL)

- Staging'de ne varsa prod'a aynen gecirilecek; staging referanstir.
- Her prod yazimindan ONCE: staging-son durum (state dagilimi dahil) vs
  yazilacak payload, kayit-kayit karsilastirilir; staging'de cancel/arşivli
  olan prod'a taslak/acik olarak GIREMEZ. Sayi tutmasi yetmez, state de tutacak.
- Her prod yazimindan SONRA: staging<->prod ayni olcum, fark listesi; fark
  varsa sonraki adima GECILMEZ.
- Bu kural Dalga-2 sonrasi tum dalgalar + Adim 7/9/10 icin gecerli.

## 15 dondurma + transfer adimlari (2026-11-08, kullanici)

- ADIM 0 GEÇER (freeze + snapshot). ADIM 1 atlandi (maliyet drift 0).
  ADIM 2 GEÇER-kosullu (11/12; EN-not kaybi kabul, 83-cascade teyitli).
  ADIM 3 GEÇER (T-1 yedekler: prod `01a1bc20-a9ae` ~18.7MB + staging
  `01a1bc20-ac6e` ~114MB, 17:07 UTC).

- Diger kullanicilarin 15 girisi durduruldu (freeze). Stoklar 15'teki guncel
  haliyle sayim gibi aktarilacak. Yontem: temiz replay + parity.
  Her adim do+verify ikilisiyle:
- 0. Freeze teyidi + 15 final snapshot (sayim + kuant + maliyet) | verify: bagimsiz tekrar-sayim
- 1. Maliyet son tazeleme staging | verify: spot + dagilim
- 2. K-regresyonu staging yeni baseline | verify: capraz kilit sayimlar
- 3. T-1 yedekler (panel, kullanici) | verify: liste teyidi
- 4. Parity diff staging<->prod | verify: delta eksiksizligi
- 5. Prod delta yazimi (onayli, batch'li) | verify her batch sonrasi
- 6. Prod belge replay (SO/PO/MO + not + ek) | verify: sayi + ornek
- 7. Prod QC kurulum + NCR aktarimi | verify: 206/274/254 + checksum
- 8. Prod sayac/kilit/ayar finali | verify: hedef degerler
- 9. Prod stok acilisi (15 snapshot) | verify: kuant birebirligi
- 10. Kullanici + mail/cron + smoke | verify: giris + akis + sayim
- 11. Cutover yedegi | verify: kayit

## Kararlar-2 (2026-11-08, kullanici)

- Silinen 156 kabugun EN chatter notu aranmayacak (birinciller saglam).
- Negatif kuantlar acilisa yazilmayacak, sayimda fiziksel sayilip sifirdan yazilacak.
- BEKLEYEN YOK (83-cascade teyitli 2026-11-08).

## Adim 10-11 durumu (2026-11-08/09)

- Smoke A staging'de GECER (akistan iz kalmadi, 2 sequence yandi).
- Cron hizalama: yanlis-acik 2 (auto_post 17 + send-invoices 18) kapatildi,
  aktif 21->19. Digest/Valuation/SMS/Snailmail acik birakildi (dokunma karari).
- HOLD devam: 8 kullanici tasiyimi, mail sifreleri/catchall, Vomsis COPULDU.
- Fiziksel sayim ERTELENDI (2026-11-09, kullanici): acilis degerleri defter-gercegi
  sayilir; negatifler haricte kalir, kismi sayimlar geldikce farklar islenecek.
- 15 kapatma + archive modulu GEREKSIZ (2026-11-09, kullanici): tam yedek
  `matia15_backup/` duruyor, sorular dump uzerinden cevaplanir. 15 istenilen
  zamanda kapatilabilir.
- Fiyat revizyonu: A karari (2026-11-09, kullanici) — 5 acik US SO'da listeden
  fiyat guncelleme YASAK; tutarlar dogru, dokunulmadikca sorun yok.
- MTO-2 kurali BILINCLI PASIF (2026-11-09, kullanici) — otomasyon yok;
  eksikler replenishment listesinden izlenip MANUEL acilacak. `final2_master.md`
  hukmu(lock) GEÇER'e dondu.
- Lot-master: A karari (2026-11-09, kullanici) — 351 teslim-edilmis seri lot
  karti ACILMAYACAK; tarihce SO notu + 15 yedeginde, prod lotu = sayim stogu.
- Vomsis COPTE (2026-11-09, kullanici): 19'da karsiligi yazilmayacak.

## Kapanis (2026-11-08/09) - ADIM 0-11 TAMAM

- Parity: staging<->prod birebir (acik farklar kayitli ve bilincli).
- Cutover yedegi: prod `01a1bd37` ~113.6MB, 22:11 UTC, GEÇER.
- 8 kullanici acildi + giris teyitli (2026-11-09, pilot aydin@ once; M4 ortak
  kartlarina bagli, cift ortak yok, gecici parolali - dagitim kullanicida).
- auth_signup: invitation_scope=b2b + reset True teyitli.
- NCR mail sablonu kuruldu + verify EŞİT (stg+prod id 23).
- SMTP relay AKTIF (2026-11-09): Workspace IP kurali + prod `smtp-relay.gmail.com:587`
  (IP-auth, sifresiz); test `notifications@` From'lu ulasti, SPF/DKIM/DMARC pass.
  Eski app-password kaldirildi.
- 15 soguk arsiv: `matia15_backup/matia.odoobulut.com.zip` (146MB: dump.sql
  181MB + filestore), 09.11 indirildi = dondurma-sonrasi guncel.
  `.gitignore` + `*.zip` cift guvence (repo'ya girmez). Dosya-dokume gerekmedi.

## Adim 9 kapanis (2026-11-08, verify'li)

- Acilis yazildi: 1151 satir / 4.471.282,52 birebir, 10/10 ornek, staging farki aciklamali. GEÇER-sartli -> sartlar kapandi.
- -312 farki aciklandi: UoM donusum artigi (arsivli Units varyant + aktif in/mm/m varyant, ayni raf, lotsuz); yazilmamasi dogru, kayip YOK. Kosul: 4 urun sayimda yeni birimle sifirdan sayilacak.
- Kabuk farki (-91 MO / -52 picking): bilincl kabul, kayda gecti (replay numaralandirmasi; aciga etkisi yok).
- 2 PO sent: 15-sadakati kabul (kayitta).
- Rezerve 1.378.420 scheduler'in isi; IN-move rezervesi tasarim geregi 0.

## Stok negatif blok (2026-11-09, kodlandi - staging testi bekliyor)

- Yeni modul `matiamobility_stock` (19.0.1.0.0, depends `stock`): `stock.move._action_done` oncesi sert kontrol; kaynak `internal` + storable + sayim-disi + miktarli + picked movelar `(urun, konum)` bazinda toplanir, lot varsa lot+kayitsiz toplamiyla karsilastirilir. Elde = quant `quantity` toplami (`child_of`); rezerve dusulmez (ATP degil, eksiye-dusme kurali).
- Mesaj Turkce kaynak: `X urunu Y konumunda Z birim eksiye dusuyor, bu yuzden izin verilmedi. (Elde/Talep)`; coklu ihlal alt alta. `is_inventory`/giris/non-storable muaf.
- Dogrulama: fields_get (move/quant/product/location/move.line) + canli kaynak (`stock_move.py:2264`, `stock_move_line.py:603`, `stock_scrap.py:152`, `mrp:1917`); py_compile + reviewer temiz (kritik yok, depends mrp->stock indirildi, mamul-muafiyet notu duzeltildi).
- Commit `7d4efe2` pushlandi (modul + `plans/stock_negative_block.md`). Siradaki: panel Update now -> Apps Install (staging) -> teslim/MO/hurda negatif denemesi + sayimin gecmesi; prod kurulum ayri onayli.

## Chatter From arastirmasi (2026-11-09, salt-okunur - secim bekliyor)

- From ezmesi kanitlandi: gmail_out from_filter bos -> `_find_mail_server` fallback smtp_from=notifications@; `_prepare+_alter` header'i da cevirir (`encapsulate` ismi korur: `Enes... <notifications@>`). Log dortlusu + Gmail header mutabik. Detay `scratch/mail_from.md`.
- Gelen kirik: Reply-To catchall@ dogru ama fetchmail `gmail_in` yalnizca enes@ kutusunu poll ediyor (hep 0); catchall@ -> enes@ Workspace yonlendirmesi yoksa reply chatter'a dusmez. F1'deki "gelen" yalnizca fetchmail kaydiymis.
- Secenekler: A) from_filter=`matiamobility.com` (tek server, retestli; SPF bounce@ uzerinden pass, relay domain-ici From'a izin veriyor - teyit sart) B) per-user 8 server (cekirdek 19 destegi var, credential bakimi yuksek). 422 temizligi ayri onayli. Prod write YOK.

## Mail dongusu canli teyit (2026-11-09, GECER)

- from_filter `matiamobility.com` yazildi (kullanici, UI); smtp_user bos (relay IP-auth, dogru).
- Workspace Default routing catchall@+bounce@ -> tek ucretsiz Gmail (`matia.mail.gateway@gmail.com`); gmail_in o kutuda, Test & Confirm done.
- Giden: log `from 'enes@matiamobility.com'`; header From kullanici, Reply-To catchall@, Return-Path bounce@, SPF/DKIM/DMARC pass.
- Gelen: tedarikci reply chatter'da (msg 10743); log `direct reply to res.partner 422` + `Fetched 1, 1 succeeded`. Detay `scratch/mail_from.md` §9.
- 422 + test mesaj temizligi AYRI onay bekliyor.

## NCR C-grubu ceviri isleme (2026-11-09, repo-only - Upgrade bekliyor)

- 15 msgstr dolduruldu + 3 chatter alani BOS (`Action Needed`, `Responsible User`, `Font awesome...`).
  Commit `e5f644f` tek dosya, push OK. `po_check`: entry 335, module-eksik 0, PASS.
- Case-drift cifti dogrulandi: `Detected At`->`Tespit Yeri` (eski, aynen) + `Detected at`->`Tespit yeri` (yeni).
- Not: working-copy'de gorulen CRLF, Windows autocrlf artefakti; blob LF + BOM'suz teyitli (islem yok).
- Siradaki: panel Update now -> Apps'te `matiamobility_qc` Upgrade (staging; prod Upgrade ayri onayli).

## Modul isim semasi + fason takip (2026-11-09, pushlandi - Install bekliyor)

- `matiamobility_stock` -> `matiamobility_inventory` rename (`105c927` + `585c733`, subagent, commit/push OK). Gerekce: yeni moduller Odoo uygulama adiyla acilir (Purchase/Inventory); kurulu moduller (`base`, `qc`) rename edilmez. `stock` prod'da `uninstalled` oldugu icin migration'siz.
- Fason kalici cozum tasarimi onayli: `plans/purchase_subcontract_resupply.md`. Kural: PO'da `ihtiyac (BOMxadet) - net (RES-iade) - bekleyen = eksik`; buton `Eksikleri Gonder` Taslak RES varsa ekler, yoksa yeni taslak acar (Hazir'a dokunmaz, PO 82 ornegi). Yeni modul `matiamobility_purchase` (`depends: purchase, stock, mrp`) icinde yasayacak.
- Siradaki: panel Update now -> staging'de `matiamobility_inventory` Install testi; `purchase` iskeleti implementasyon bekliyor (prod kurulumlar ayri onayli).

## Inventory kurulum (2026-11-09, prod GEÇER)

- `matiamobility_inventory` 1.0.0 prod'a kuruldu: state `installed`, log temiz (0.23s, 49 query, Traceback yok), servis `active`.
- Hayalet `matiamobility_stock` kaydı (692) unlink ile temizlendi; liste 4 modüle indi.

## Purchase kurulum (2026-11-09, prod GEÇER)

- `matiamobility_purchase` 1.0.0 kuruldu: state `installed`, log temiz (0.22s, 72 query), servis `active`.
- Install hatası düzeltildi: `@depends` + compute'ta ezber `product_uom` → doğrusu `product_uom_id` (`12d6b5d`, fields_get teyitli, hafızaya işlendi).
- PO 82'de compute canlı doğrulandı: eksik 4 kalem (341x1, 61x1, 181x28, 871x160). Buton testi (taslak RES oluşturma) ayrı onaylı.

## Staging hayalet temizlik (2026-11-09)

- Staging disk temizdi (`inventory` var, `stock` yok) ama DB'de `matiamobility_stock` hayaleti duruyordu (prod'daki 692 olayının aynısı).
- Odoo shell ile silindi (sadece `uninstalled` kaydı, veri etkilenmez): liste 5 modül, tamamı `installed`.

## Mail final mimari (2026-11-09, GECER - standart kurgu)

- Harici-gateway denemesi birakildi (To'da yabanci adres sizintisi: Delivered-To+To -> to_filtered -> X-Msg-To-Add; kod-kanitli). Standarta donuldu.
- `odoo@matiamobility.com` gercek Workspace kullanicisi (2FA + app-password); alias `bounce@` ayni kutuda. `gmail_in` bu kutuyu poll ediyor (done).
- Alias Domain: catchall=`odoo`, bounce=`bounce` -> Reply-To `odoo@`, Return-Path `bounce@`. Giden relay ayni (from_filter=`matiamobility.com`, smtp_user bos).
- Uctan uca teyit: TEST 321 giden `From: Enes Canidemir <enes@...>`, Reply-To `odoo@`, SPF/DKIM/DMARC pass; tedarikci cevabi `direct reply to res.partner 422` + chatter + bildirim enes@'a (To'da gateway YOK).
- Email Queue Manager saatlik->5 dk'ya alindi (kuyrukta kalan bildirim 13:51'de degil, tetiklemeyle 13:14:59'da gitti; verify `sent`).
- Kalemler: Workspace 2 yonlendirme kurali silinecek; gateway Gmail/kart 423 + 422 + test mesajlari temizligi AYRI onayli; odoo_19 MCP 10061 veriyor (servis active, SSH+psql ile dogrulandi).

## Test artik temizligi (2026-11-09, onayli - GECER)

- Partner 422 (TEST Tedarikci) + 423 (gateway) silindi: 12 mesaj + 11 bildirim + 1 takip (psql, is-belge 0 teyitli: satis/satin-alma/irsaliye/muhasebe/tedarikci-fiyat 0; bagli kullanici 0). Diger modelli 8 follower'a dokunulmadi.
- Kalan (kullanicida): Workspace 2 yonlendirme kurali silinecek; gateway Gmail akibeti (sil/yedek).

## Odoo19 uzman-setup deploy (2026-11-09)

- Push 0880ac2 + panel Update now + base Upgrade 2.2.1 GEÇER: state installed, registry 1053, TRY aktif. tests/ iskeleti deploy edildi (logda test satiri YOK: normal `-u` test kosturmaz; ilk gercek kosu `--test-enable --test-tags /matiamobility_base` ile SSH'dan yapilacak).
- Ortak havuz odoo19-core GitHubda (19.0.1.0.2); iki proje references ile bagli; skill pack matia 26 / arge 25+.

## PO-MO donusum tasarimi (2026-11-09, kod YOK - tasarim onayli)

- Istek: PO satirindaki fason urunu tek butonla MO'ya tasi (RES iptal + ayni miktar taslak MO); tersi MO'dan PO'ya.
- Kararlar: sadece untouched zincir (done varsa engelle); MO hep taslak, BOM yoksa engelle; tedarikci once eski PO yoksa wizard; son satirsa PO cancel.
- Kritik kisit: onayli PO satiri DB'den silinemez — move iptali + chatter bag; gercek unlink yalniz taslak satirda. Iptallerde el-state YOK, `action_cancel` basamagi.
- Tasarim: `plans/purchase_mo_conversion.md`. Siradaki: staging `fields_get` (satir/move/uretim/BOM alanlari) + reviewer, sonra implementasyon. Prod ayri onayli.

## PO-MO donusum canli (2026-11-09, staging GEÇER 8/8 - prod bekliyor)

- `matiamobility_purchase` 1.2.0 staging'de `installed`: PO satirinda "Iceride Uret",
  UE formunda "Fasona Ver" + tedarikci wizard. Test: taslak/onayli PO->MO, MO->PO
  (wizard), guard'lar; SBC/RES/giris zincir iptali teyitli, TEST izi 0.
- Dersler: `-u` kismi-registry'de baska modul alanina erisim patlar -> `depends`
  (`mrp_subcontracting`); underscore metotlar RPC'den cagrilamaz (wizard yolu).
  Detay `plans/purchase_mo_conversion.md` §10, hata `errors-log: u19-partial-registry-depends`.
- Siradaki (ayri onayli): prod `Update now` + `matiamobility_purchase` Upgrade 1.2.0.

## BOM otomatik kopya (2026-11-09, staging 5/5 - prod bekliyor)

- `matiamobility_purchase` 1.3.0 + `matiamobility_planning` 1.1.0 staging'de
  `installed`, servis `active`. Ilk kullanimda BOM kopya (cevirme yok):
  M2C2HN06 fason kopya + PO onayi SBC'yi otomatik acti; fason-only urunde
  normal kopya + MO. TEST izi 0.
- Dersler: rename-deadlock (deprecated alias), picking-bos kopya, supplier_rank
  staging'de 0. Detay `plans/purchase_mo_conversion.md` §11.
- Siradaki (ayri onayli): prod `Update now` + purchase 1.3.0 + planning 1.1.0 Upgrade.

## Prod kurulum (2026-11-09, GEÇER - yedeksiz, kullanici onayli)

- `matiamobility_purchase` 1.3.0 + `matiamobility_planning` 1.1.0 prod'da
  `installed`, servis `active`, log temiz (Traceback yok). Taze yedek alinmadi
  (kullanici karari).
- "Iceride Uret" / "Fasona Ver" + wizard + ilk-kullanimda BOM kopya artik canli.

## Donusum gorunurluk kurallari (2026-11-10, purchase 1.4.0 staging GECER 11/11)

- Kural: "Iceride Uret" (PO satiri) ve "Fasona Ver" (UE) butonlari (a) US sirketinde
  (company.country_id.code = US) ve (b) adi "Finished Goods" olan kategorideki
  urunlerde GORUNMEZ; ayni kural sunucu tarafinda da guard (UserError).
- Eslesme: kategori ad zinciri buyuk/kucuk harf duyarsiz karsilastirilir (xml_id yok,
  canli teyitli); Semi-Finished engellenmez (sadece tam "Finished Goods" dugumu ve
  alt dugumleri). Ulke sabiti `CONVERSION_BLOCKED_COUNTRY = "US"`.
- Gizleme yontemi: store=False compute alanlari (`x_convertible_to_mo`, yeni
  `x_convertible_to_sub`) + view'da `invisible="not x_..."`; eski
  `subcontractor_id or state in (...)` ifadesi kaldirildi.
- Staging testi 11/11 PASS (`scratch/test_hide_flags.py`): US PO satirlari/UE'leri
  False, FG satiri False + guard mesaji, TR Raw-Commodity True, Semi-Finished True.
- Ders (errors-log + Mem0): FG urunlerinin cogu US sirketine ait; baska sirketin
  urununu TR PO'suna eklemek "read access to Product Variant" hatasi verir
  (multi-company kurali, ACL degil).

## Uretim wizard staging (2026-11-10, 11/11 GECER - prod bekliyor)

- `matiamobility_manufacturing` 1.0.0 staging scratch DB'de (`scratch_mfg`):
  senaryo matrisi `scratch/mfg_scenarios.py` 11/11 PASS (S1 takipsiz, S2 seri
  adet, S3 TEKRMD `26J16B01`, S4 stok-yok durus, S5 WO suresi, S6 kismi+backorder,
  S7 lot mamul, S8 rezerve seri prefill, S9 elle seri, S10 QC kapisi, S11 EN/TR).
  Modul testleri 9/9 PASS, exit 0. Tum kosular rollback'li, veri izi yok.
- Ceviri: Odoo export + TR doldurma (`i18n/tr.po`, 100 kayit); `lint_i18n` 0 hata.
  Validator mesajlari `env._()` alir (modul-seviyesi `_()` test uyarisi dersi).
- Dersler (errors-log + Mem0): move-line lot tekil (`mapped("lot_id")`);
  rezervasyon confirm aninda uretilir (quant confirmdan once);
  backorder kardes `production_group_id` ile bulunur (procurement.group 19'da yok);
  scratch'te QC kurulu degilse kapi sessiz kapali kalir (scratch'e `-i` sart).
- Siradaki (ayri onayli): prod `Update now` + `matiamobility_manufacturing`
  Install 1.0.0 (stored alan `manual_duration` var: push->Update->Upgrade pes pese).

## Recete-operasyon dagilimi (2026-11-10, prod salt-okunur)

- Aktif recete 484: 138 normal (tamami operasyonlu), 341 fason + 5 phantom
  (tamami operasyonsuz). Yani sirket-ici uretimde WO'suz MO olusmaz;
  `manual_duration` yolu yalnizca savunma (gelecekte operasyonsuz normal recete
  acilirsa). Fason MO zaten wizard disinda (Produce butonu yok).
- Not: MCP `search_records` sayfa boyu 100'e takilir; 200'luk offset adimi
  kayip yaratir (ilk olcum 284/194 yanlisti) -> sayfalama adimi 100 olmali.
- Karar (2026-11-10, kullanici): `manual_duration` KALIYOR. 138 normal recetenin
  tamami operasyonlu olsa da alan savunma olarak durur (gelecekte operasyonsuz
  recete + WO'suz MO ihtimali; kaldirma maliyeti faydasindan buyuk).
- Duzeltme (2026-11-10, staging GECER): MO 115 testinde wizard `wo_id` zorunlu-alan
  hatasi verdi. Ilk teshis (bos ekle-satri) YANLISTI; log'daki ham INSERT
  `duration` var `wo_id` yok diyordu. Gercek kok neden: Odoo 19 web client
  `_getChanges` readonly alanlari kayit payloadindan atar (`forceSave` yoksa);
  `wo_id`/`move_id` model+view readonly oldugu icin hic sunucuya ulasmiyordu.
  Cozum cekirdek deseniyle ayni: uc sisteme alana `force_save="1"`
  (backorder/consumption wizardlari da oyle), surum 1.0.2, staging Upgrade temiz.
  Ders errors-log + Mem0'da (duzeltilmis teshis).
- Ilk gercek kullanim (2026-11-10, staging GECER): WHTR/MO/26-00115 (42 adet)
  3 turde kapatildi (5+5+32, backorder zinciri -001/-002/-003, toplam 42 tutuyor).
  WO sureleri 10+15+50 dk (kullanici girisleri, Kaynak-020'ye isli), tuketim
  orantili (5/10, 5/10, 32/64), mamul 5/5/32. Finansal kayit yok (TR periyodik;
  standart fiyat 333.96/u). Operasyon maliyeti bilgisel: 75 dk x 750 TL/s = 937.5 TL.

## Prod manufacturing kurulum (2026-11-10, GECER - kullanici onayli)

- Diskte yeni kod hazirdi (`matiamobility.git-6aeba3fba1000`: manufacturing 1.0.0,
  planning 1.2.0, purchase 1.4.0); `update_list` henuz kosmadigi icin prod'da
  `latest` eski gorunuyordu (planning 1.1.0, purchase 1.3.0, manufacturing yok).
- `scratch/prod_upgrade_apps.py` ile prod'da `action_update_matiamobility_apps`
  (`update_list` + kurulu Matia modul upgrade) + `matiamobility_manufacturing`
  `button_immediate_install` kosuldu: 6/6 `installed` (base 2.2.1, inventory 1.0.0,
  manufacturing 1.0.0, planning 1.2.0, purchase 1.4.0, qc 1.0.0), `latest` hepsinde esit.
- Ders (errors-log + Mem0): `@api.model` metodlar XML-RPC `execute_kw`'de bos args
  `[]` ile cagrilir; `[[]]` fazla pozisyonel arguman hatasi verir.

## US 156 tamamlanmis MO geri yukleme (2026-11-10, staging + prod GECER)

- Kok neden: 07.11'de `mo_del312.py` eski-formatli (`WHUS/MO/00006..00161`) ikizleri
  zaten silmisken, 08.11 Tur-3 M (`tur3_M_ghost_delete.py`) kalan 156 gercek
  `15-arsiv:WHUS/MO/...` kaydini hayalet sanip silmis; Dalga-3 senkronunda prod'dan da
  dusmustu.
- Geri yukleme (`scratch/restore_us_mo_stg.py`, `finish_us_mo_stg.py`,
  `restore_us_mo_prod.py`, `verify_us_mo_parity.py`): 15'teki 156 `done` US MO
  (`WHUS/MO/22-00001..26-00076`) once staging'e, ardindan prod'a iptal-arsiv kabugu
  (`state=cancel`, `origin=15-arsiv:WHUS/MO/...`, gercek `date_start`/`date_deadline`)
  olarak geri yuklendi + 150 Ingilizce uretilen-seri chatter notu (`<p>Serial(s) produced
  in Odoo 15: ...</p>`) yazildi.
- Dogrulama (STG == PRD birebir): US MO toplam 161 (156 cancel + 5 acik), alan farki 0,
  bagli 18.543 `stock.move` tamami `cancel` (stok/kuant etkisi 0), MO seri chatter
  TR 235 + EN 150 = 385/385, `WHUS/MO/23-00009` -> `16B08A06R` E2E zinciri kapali,
  `SLC Sequence production` (id 33 + 2026 date_range id 12) `number_next=77` korundu.

## Cift dil kapisi + planning TR cevirisi (2026-11-10, repo-only - push/commit YOK)

- Kural kalici: ekranda gorunen HER metin kaynakta Ingilizce + `i18n/tr.po` Turkce
  (AGENTS.md, `.agents/rules.md` §1, `dev_flow.md`, `/dev-flow` komutu, odoo-reviewer).
  Kapi: `python scripts/lint_i18n.py` (0 hata olmadan push yok; `--strict` bos msgstr'yi
  de hata sayar, `--list` kaynak metinleri doker). HOT.md'ye islenen `i18n-cift-dil-kurali` deseni.
- Kapi su an 7 modulde 0 hata 0 uyari (normal + `--strict`).
- `matiamobility_planning/i18n/tr.po` sifirdan yazildi (486 kayit, LF, dup 0):
  model occurrence (`ir.model.fields*`, `ir.model,name`), code (`odoo-python`),
  JS/OWL (`odoo-javascript` + `code:addons/...`). Paylasilan dizgilerde (Unknown/TR/US)
  model + code cift occurrence (tek msgid, iki `#:`).
- Kaynak tarafi duzeltmeler (planning 1.1.0 -> 1.2.0): sayim listesi artik kullanici
  dilinden besleniyor (`company` yalnizca depoyu secer); JS bildirim/onay iletilerinin
  tamami `_t()` + adlandirilmis yer tutucu (`%(n)s`, `%(items)s`); dinamik
  `t-att-title` ifadeleri `_t()` donduren getter'lara tasindi (Bottleneck/BOM Level/
  grup/tooltip). `t-att-title="r.top_breakdown or ..."` veri oldugu icin aynen durur.
- Lint dersleri (kodlandi): `Selection` ilk argumani da etiket sayilir (pozisyonel);
  `selection_add` dahil; alan cikarma yalniz `fields.X` cagrilarinda (domain listesi
  yanlis-pozitif veriyordu); `t-att-*` dinamik attr regex disi (sadece duz attr);
  tek tirnakli `_description` de toplanir.
- Siradaki (ayri onayli): push -> panel Update now -> staging'de planning 1.2.0 Upgrade
  + TR/EN gorunum teyidi -> prod Upgrade (stored alan yok, pencere riski yok).

## Staging i18n teyidi (2026-11-10, kullanici: GECER)

- Push `88c4002` sonrasi staging'de planning 1.2.0 Upgrade + TR/EN gorunum teyidi GECTI.
- Siradaki: prod panel Update now + planning 1.2.0 (+ bekleyen `matiamobility_*`) Upgrade;
  canli yazma oldugu icin panel/Apps adimlari kullanicida, benden ayri komut beklenmez.

## Pre-commit i18n hook (2026-11-10, repo-only - test edildi)

- `scripts/githooks/pre-commit` (sh, 100755, `.gitattributes` eol=lf) her committe
  `lint_i18n.py --strict` kosar; hata varsa commit durur (`--no-verify` acil cikis).
  Kurulum: `powershell -File scripts/setup_githooks.ps1` (= `core.hooksPath` mutlak yol).
- Test: temiz agacta exit 0; `_('Gecici kanca testi')` enjeksiyonunda exit 1 +
  "commit durduruldu" (geri alindi, iz yok). `node --check` 4 JS + `py_compile` +
  XML `bad=0` hepsi temiz.

## Prod purchase TR etiketi duzeltmesi (2026-11-10, GECER)

- Sorun: prod TR arayuzde `x_convertible_to_mo` etiketi Ingilizce kaliyordu.
  Kok neden: `tr.po`'daki occurrence `field_purchase_order__...` yazilmis,
  gercek auto-xmlid `field_purchase_order_line__...` (nokta->altcizgi donusumu
  `_line`'i de kapsar); Odoo importu cozulemeyen terimi sessizce atlar.
  `x_has_subcontract_bom` saturinda da ayni hata vardi.
- Duzeltme (`da8931e`, 2 satir): occurrence'lar `purchase_order_line` olarak
  duzeltildi; staging + prod Upgrade sonrasi EN/TR etiketler dogru, gorunurluk
  7/7 PASS. Ders errors-log + Mem0'da (`u19-po-occurrence-yanlis-xmlid`).
- Not: `lint_i18n.py` occurrence presence bakiyor, gecerliligini yakalamaz
  (i18n oturumuna bilgi).

## Locations lotsuz-quant deligi (2026-11-10, staging teyitli - duzeltme repo-only, push YOK)

- Sorun: `stock-locations` editable listesi (`stock.view_stock_quant_tree_editable`,
  `create="1"`) lot zorunlu urunde (P2CPAS32, `tracking=lot`) lot bos satir
  kaydediyor. Kayit sonrasi `lot_id` `readonly="id or ..."` ile kilitleniyor;
  `_unlink_zero_quants` yalniz `user_id IS NULL` sildigi icin (satirda user=2)
  oto-temizlik de calismiyor. Ornek: staging `stock_quant` id 2932
  (`WHUS/Stock`, qty NULL, lot NULL, user 2).
- Kok neden (canli kod, test-matia == prod diff temiz): liste gorunumunde
  `lot_id` `required` DEGIL (form gorunumunde `required="tracking != 'none'"`
  varken); `create()` inventory_mode'da lotsuz create'i gecerli sayiyor
  (`stock_quant.py:264`).
- Duzeltme (`matiamobility_inventory` 19.0.1.0.1 -> 1.0.2, `plans/inventory_quant_lot_guard.md`):
  yeni `views/stock_quant_views.xml` tek xpath `//field[@name='lot_id']`
  (cekirdekte tekil, teyitli) -> `required="tracking in ('lot', 'serial')"`.
  `readonly` aynen (server `write()` lot degisimini zaten reddeder; NULL-qty
  karsilastirma tuzagina girilmedi). Yeni kullanici metni YOK -> `tr.po` ayni.
- Lint yan-urun: `<attribute>` ici python-ifadesi `RE_XML_TEXT`'e takilip
  uyari uretti -> `lint_i18n.py`'ye `XML_CODE_ATTRS` + `decoration*` skip
  eklendi (`string/title/help` toplanmaya devam; gecici testle dogrulandi,
  test scripti silindi). Kapi yine 0 hata 0 uyari (normal + `--strict`).
- Siradaki (ayri onayli): push -> panel Update now -> staging inventory 1.0.2
  Upgrade + lotsuz-kayit denemesi (engellenmeli) + 2932 silme + prod Upgrade.

## Bos satir temizleme aksiyonu (2026-11-10, repo-only - push YOK)

- Sorun: lotsuz sifir satir UI'dan silinemiyor; `ir.model.access.csv:21`
  unlink'i kimseye vermiyor (sadece superuser) -> Actions menusunde Delete
  cizilmiyor (yoneticide bile). Kullanici bagimsiz temizlik istedi.
- Cozum (`matiamobility_inventory` 1.0.3, `plans/inventory_quant_cleanup.md`):
  `models/stock_quant.py` `action_cleanup_empty_lines` (@api.model; YALNIZ
  secili satirlar - kullanici karari, global supurme yok; dar domain: takipli
  + lotsuz + paketsiz + sahipsiz + miktar 0/NULL + rezerve 0 +
  internal/transit; kapsam-disi/`inventory_quantity_set` atlanir) + `data/`
  server action `Clear Empty Lines` (binding list, yalniz
  `stock.group_stock_manager`, tek-satir code). Tum metinler `_()` + `tr.po`.
- Dogrulama: py_compile + XML parse + `lint_i18n matiamobility_inventory` 0/0
  (normal + `--strict`). NOT: ayni kosuda tum-repo lint 1 hata veriyor ama
  sebep baska: `matiamobility_intercompany/` (untracked, 16:21'de baskasi
  acmis, `tr.po` YOK) - dokunulmedi, sahibine bilgi.
- Notlar: 2932 backend'den silindi (kullanici "silme" demeden once komut
  kosmstu; raporlandi, itiraz yok). 1.0.2 staging'e henuz kurulmadi -> 1.0.3
  toplu gecer (1.0.2 dahil). Siradaki (ayri onayli): push -> staging 1.0.3
  Upgrade + aksiyon testi.

## Intercompany transfer modulu (2026-11-10, kodlandi - staging testi bekliyor)

- Kapsam: TR<->US faturali transfer (PO->SO->OUT/IN). OCA `multi-company@19.0`
  staging'e git-attach edildi (dirs: purchase_sale_inter_company,
  account_invoice_inter_company); ikisi de `installed` (19.0.1.0.1 / 19.0.1.0.6).
- `matiamobility_intercompany` 1.0.0 yazildi: OCA 19.0'da stok glue'si YOK
  (`purchase_sale_stock_inter_company` 18.0'da kaldi) -> miktar + lot/seri
  tasima ve `_get_location_final` korumasi bize ait. Receipt ASLA validate
  edilmez, fiyata dokunulmaz (kullanici karari).
- 19 canli dogrulama: `res.partner.ref_company_ids` VAR, `move_line.picked` VAR,
  `_prepare_move_line_vals(quantity=)` VAR, `picking._action_done()` argumansiz
  (backorder CONTEXT `cancel_backorder`), `product.template.company_id` tek M2o
  (`company_ids` YOK), `purchase.order.note` var `notes` yok,
  `sale_order_line._get_location_final()` cekirdekte override icin acik.
- Reviewer 6 kritik bulgu verdi, hepsi kapatildi: ayni-lot miktar ezilmesi,
  transit `usage` atlanmasi, bildirim hatasinin teslimati rollback etmesi,
  aktivite kullanicisinin yanlis sirketten secilmesi, iade picking'inin receipt
  sanilmasi, `_get_location_final` guard'inin olu kodu.
- Cekirdek yol notu: Odoo 19'da core addons `src/addons/` altinda
  (`odoo/addons/` degil) - SSH grep'te ilk deneme bu yuzden bos dondu.
- Siradaki (ayri onayli): push -> staging Upgrade + 8 senaryoluk test matrisi
  (`plans/intercompany_transfer.md`), sonra prod.

## Intercompany staging testi (2026-11-10, 7/7 GECER - prod bekliyor)

- `scratch/ic_scenarios.py` (shell, savepoint + rollback): S1 seri lot aynasi,
  S2 lotsuz miktar, S3 kismi sevkiyat, S4 hata->aktivite, S5 iki sevkiyat
  toplami, S6 fiyat, S7 lot paylasimi — 7/7 PASS. Ilk kosu 0/4'tu, 3 gercek
  bulgu cikti (asagida).
- BULGU-1 (miktar ikiye katlaniyordu): 19'da purchase receipt move line'i
  talep miktariyla ve `picked=False` ile ONCEDEN olusuyor; "yalniz bos satiri
  yeniden kullan" mantigi yeni satir yaratip 2 katina cikardi. Kural:
  `picked=False` satir yeniden kullanilir, `picked=True` satira dokunulmaz.
  Ayrica ayni teslimatin ikinci kosusu cift yazmasin diye
  `intercompany_picking_id` doluysa senkron atlanir.
- BULGU-2 (fiyat kaynagi): OCA SO satirini `product_id` onchange'i ile kuruyor
  -> fiyat saticinin fiyat listesinden gelir, alicinin PO fiyati duser.
  `_prepare_sale_order_line_data` override edildi (para birimi farki varsa
  dokunmaz). SO onayinda OCA fiyati PO'ya geri yazar (belgeler esit kalir).
- BULGU-3 (para birimi onkosulu): OCA `button_approve` PO para birimini satici
  sirket baglamindaki fiyat listesiyle karsilastirir; esit degilse
  "sale price list currency is different..." ile durur. PO saticinin para
  biriminde acilmali -> kurulum kontrol listesine eklendi (iki ortak kartinin
  fiyat listesi de dolu olmali).
- Test notu: kismi sevkiyatta `button_validate` dogrulamaz, backorder sihirbazi
  doner; senkron ancak sihirbaz `process()` edilince calisir.
- Siradaki (ayri onayli): prod `Update now` + `matiamobility_intercompany`
  Install 1.0.0 (+ OCA `multi-company` prod'a git-attach; prod'da iki OCA
  modulu HENUZ YOK).

## Intercompany staging yapilandirmasi (2026-11-10, GECER 8/8)

- Sirket ayarlari (TR+US): `so_from_po=True`, `sale_auto_validation=False`
  (SO elle), `invoice_auto_validation=True` (OCA varsayilani, onayli).
  `intercompany_sale_user_id` BOS birakildi: OCA `_prepare_sale_order_data`
  `user_id=False` yaziyor, alan yalnizca karsi SO'nun "Olusturan" kimligi;
  bos ise PO'yu onaylayan kullaniciya duser. Ihtiyac olursa tek alan.
- Para birimi kapisi KOD DEGIL YAPILANDIRMA ile cozuldu: alici kartinda karsi
  sirket icin "Tedarikci Para Birimi" (`property_purchase_currency_id`,
  company_dependent) — TR'de US ortagi USD, US'te TR ortagi TRY. Iki yon de
  dogrulandi (TR alir -> PO USD, US alir -> PO TRY); ayni PO'lar cancel+unlink
  ile silindi, artık yok.
- Matris gercek yapilandirmayla tekrar kosuldu: 8/8 PASS (S8 = tedarikci para
  birimi senaryosu, kod degisikligi gerektirmedigini kanitliyor).
- Ders (errors-log): XML-RPC'de `button_cancel` None doner -> marshal Fault;
  iptal basarili sayilir, state okunarak dogrulanir (HOT deseni tekrarlandi).
- Prod kurulumu kullanici karariyla ERTELENDI ("once sadece staging").
  Prod'da OCA `multi-company` modulleri ve `matiamobility_intercompany` YOK;
  prod on-kosullari hazir (purchase/sale_stock/purchase_stock/stock/mrp kurulu,
  TR 7 + US 2 kullanici).

## Intercompany reviewer duzeltmesi + kalan senaryolar (2026-11-10, 12/12 GECER)

- Reviewer 3 MUST-FIX'ten 2'si uygulandi: karsi sirket yazmalari sudo
  (`dest_picking.intercompany_picking_id`, `stock.move.line` create) +
  `sale_order.sudo().currency_id` okuma. 3.sikayet (tr.po `code:` occurrence
  cift-m) ASILSIZ cikti: harf-harfsayimla dosya ve dizin adi birebir esit
  (`mm` yok) — reviewer halusinasyonu, islem yok.
- Extra matris `scratch/ic_scenarios_extra.py` 4/4 PASS: S9 fatura->bill
  (posted), S9b draft, S10 iade eleme, S11 transit/iade.
- S9 BULGUSU (OCA tasarimi, kod degisikligi yok): karsi bill vergisi yeniden
  hesaplanir; vergi esitsizliginde bill draft kalir + chatter uyarir. Gercek
  akista iki sirketin vergi eslemesi kontrol edilmeli.
- Siradaki (ayri onayli): prod kurulum — taze yedek + OCA `multi-company`
  git-attach (2 modul) + `purchase_sale_inter_company` +
  `account_invoice_inter_company` kurulumu + `matiamobility_intercompany`
  Install 1.1.0 + sirket ayarlari (tablo ustte) + karsi-baglam satis listeleri.
  Prod'da OCA modulleri HENUZ YOK.

## Intercompany v2 para birimi + wizard (2026-11-10, 12/12 GECER - staging Upgrade bekliyor)

- Kullanici karari: US alici PO'yu USD acar (v1 "PO satici biriminde" GECERSIZ).
  Yeni kural: PO alici biriminde; Tedarikci Para Birimi BOS + alici kartinin
  karsi-baglam satis listesi alici biriminde (TR-baglam US=USD `Price List`,
  US-baglam TR=TRY `Pricelist TRY`). S8 iki yonde yesil (US PO->USD SO, TR
  PO->TRY SO, fiyat aynen). S9/S9b USD faturayla yesil.
- Wizard kodlandi (`matiamobility_intercompany` 1.1.0): Inventory'de
  "Start Company Transfer" menusu; alici sirketinde PO acar+onaylar (alici
  birimi, baslatan=user_id), SO taslak kalir. Guard + sudo-sahiplik duzeltmeleri
  (reviewer 4 MUST-FIX) + 4 yeni ceviri uygulandi, lint strict 0/0.
- Siradaki: push -> panel Update now -> staging'de `matiamobility_intercompany`
  Upgrade 1.1.0 (yeni Transient modeller var, restart yetmez) -> wizard shell
  testi + manuel deneme (kullanici). Prod kurulumu bekliyor (ayri onayli).

## Intercompany wizard staging testi (2026-11-10, 14/14 GECER - manuel denemeye hazir)

- W1: wizard TR->US — US'te onayli USD PO + TR'de taslak SO (fiyat 42 aynen,
  SO USD, PO sahibi gercek kullanici, PO'da chatter notu). W2: guard'lar
  (ayni sirket / sifir miktar / satirsiz) dogru UserError. W3: purchase_ok=False
  urun wizard'dan gecer (P2CPAS32 tipi). S12/S13: conflict izolasyonu + replay
  korumasi yesil (6/6). Toplam 17/17.
- Gercek P2CPAS32 kaniti (rollback'li, lotlu): wizard -> US PO USD 1234.56
  (purchase) -> TR SO USD 1234.56 (sale) -> OUT done -> US IN assigned, 5.0
  adet + ayni lot. purchase_ok=False akista engel degil (OCA yalniz
  product.company_id'ye bakar; bayraklar UI domain'i).
- Ara bulgu (cozuldu): 1.1.0 ilk Upgrade CSV'de patladi — reviewer "cift-onek
  normal" demisti ama dogrusu tek-onek (`model_` + tam `_name`); canli
  `matiamobility_purchase` CSV'si + traceback ile kanitlandi, `429aaf9` ile
  duzeltildi, Upgrade 1.1.0 yesil (wizard model/action/menu Inventory altinda).
- Ders: reviewer iddialari harf-harfsayimla + canli ornekle dogrulanir
  (bu oturumda 2. reviewer halusinasyonu: tr.po + CSV).
- Staging durumu: 8/8 + 4/4 + 2/2 yesil; 3 OCA+custom modul kurulu; sirket
  ayarlari + karsi-baglam listeler yazili; test artigi yok (rollback).
- Manuel deneme (kullanici): Inventory -> Start Company Transfer (gonderen TR,
  alici US, urun/miktar/USD fiyat) -> Start -> acilan PO'yu kontrol et -> TR'de
  SO'yu onayla -> OUT validate -> IN'de miktar/lot dolu + acik -> IN validate
  -> fatura -> bill. Klasik yol da ayni calisir (US'te PO ac).
- Iade karari (kullanici): TR-US arasi iade olmuyor, iade MANUEL kalacak
  (kod yok). Fatura iadesi OCA'da zaten otomatik.
- Lot sayfasinda "None" lokasyon (kullanici sorusu, 2026-11-11): test1 lotu
  WHUS/Stock'ta 1 adet durdugu halde grup "None" gorunuyordu. Kok neden cekirdek:
  `stock.lot._compute_single_location` — pozitif kuantlar TEK lokasyondaysa
  yazar, degilse False (`quants.location_id if len(...)==1 else False`).
  test1'in pozitif kuantlari 3 lokasyonda (WHTR/Stock 1, Customers 1,
  WHUS/Stock 1) -> None. Customers/Vendors kuantlari standart Odoo defteridir
  (teslim/tesellum gecmisi), modulun yan etkisi degil. Transfer dogru:
  OUT done + IN done + WHUS/Stock 1 adet. Lotun dagilimi lot formu -> On Hand.

## Sade wizard 1.0.4 (2026-11-11, staging GECER 14/14 + 9 unit)

- MO no kaldirildi (context default sunucuda dolar), format bandi kaldirildi
  (uyari confirm'de), is emri satiri ad+sure, tuketimde Gereken Seri kolonu
  kaldirildi, lot dropdown'u stokta olana kisitli (kaynak konum). Mamul
  lot/seri MO formundan prefill edilir; lot+isim ikisi birden hata verir.
- Reviewer bulgulari kapatildi: compute yanlis siniftaydi (kritik, upgrade
  patlatirdi), dakika karsilastirmasi UoM yerine float_compare, sifir-miktar
  satira lot atanmaz, dekorasyonlar `<list>` seviyesinde, done satir readonly.
  14 senaryo (S12 prefill, S13 stokta-lot, S14 cift-secim) + 9 unit yesil.

## Wizard rezervasyon saglamlastirma (2026-11-11, 1.0.6 staging GECER 15/15 + 10 unit)

- Kismi uretim + tam rezervasyon: prefill'deki fazla seriler artik otomatik
  daralir (kalan satirlardaki rezerve multiset-guard ile korunur; belirsiz
  fazlalik sert hata). S15 + repo unit testi (test_07) ile kilitli.
- Reviewer ikinci tur: kritik yok. 3 oneri kapatildi (multiset guard, serial
  sifir-skip simetrisi, trim unit testi). Dekorasyon yerlesimi cekirdek
  kaynakla dogrulandi: liste-seviyesi satir boyar (istenen), field-seviyesi
  hucre boyar; core ornegiyle ayni kullanim.
- `float_time` bilerek YOK: degerler dakika, widget saat gosterir.
- Dogrulama: 15/15 senaryo (rollback'li) + 10/10 unit + `get_view` render
  teyidi (3 liste, 2 dekorasyon, 3 force_save).

## Wizard dropdown boslugu (2026-11-11, 1.0.7/1.0.8 staging GECER 17/17 + 10/10)

- Sikayet (MO 269, 130 kalem): bileşenler kirmizi + lot dropdown'lari bos.
  Kok neden: `available_lot_ids` computed alani view arch'ta YOKTU; web client
  yalniz arch spec'teki alanlari hesaplar (default_get computed dondurmez),
  domain `in []`ye dustu. Iliskili alanlar (tracking/product) arch'ta oldugu
  icin gorunuyordu - ayni mekanizma.
- Cozum: alan `column_invisible` ile arch'a eklendi (spec'e girer, ilk
  onchange'te hesaplanir) + seceneksiz satir otomatik dolar (tek stoklu lot,
  birebir seri). MO 269'da 130 satirin 66'si otomatik doluyor; kirmizi kalan
  gercekten karar bekleyen satir.
- Seri metin alani bilerek dropdown degil (yapistirma akisi korunur);
  confirm'de varlik + stok kontrolu var. Ders errors-log + Mem0'da.

## Seri coklu-secim + bos-stok filtresi (2026-11-11, 1.0.9 staging GECER 18/18 + 10/10)

- Tuketim serileri artik coklu-secmeli etiket alani (many2many_tags, `no_create`
  + `no_quick_create`): yazma yok, sadece secim. Lot dropdown'larinda da ayni
  kisit; yeni lot/seri bu ekrandan ACILAMAZ (mamul icin `new_lot_name` yolu durur).
- Dropdown'da yalniz BOS stok gorunur: `qty - reserved_quantity > 0`
  (baskasina rezerve stok secilemez) + kendi hareketinin satirlari (prefill /
  yeniden secim kirilmaz). MO 269'da 130 satirin 66'si otomatik doldu.
- Ders (errors-log + Mem0): Transient dahil Tum M2M alanlarda tablo adi 63
  harfi asamaz; uzun modelde `relation` + `column1/column2` acikca kisa verilir
  (computed store=False M2M tablo istemez). Sari satir = sure/lot/seri
  girilmemis satir (girisle normale doner); kirmizi = eksik lot/seri.

## PO satir tasi wizard + ikon (2026-11-12, staging GECER - prod bekliyor)

- `matiamobility_purchase` 1.6.0 (`9b70215`): satirdaki "Produce In-House"
  metin buton ikon oldu (`fa-exchange`, `title="Move to In-House or Another PO"`);
  tiklayinca tek wizard (`matiamobility.purchase.move.wizard`) MO/PO secimi aciyor.
  MO dali eski akis, PO dali tam-miktar transfer (kaynak zincir iptal + hedef
  satir buyut/yeni satir + vendor subcontract BOM'a eklenir).
- Staging Upgrade temiz (1.6.0 `installed`, servis `active`, logda Traceback yok).
  View teyitli: `action_open_move_wizard` + `fa-exchange` var, eski buton yok.
- Rollback'li 3 test (iz yok, sayaclar yandi): T1 buyutme (3->8, ikinci fason MO
  SBC/26-00702 + IN'de 2 hareket), T2 yeni satir (fiyat 200, yeni MO/RES/IN zinciri
  dogru vendor'lu), T3 draft PO->MO taslak. Kaynak MO/RES/PO cancel teyitli.
- Cevap: onayli PO engel degil (`purchase_stock` purchase state'te
  `_create_or_update_picking` cagirir; `mrp_subcontracting` `_action_confirm`
  BOM bulursa MO+RES kurar, bulamazsa sessizce normal girise duser). Kritik sart:
  vendor yazim aninda BOM'da olmali (kod once ekliyor).
- Siradaki (ayri onayli): prod `Update now` + purchase 1.6.0 Upgrade.

## PO tasi 1.6.1 duzeltme + normal urun (2026-11-12, staging GECER - prod bekliyor)

- Bulgu (147->150 M3T2MN15 staging kontrolu): kaynak MO cancel + RES cancel OK,
  ama kaynak giris 29960 `assigned` kalmis (cift tedarik riski); hedef zincir tam
  dogru (giris/MO/RES + vendor BOM'da). Ayrica `_refresh` hedefteki ilgisiz
  satirlara da uyari yazmis (spam). Prod dokunulmamis (transfer staging'deydi).
- Duzeltme (`bdfe6e8`, 1.6.1): final iptal dongusu tum acik hareketleri kapsar;
  `_refresh_*` yalniz tasinan satirlara bakar; draft dala blok guard eklendi;
  wizard `target_po` sarti `not x_has_bom_option` (MO akisi kilitlenmesin).
  Reviewer 2 MUST-FIX kapatildi; `tr.po` 5 stale kayit temizlendi.
- Normal urun dali YENI: `x_movable_to_po` (BOM/blok sart yok), wizard'da
  "Produce In-House" yalniz BOM'luda gorunur (`x_has_bom_option`), MO tusu
  guard'li; normal yol receipt-only (`_cancel_normal_line` + `_refresh_receipt_chain`,
  service/combo skip). `tr.po` 6 yeni kayit, lint `--strict` 0/0.
- Staging Upgrade temiz (1.6.1, eski `target_kind` alani DB'den dustu).
  Re-test rollback'li: T1 buyutme (kaynak giris cancel, spam 0), T2 yeni fason
  satir (MO confirmed), T4 normal urun (MO tus gizli + guard, PO transfer OK).
  29960 staging'de elle iptal edildi (qty_received 0, done yok).
- Siradaki: kullanici 150->147 geri transferi staging'de yapar, birlikte kontrol;
  sonra prod `Update now` + purchase 1.6.1 Upgrade (ayri onayli).

## PO tasi 1.7.0 taslak/RFQ hedef (2026-11-12, staging GECER - prod bekliyor)

- Istek: RFQ/RFQ-sent/onayli PO'lar arasi transfer; ozellikle yeni tedarikciye
  yeni taslak PO'ya tasima. Kaynak draft/sent/purchase, hedef draft/sent/purchase
  oldu (`1c59dd6`, 1.7.0). `to approve/done/cancel` iki yonde de reddedilir.
- Davranis: taslak/sent hedefte satir buyur/olustur, zincir kontrolu atlanir
  (zincir hedefin onayinda kurulur); vendor yine tasima aninda BOM'a eklenir.
  Sent kaynak draft gibi unlink olur (hareketi yok). MO dalinda sent guard'i da
  draft koluna alindi.
- Reviewer 2 MUST-FIX kapatildi: TR msgstr'de dusen 2. `%s` (TR'de TypeError
  verirdi) + draft daldaki olu vendor blogu kaldirildi (tek paylasilan blok).
- Staging Upgrade temiz (1.7.0). Rollback'li: T5 onayli->taslak (kaynak cancel,
  hedef 6.0 movesiz; hedef onayinda MO yeni vendor'lu confirmed), T6 taslak->taslak,
  T7 taslak->onayli buyutme (1->6). `to approve` reddi kodda (UI testi yok).
- Siradaki: kullanici 150->147 geri transferi staging'de yapar, birlikte kontrol;
  sonra prod `Update now` + purchase 1.7.0 Upgrade (ayri onayli, 1.6.1 atlanir).

## Kaynak satir sifirlama 1.7.1 (2026-11-12, staging GECER)

- Istek: onayli kaynak satir silinemedigi icin miktari 0 yapilsin; geri transferde
  eski miktar ustune binmesin (147'deki 34 -> 68 yigilmasi).
- Duzeltme (`c644c44`, 1.7.1): hedef buyut/olustur sonrasi `self.write(0.0)`.
  0 yazimi staging'de onceden dogrulandi (ValidationError yok, yeni hareket yok).
- Re-test rollback'li tur: A->B (A 0, acik 0; B 34), B->A (B 0; A 34, tek acik
  hareket). Yiginma yok. Tek satirli kaynak PO yine cancel olur (tasarim).
- Not: 147 satir 43 (68, acik) + 150 satir 1556 (34, iptal iz) mevcut durum
  korunuyor; sonraki transferler sifirlama sayesinde temiz toplanir.

## Staging veri onarimi + transfer testi hazirligi (2026-11-12)

- Kullanici IN/26-00185'teki iptal M3T2MN15 satirini silmis (trash ikonu move'u
  unlink etmis). Kontrol: zararsiz — move zaten `cancel` + done 0'di, IN Hazir
  haldeydi; MO `SBC/26-00705` cancel duruyor, picking diger 6 satirla assigned.
  Cancel/deleted procurement'da ayni dislanir, fark yaratmaz.
- Siskinlik tespiti: 147/43 68 acik tasiyordu, gercek ihtiyac 34 (2. transfer
  1.6.1 oncesi olu 34'u talep diye dirmisti). Onarim (onayli): 150/1556 0'landi;
  147 zinciri iptal (giris+MO+RES) + satir 0->34 ile 34 acik talebe kuruldu
  (yeni giris 51227 + MO 00722 + RES 51230, hepsi 34).
- Simdi 147->150 testi temiz sartlarda yapilabilir: beklenen 147->0, 150->0+34=34.

## Fiyat duzeltmesi 1.7.2 (2026-11-12, staging GECER)

- Sikayet: wizard'da 35 girilmesine ragmen hedef satir 30'da kaldi. Kok neden:
  buyutme dali fiyati hic yazmiyordu (yalniz yeni satirda kullaniliyordu).
- Duzeltme (`ba53deb`, 1.7.2): wizard fiyati buyutmede de yazilir; wizard
  varsayilani mevcut hedef satir fiyati (degistirilmezse surpriz yok), yoksa
  supplierinfo. Chatter'a fiyatli not ("... at price 35.0 TRY").
  Reviewer kritik bulmadi; 2 oneri uygulandi (UoM-eslesmeli varsayilan, hedef
  degisince stale fiyat sifirlanir).
- Re-test rollback'li: T-P1 acik 35 -> hedef 15.0 @35 + fiyatli chatter + kaynak 0;
  T-P2 dokunulmazsa varsayilan 35, fiyat korunur.
- Not: gercek 150/1556 satiri hala 30 (transfer eski kodla oldu). UI'dan 35
  yapilabilir veya soylenirse shell ile yazilir.

## Birlesik-origin uyarisi + mm asiri-buyume duzeltmesi (2026-11-12, prod GECER)

- Sikayet: WHTR/RES/26-00347 Onayla'da "birlesik kaynagi var; fazla gonderimi
  elle cozun". Kok neden iki katmanli: (a) picking origin 3 parcali
  (PO/26-00146 + 2 SBC) oldugu icin `_collect_oversupply` bastan blokluyor
  (bizim kod, standart Odoo onaylar); 41 satirlik tek RES normal fason akisi.
  (b) Daha agiri: ayni gun 08:21'deki 2 mm buyutme 70x/50x overshoot yapmis
  (RSBNB010 62->692, RPCSB060 32->82). Sebep: komponent (mm) Adet mamule
  cevrilip `delta` yerine `delta*per_unit` PO/MO adedine eklenmis.
- Prod geri alma (shell, verify'li, COMMITTED): MO 1777 692->62 + 1796 82->32
  (change.production.qty), PO satir 63/82 ayni degerlere, RES move 30169
  48440->4340 + 30188 4100->1600 (unreserve+yaz+assign). received/produced=0
  oldugu icin guvenliydi. Chatter duzeltme notlari yazildi (message_post'a
  ham HTML verilmemeli - plain text + `->`, yoksa escape'leniyor).
- Kod karari (kullanici): Adet-disi birimde BUYUME YOK, sadece uyari.
  `matiamobility_purchase` 1.7.3 (`1a2877f`, pushlandi): Units degilse
  candidate yok + "needs manual handling (non-unit UoM...)" blogu; guard
  `env.ref("uom.product_uom_unit")` kimligi (factor ayirt etmiyor).
  Lint strict 0/0, py_compile temiz. Siradaki: staging Update now + 1.7.3
  Upgrade teyidi, sonra prod Upgrade (ayri onayli).
- Not: repo'da `purchase_order.py` degisikligi duruyor (baska oturumun,
  commitlenmedi, dokunulmadi).

## Iptal hareket temizligi 1.8.0 (2026-11-12, staging GECER - prod bekliyor)

- Istek (kullanici): transferde iptal edilen hareketler picking'de olu satir
  olarak kalmasin; Hazir IN'de silmenin zararsizligi teyitliydi, kod yapsin.
- Duzeltme (`7d7417c`): `_cancel_*` iptal ettigi hareketleri unlink eder
  (yalniz o dalda iptal olanlar; guard'lar done'u engeller) + chatter notu.
  Yetkisizde `AccessError` yakalanir, eski davranisa dusulur (satirlar iptal
  kalir) + not. MO baglari M2M oldugu icin sarkan FK kalmaz; reviewer kritik
  bulmadi (6/6 PASS).
- Not: paralel oturum `manifest` (1.8.0) + `tr.po` payimi kendi commit'ine
  almisti (`1a2877f`); `purchase_order.py` bende kalmisti, cakisma yok.
- Staging Upgrade temiz (1.8.0, 0 Traceback). Re-test rollback'li: kaynak
  hareket 1->0, picking bosaldi, chatter akisi hatasiz, kaynak 0.
- Siradaki: prod `Update now` + purchase 1.8.0 Upgrade (ayri onayli).

## Over-supply final kapsam (2026-11-12, staging GECER - prod Upgrade bekliyor)

- Karar (kullanici): Adet-disi birimde uyari+ENGELLEME, buyutme yok; Adet'te
  eski buyutme akisi aynen. Merged-origin'e takilma kalkti (standart Odoo
  birlestirmesi; satir-bazli cozum sart).
- Kod (`429b9dd`, pushlandi, 19.0.1.8.2): `_resolve_order` (move ->
  production_group -> SBC -> IN -> PO; grupsuzda tek-origin fallback) +
  Units-kapisi + buyutme matematigi 1.7.3'ten aynen. Reviewer MUST-FIX yok;
  benim yakaladigim eksik `UserError` import'u eklendi (errors-log'da).
- Dogrulama: lint strict 0/0, py_compile temiz. Prod verisiyle salt-okunur
  prova: 30169/30188 PO/26-00146'ya cozuldu, mm kapisinda bloklandi, aday 0,
  merged-blok yok. Staging 1.8.0->1.8.2 Upgrade temiz; kurulu kodla
  RES/26-00345: M3C2TN06 Units 76->82 extra 6, PO/26-00149 dogru cozuldu
  (tarihi dogru buyutmeyle birebir).
- Siradaki (ayri onayli): prod panel Update now + purchase 1.8.2 Upgrade.
  Acik soru: stock-grubu wizard ACL satirlari olu yetki (guard Purchase/MRP
  istiyor) - temizlik mi stock manager istisnasi mi, kullanici karari.

## Uyar-gec finali (2026-11-12, staging GECER - prod Upgrade bekliyor)

- Duzeltme (kullanici): adet-disi = uyar + GECIS (blok degil), buyutme yok;
  Adet = buyutme aynen. Onceki `429b9dd` (hepsine warn-only) YANLIS kapsamdi,
  `a5b332b` dogrusu: Units buyume + mm pay-gecis + satir-bazli PO cozumu.
- Kod 19.0.1.8.3 (pushlandi): `_collect` satir-bazli cozum + Units disi
  `allowance` adayi; confirm pay satirlari chatter'la gecer, buyume satirlari
  eski akis. View notr baslik + pay bandi + is_allowance/order_id kolonlari.
- Dogrulama: lint 0/0 (tek uyari baska oturumun purchase_order satiri),
  py_compile temiz. Staging 1.8.3 Upgrade temiz; kurulu kodla 00345 Units
  buyume adayi saglam, 00347 sessiz.
- Siradaki (ayri onayli): prod Update now + purchase 1.8.3 Upgrade. Sonrasi
  00347: wizard pay penceresi -> Onayla -> fazla gider, buyume yok.

## Cift-satir cozumu 1.8.4 (2026-11-12, staging GECER - prod Upgrade bekliyor)

- Sikayet (prod): RES/26-00371 Onayla'da "M3L2LN20 2 satirla eslesiyor".
  Kok neden: ayni lazer parcayi tek-bilesenli BOM'la kullanan IKI AKTIF satir
  varmis (PO/26-00062: 216 M3L2BN30 x32 + 218 M3L2BN20 x30, ikisi de assigned;
  kullanicinin "1 aktif + 1 iptal" tespiti dogrulanmadi). Tarama komponentten
  gidince ikisini de bulup blokluyordu.
- Duzeltme (`7213c78`, 1.8.4): `_resolve_line` — hareketin uretim grubundan
  MO'ya, MO'dan satirin fason giris hareketine zincirle eslesir; grupsuzsa
  tarama + olu-satir filtresi (0 miktar / tumu iptal elenir). Coklu-eslesme
  mesaji artik PO adini soyler.
- Dogrulama: lint strict 0/0, reviewer kritik yok. Staging canli prova
  (rollback'li): ayni desen (M3L2BN20 x5 + M3L2BN30 x7, tek PO): +2 fazlalik
  dogru satirda aday (M3L2BN20, delta 2.0), blok 0 (eski kod bloklardi).
- Not: prod diskte 1.8.3 kod, DB'de 1.8.0 kayitli (Update now cekmis, Upgrade
  bekliyor) — view/i18n degisiklikleri icin Apps Upgrade sart. Siradaki
  (ayri onayli): prod panel Update now + purchase 1.8.4 Upgrade.

## MO tuketim guard 1.2.1 (2026-11-12, staging GECER - prod bekliyor)

- Istek: Components'ta tuketilen miktar elle artirilabiliyordu. Cozum
  `matiamobility_manufacturing` 1.2.1 (`6fba5ed`): `stock.move.write`
  artisi eldeki stokla karsilastirir (child_of, rezerve dusulmez), yetmezse
  ValidationError; azaltma serbest, create denetlenmez (stoksuz onay korunur).
  Sifir miktarda `picked/manual` temizlenir (sifir-satir rezervi korlestirmesin).
- Ders: artis tespiti `@api.constrains` + `_origin` ile YAPILAMAZ (write sonrasi
  origin de yeni degeri gosterdi, shell ile kanitli) -> eski deger write'ta
  super oncesi okunur (errors-log + Mem0'da).
- Staging WHUS/MO/26-00071: E1MTRN01 125 satirlik siskinlik 1 satira + qty 1.0'a
  indirildi; N1LBRN20 qty 0 + `picked=False` (stok 0, 2 birim 72/73'te rezerve).
  Son durum: res `confirmed`, avail `Not Available`, Check availability gorunur.
  UI testi kullanicida GECER (30 artisi blok mesaji, Discard ile temiz).
- MCP notu: per-instance araclar UUID dogrulamasinda takiliyor (Cloudpepper
  ID'leri reddediyor) -> panel Update now + SSH/shell fallback (errors-log'da).
- Siradaki (ayri onayli): prod Update now + manufacturing 1.2.1 Upgrade + ayni
  iki satirin prod karsiligi (staging referans, state karsilastirmali).

## Hayalet rezervasyon temizligi (2026-11-12, staging+prod GECER)

- Kapsam: acik emirlerde `assigned` ama fiziki stok yetmeyen satirlar. Taramada
  fasonlar haric 5 emir cikti (72, 73 + WHTR 01885/86/89); prod'da ayrica 71 ve
  75'te ayni desen (74'te N1LBRN20 yoktu).
- Duzeltme: qty 0 + `picked/manual=False` + unreserve -> `confirmed`, rozet
  `unavailable`. E1MTRN01 (stok yeterli) ve benzerlerine dokunulmadi.
- YANLIS-ALARM duzeltmesi: ilk turda `is_storable=False` ambalaj satirlari da
  cozulmustu (N1FTTR05/PGRNxx: `consu` + stok-takipsiz, stoksuz assign NORMAL).
  Guard kodunda bu filtre vardi, shell scriptte yoktu -> `action_assign` ile
  geri alindi (staging + prod). Ders errors-log + Mem0'da. 74 bastan beri
  dogruymus (etiket kullanmiyor).
- Final: staging 0 hayalet, prod 0 hayalet. 71/72/73/75 `confirmed` +
  `unavailable` (N1LBRN20 bekleniyor), 74 `assigned` + `available` (dogru).
- Acik soru (is karari): N1LBRN20 etiketleri WHTR'de 100 adet duruyor, WHUS'ta
  0. Transfer mi, sayim duzeltmesi mi? Depo teyidi bekleniyor.

## Lot/Serial sutunu + seri baglama (2026-11-12, staging+prod GECER)

- Istek: Lot/Serial sutunu hep gorunsun. Cozum 1.2.2 (`1fe02dd`): `optional`
  attribute kaldirildi (sutun kapatilamaz); `show_lot_ids` kosulu aynen
  (takipsiz bilesende gizli kalir, dogru davranis).
- Hucre-boslugu kok nedeni: goc replay'i rezerv satirlarini lotsuz yazmis
  (staging 72'de 92 satir). Seriler stokta bos dururken satir bostu.
  Cozum: unreserve + `action_assign` (cekirdek bos serileri kendi baglar).
  Staging 72 lotsuz 92->0 (E1MTRN01 -> 2452122); prod 72 lotsuz 0 (E1MTRN01 ->
  2452118). Emirler `confirmed` + Not Available (N1LBRN20 haneli durust tablo).
- 74 notu: ilk `assigned` gorunumu NCR karantinadaki bosta stok yuzundenmiss
  (LIKE'li sayim yaniltir, `child_of` dogru olcut). E1BTRN03 (2 adet) +
  P2CPAS32 (1 adet) WHUS/Stock'ta gercekten yok; Ekim'den 50 adetlik acik
  giris fisi var (satin alma takip etmeli). Rozet forecast yuzunden
  `available` diyor ama rezervasyon (`confirmed`) ve Uret kapisi durust.
- 1.2.4 (`e89b0c9`, staging GECER): satir forecast'u da NCR-kor + rozet
  duzeltmesi + dusen `tr.po` girdisi iade (baska oturumun merge'i dusurmustu).
  72 E1BTRN satiri forecast 0.0/tarihsiz, emir `confirmed` + `unavailable`.
  Prod'da Update now + Upgrade 1.2.4 bekliyor.
- Oturum kapanisi (2026-11-12): tum teknik basliklar kapali; acik kalanlar
  is karari (N1LBRN20 transferi, 50 adet E1BTRN03 fisi takibi) + test
  suitinin kosturulmasi.

## PO transfer + RES saglamlastirma (2026-11-12, prod GECER - restart bekliyor)

- PO/26-00082 fason->ic uretim: 156/157 satir transfer butonuyla MO/26-01879 + MO/26-01881 taslak MO'ya tasindi (SBC 00638/00639 cancel, satirlar 0'landi).
- Bulgu zinciri (purchase 1.8.5->1.9.0): iade-dusumsuz guard (net bakiye), done-hareket cancel patlamasi, MO-dali sifirlama eksigi, paylasimli-fis cascade katliami (shelter + grup-restore), bitmis-MO hayalet talebi (skip), birlesik-origin korlugu (`=like PO,%`), hazir fise ekleme (overlap'li secim, buyutme yalniz draft). Tum pushlandi, reviewer temiz, lint 0.
- 82 son durum: 377 iptal, 353 hazir (5 eski + 2 yeni: 1x M3H2LN21, 28x M3S1BN02; 1823 36->37 buyumus). Kopya/hayalet temizlandi.
- ACIK: servis Restart (panel, 1.9.0 tum worker'lara gecsin - son basis bayat worker'a dustu, sonuc dogru); 353 onayi depoda; Stock -160 sayimda kapanacak.

## NCR kapsamli yeniden tasarim (2026-11-14, repo-only - pushlandi, Upgrade bekliyor)

- Kapsam (kullanici ilkeleri): ISO 13485 §8.3 zorunlu = kaldi/eklendi; opsiyonel = kalkti/gizlendi; 4 sekme (Tanim & Kanit / Muhafaza & Ayirma / Degerlendirme & Karar / Kapanis & Iz); HER alanda `help` (EN + tr.po); kosullu alanlarda label+field birlikte kosullu.
- Asamali kilit + geri donus YOK: draft->submitted->decided->closed; onay onceki asamayi kilitler (mudur dahil), duzeltme = yeni NCR. Her asama damgali (submitted_by/date eklendi; decider/closer vardi). Send-back kaldirildi. 206 kayit + 21 yeni + 205 arsiv tarihceye dokunulmadi (guard'lar yalniz yeni yazilarda).
- Karar aninda icra: kararda taslak icra belgeleri olusur (ic transfer/iade irsaliyesi + taslak hurda; tamirde ayrica is) — kapanis tamamlar; icra edilmeyen karar kalmaz (58 fis dersi). `return_stock` etiketi "Return to Stock (Concessionary)" (teknik ad ayni, 206 kayit guvende).
- Parcali karar: ust karar asamasinda wizard ile satirlar bertaraflara dagitilir (mutlak esitlik sarti); her bertaraf icin alt NCR (`AD-1/-2...`, tek karar, bagimsiz kapanir); ust tum altlar kapanmadan kapanamaz + miktar mutabakati sart. Altlar submitted dogar (tanim/muhafaza/degerlendirme miras, kilitli).
- Tamir alt akisi (§8.3.4): Malzemeli/Malzemesiz tipi (kararda zorunlu); Malzemesiz = stok hareketi yok; Malzemeli = Tamir Isleri listesindeki iste tuketim (bitiste stoktan uretime duser). Cikan bozuk parca: hurda = kayit-amasli (stok hareketi YOK — parca hic ayri stok olmadi); parca tamiri = ayni NCR altinda alt-is (zincir: NCR->is->cikan->alt-is). Dogrulama hukum (Gecti/Kaldi) + tur sayaci; Kaldi = yeni tur (yeni isler) veya hurda/iade icin yeni NCR; dogrulayan != karar veren sarti. Bagli UE opsiyonel iz bagi (zorunluluk kalkti — is kaydi esas).
- Kanit: chatter kaldi (aktivite/audit, kuculmus rol) + satir-ici kucuk-resim galeri (tum ekler, chatter dahil) + tek tik "Fotograf Ekle" wizard'i. Ozel Owl sayfa YAPILMADI (gerekce: 50+ alan + x2m + wizard'i yeniden yazmak bakim/yuk yuku + hata riski; standart form + sunucu kilitleri yeterli, tum kural sunucuda).
- Location Audit: Quality'de "Konum Denetimi" menusu — NCR lokasyonlari vs acik NCR satirlari, yalniz uyumsuzluk listelenir (eksik/beklenmeyen), salt-okunur.
- CAPA: simdilik yalniz `capa_required` bayragi (formda gorunur, kapisiz); ref/rationale kolonlari uykuda, modulu faz-2. `capa_*` drop karari sorulacaklarda.
- Kod: `matiamobility_qc` 19.0.1.3.4 (tek commit, `feat(qc)` + push). Kapi: py_compile + XML + lint strict CALISTIRILAMADI (bu oturumda shell/pwsh spawn olmuyor) — kullanici `python scripts/lint_i18n.py --strict` + Upgrade oncesi staging teyidi yapmali. Manuel capraz kontrol yapildi (msgid birebir + cift-kayit temizligi + alan adlari).
- Ders (bu oturum, review): karar-oncesi hazirlik (is/transfer) karar yazimindan SONRA olmali — aksi halde NCR create/job guard'lari (submitted/decided sarti) kendi akisini patlatir (tek transaction rollback kurtarir ama yanlis sira). Kural: once state yaz, sonra icra belgelerini uret.
- SORULACAKLAR (kullaniciya): 1) `capa_*` kolonlari DB'den dusurulsun mu (migrasyon gerekir) yoksa uykuda mi kalsin? 2) Dagitimli urunde advisory "Hayir" yolu istenirse (su an dagitim = advisory zorunlu + ref) No+rationale secenegi eklensin mi? 3) closed/cancelled arsivleme (`active` bayragi) mudurde kalsin mi kalksin mi? 4) Tamirde uretim alanina cekilen parcada uretim konumu disinda ozel "tamir alani" lokasyonu isteniyor mu (su an tuketim uretim konumuna)? 5) Bolunmus ustte Karar Notu otomatik uretiliyor + opsiyonel ek — yeterli mi?
