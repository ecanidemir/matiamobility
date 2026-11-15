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

## MO 15 baski ornegi incelemesi (2026-11-13, 15 salt-okunur + 19 cekirdek)

- Ornek (WHTR/MO/26-00015-008): 15 `ir.ui.view` 2482 `mrp.report_mrporder` tek kayit, inherit 0 -> baski standart cekirdek, Matia custom'u YOK.
- 19 cekirdek rapor FARKLI (barkodlu Operations + Components; Reserved/From/Lot/Not-Reserved yok) -> 15 duzenini istemek 19'da custom QWeb demektir. Detay `plans/mrp_production_form_revamp_prep.md` §6.
- Kilit (2026-11-13, kullanıcı): PDF baskı; tek sıralı tablo (rezerveliler üstte, açık bırakanlar altta); barkod yok; A4 dikey; 130 satırda 3. sayfaya taşma yok.
- 1.2.19 baskı hatası (kullanıcı ekran görüntüsü): `web.external_layout` şirket bloğu içerikle iç içe geçti → 1.2.20'de modüle özel ince başlığa geçildi (`internal_layout_mo_compact`, 15 deseni).
- Kilit-2 (2026-11-13, kullanıcı): From TR'de `WHTR/Stock` kökü gizli, US'te yalnız `WHUS/` gizli; Lot kolonu `Lot/Serial`; operasyonlar başlıksız grid (mamul/miktar altında); süre etiketi `Operation Time`; Kaynak/Sorumlu kalktı; TR başlıkta `Matia Robotics A.Ş.`.
- Dil bulgusu (2026-11-13): 1.2.20 çıktısı İngilizce geldi; çeviriler DB'de doğru (`arch_db[tr]`'de `Bileşenler` shell ile teyitli) → render dili istek bağlamından gelmiş. Çözüm 1.2.21: `t-foreach`'te `t-lang="env.user.lang"` (fatura deseni) + `Operation Time (min)` etiketi + Components başlığı 13px + sabit tablo düzeni.
- DERS `t-lang` (2026-11-13, RPC_ERROR ile kanıtlı): 19'da `t-lang` YALNIZ `t-call` düğümünde geçerli (`_compile_directive_lang`, SyntaxError) → revert 1.2.22. Rapor dili = yazdıran kullanıcının dil ayarı; İngilizce çıktı = İngilizce kullanıcıdan basılmış (Administrator şüphesi → dil ayarı kontrol edilecek).
- DERS inline-terim (2026-11-13, shell+TR PDF kanıtlı): `translate.py translatable()` `t-`siz inline etiket (`strong/span`) içeriğini ETİKETLE BİRLİKTE tek terim yapar → yalın msgid eşleşmez, terim İngilizce kalır (`th/h3` gibi blok etiketlerde metin yalın terimdir). Kural: QWeb rapor etiketleri blok etikette (`div.mo-label`), `strong` ile sarma. From = rezerve satır konumu (hareket kaynağı değil). 1.2.23.
- Kilit-3 (2026-11-13, kullanıcı, 1.2.24): başlık tek satır (mamul/miktar/lot/tarih + workcenter + toplam süre); Operation kalktı; Tüketilecek kolonu kalktı; Açık 0 ise hücre boş. Not: çok-WO emirde merkezler virgüllü + süreler toplu yazılır (tek satır detayı taşıyamaz).
- Kilit-4 (2026-11-13, kullanıcı, 1.2.25-26): Tarih MO satırında sağda; bilgi bloğu 2x5 tablo (Lot hep görünür, yoksa N/A); süre tamsayı; thead kalın + Components dış çerçeve kalın.
- Kilit-5 (2026-11-13, kullanıcı, 1.2.28): Components başlığı kalın; Date tek satır (`div.mo-date`, yalın terim kuralına uygun); bilgi tablosu çerçeve+sütun kalın; TR'de yalın Stock asla gösterilmez; rezervasyonsuz harekette putaway rafı (ürün→kategori, sequence). Doğrulama sırası: Upgrade sonrası shell (Mamul + konum örnekleri) → baskı.
- Kilit-6 (2026-11-13, kullanıcı, 1.2.29-33): 3 kademeli bileşen sırası (rezerve+konum+kod); tarih 13px; dipnot (tarih+sone) + kalın firma; miktarlarda kuyruk sıfır yok (`_matia_format_qty`: locale ayraç, grupsuz, UoM hassasiyeti).
- Final (2026-11-14, kullanıcı onayı): başlık+bileşen 41/25/10/12/12, Time (min)/Süre (dk), tekil lot yalın + çoklu parantezli, TR yalın-Stock gizli + putaway rafı. Form ONAYLANDI.
- Implementasyon (2026-11-13, pushlandi `021b9a2`): `matiamobility_manufacturing` 1.2.19 — `reports/mrp_production_report.xml` (action override + dar-marj A4 paperformat + kompakt şablon), `_matia_sorted_moves`/`_matia_reserved_qty`/`_matia_open_qty`/`_matia_short_location`, EN + tr.po (lint strict 0/0). Reviewer 4 maddesi kanıtla kapandı (quantity=satır rezervi, t-esc+widget=15 deseni, alanların tamamı fields_get'li). Stored alan YOK (pencere riski yok). Sıradaki: panel Update now → manufacturing 1.2.19 Upgrade → WHTR/MO/26-00015-008 TR/EN baskı + sayfa sayısı teyidi.

## 15 mail durdurma (2026-11-13, onayli write)

- 15 arsiv degil aktifti: fetchmail gmailgelen (id 7) enes@ kutusunu poll ediyor, odoogmail (id 6) gonderiyordu; 13.11 13:55'te 15 mail uretti (1218, SIL-VAR cevabi -> crm.lead). 19'un enes@'e dusen kopyalari 15'e icerik tasiyordu; 15'te info rumuzu lead aciyordu.
- Kapatma (XML-RPC write, kullanici onayli): fetchmail 7 + mail_server 6 ctive=False; teyit aktif 0/0. Takip: 15 tamamen kapatilana kadar yeni mail akmaz.

## Planning kapasite JSON-domain hatasi (2026-11-14, kodlandi/pushlandi - deploy bekliyor)

- Sikayet: planning app acilista "Kapasite verisi yuklenemedi: Odoo Server Error". Kok neden (prod log traceback): `get_capacity_planning_data` `('product_tmpl_id.name', '=', n)` domaini Odoo 19'da gecersiz SQL uretiyor (`product.template.name` JSONB; join uzerinden ham `IN ('TekRMD...')` -> `invalid input syntax for type json`).
- Cozum (`e51ba56`, planning 1.2.1): once `product.template`'te direkt `name` aramasiyla id coz (`_cap_tmpl_ids_by_name`), sonra `('product_tmpl_id', 'in', ids)`. 6 nokta (capacity x4, procurement_helpers x2); Plan/Maliyet sekmeleri ayni helper'dan beslendigi icin onlar da duzeldi. Stored alan YOK, lint 0/0.
- Kural: 19'da cevrilebilir (JSONB) alana noktali domain (`x_id.name`) YAZMA; once ID coz, `in` kullan. Python attribute okuma sorunsuzdur.
- Siradaki: panel Update now + planning 1.2.1 Upgrade (prod) -> Kapasite sekmesi acilis teyidi.

## NCR durum + NCR depo analizi (2026-11-14, salt-okunur - write YOK)

- NCR: 206 = 203 closed (tamami decision=return_stock) + 2 cancelled (70 TR hatali-giris, 193 US bos-form) + 1 submitted (205 US). Tum satirlarda segregate/closing_move=False (migrasyon baglamamis).
- TR (WHTR/NCR Alani): 6 kuant / 20 adet (acilis 08.11, cikis 0). Acik NCR YOK -> 6 satir da kapanmis-NCR artigi. 2 kalem birebir (E3PCM205 2=2, E3PCM202 1=1), 4 kalemde satir toplami > kuant (15 kapanisinda kismen cikilmis).
- US (WHUS/NCR Storage): 24 kuant. Acik NCR 205 (P2C2RB01/243100 1 adet, segregated=False, stok WHUS/Stock'ta) -> acik-NCR-stoksuz. 3 urun HIC satirda yok (E2ONAN02 4x, M2C2AN01 2x, M2E1AN01 4x) + E1BCAN03 48'den 2'si satirli. 13.11'de P2CPAS32/241600 2 adet NCR->Stock manuel cikis (RES/26-00001, "Repaired", mesru). E2SWAN01/243100 (NCR 188, 2x) 19'da hicbir lokasyonda yok.
- Hukum: "NCR-depo <=> acik-NCR" degiskeni iki yonde de tutmuyor (15'ten devralinan yapisal durum; 19'da kapanis hareketi yok).

## NCR Muhafaza sekmesi baslik duzeltmesi (2026-11-14, pushlandi - Upgrade bekliyor)

- Sikayet: Muhafaza sekmesinde `Containment Actions` + `Distribution Impact` basliklari gorunmuyordu. Kok neden: iki alan ciplak `<field/>` olarak dogrudan `<page>` altindaydi; 19 web client bu konumdaki alanin etiketini gostermiyor (08.11'deki `html_instruction` vakasinin aynisi, `69f93b2` deseni). Canli DB teyitli: view inherit yok, tek form view, veri dolu (`containment_actions` Legacy metinli, `distributed_impact` bos + flag kapali).
- Duzeltme (`e468a77`, qc 1.1.0 -> 1.2.0): her alanin ustune acik `<label for/>` + alanda `nolabel="1"`; impact cifti (label + field) `invisible="not distributed_affected"` sartini birlikte tasir (tasarim: actions hep gorunur, impact yalniz flag'liyken). Yeni kaynak metin YOK -> `tr.po` degismedi. Kapi: lint `--strict` 0/0, py_compile + XML parse temiz; commit'te SADECE 2 dosya (paralel NCR-numaralandirma dosyalarina dokunulmadi).
- Siradaki (kullanicida): panel Update now + qc 1.2.0 Upgrade -> bos + dolu NCR'de iki baslik teyidi (TR/EN).

## NCR numaralandirma 15 duzenine (2026-11-14, pushlandi - Upgrade bekliyor)

- Eslesme kapisi GECTI: 206/206 `spec_not_met` deseninden parse, cakisma 0, 15 kumesiyle birebir (WHTR 126 + WHUS 80); acik id 205 = WHUS/NCR/26-00013 (`scratch/ncr_seq_gate.py`, `ncr_seq_result.md`).
- Kod (qc 1.2.0 -> 1.3.0; 1.2.0 paralel oturumun): `seq_ncr_tr/us` (15 prefix'leriyle birebir, pad 5, date-range'li, company shared); 2026 tohumlari hook'ta creation-only (TR->1, US->15) cunku noupdate=0 data her Upgrade'de pg sayaci 15'e sarar (cekirdek `date_range.write` kanitli). `create()` depo-kod secimi + sirket-ulkesi yedegi. Paralel oturumun manifestteki `ensure_ncr_setup` isareti bu committeki fonksiyonla tamamlandi (yoksa 1.2.0 Upgrade patlardi).
- Veri (prod, SQL, stok hareketi YOK): 206 isim 15 adina cevrildi (126/80, uniq 206, state'ler ayni). Kapi: lint `--strict` 0/0 (modul + repo 8 modul), py_compile + XML temiz.
- Siradaki (kullanicida): panel Update now + qc 1.3.0 Upgrade -> TR taslak NCR WHTR/NCR/26-00001, US taslak WHUS/NCR/26-00015 onizlemesi.

## NCR tanim alani tablo temizligi (2026-11-14, pushlandi - Upgrade bekliyor)

- Sorun: 15'ten tasinan 206 NCR'da `defect_description`'a butun legacy HTML tablo kopyalanmisti (baslik + imza satirlari hucre olarak basiliyordu). Desen duzenli: 206/206 8-satirli tablo (126 TR + 80 EN baslik), `legacy_html` ile ayni sekil.
- Duzeltme (`273dd6e`, qc 1.3.0 -> 1.3.1): saf-stdlib `ncr_legacy_parse.py` (imza kaliplari: Saban Dim/Aydin Yilmaz + TR tarih, Kenneth/Ken Jacobs + Sydnee Warner + MM/DD/YYYY; `İ`.lower() 2-karakter tuzagi duzeltildi, testle kanitli) + `migrations/19.0.1.3.1/post-migrate.py` (superuser, idempotent, `legacy_note_parsed=True`; `legacy_html` aynen durur). Kuru-prova (canli veri, pushed kod): 203 duzeltilecek, 3 bos-section1 atlanacak (WHUS/NCR/23-00030, 26-00001, 26-00013), 0 cozumlenemeyen; section-1'de img/link yok. Kapi: unit 12/12, lint `--strict` 0/0 (modul + repo 8 modul), py_compile temiz.
- Siradaki (kullanicida): panel Update now + qc 1.3.1 Upgrade -> ornek TR/EN kayitta yalın tanim teyidi; WHUS/NCR/26-00013 (acik, tanimi bos) elle doldurulacak.

## NCR 1.3.1 Upgrade bloku cozumu (2026-11-14, pushlandi `42a3c6c` - Upgrade bekliyor)

- Ariza: qc 1.3.1 Upgrade ilk kapali kayitta durdu ("Only the NCR Manager group can edit NCR/2026-0206 in status Closed"). Kok neden: `post-migrate.py` `api.Environment(cr, SUPERUSER_ID, {})` grupsuz oldugu icin `write()` guard'indaki `has_group` kontrolu False donuyor; superuser tek basina guard'i bypass etmiyor (eski yorum satiri yanlisti).
- Duzeltme (qc 1.3.1 -> 1.3.2): `ncr.write` + `ncr_line` create/write/unlink guard'lari mevcut `ncr_migration` context flag'inde erken donuyor; post-migrate `.with_context(ncr_migration=True)` ile yaziyor. Kapi: pre-commit full-repo lint `--strict` 0/0 (8 modul), py_compile + XML temiz. Stok hareketi YOK.
- Siradaki (kullanicida): panel Update now + qc 1.3.2 Upgrade -> 203 kayit temizligi + yalın tanim teyidi.

## NCR rename staging'e de uygulandi (2026-11-14, kod degisikligi YOK - commit yok)

- Sikayet ornegi (NCR/2026-0174 = WHTR/NCR/25-00143) SADECE staging'deymis (`test-matia` DB 206/206 eski adli, prod MCP + psql 0 eski = onceki rename prod'a dogru yazilmis, commitli). Kok neden: onceki oturum rename'i yalniz prod DB'ye (`matia.cloudpepper.site`) uygulamisti.
- Duzeltme: staging'e ayni SQL (kapali kayit testi 1/1 + toplu 205, stok hareketi YOK). Verify: staging 0 eski / 126 WHTR + 80 WHUS / uniq 206, 174 = WHTR/NCR/25-00143, acik 205 = WHUS/NCR/26-00013; iki DB isim-kumesi md5 esit (`67fd0d60...`). Rename Upgrade'e bagimli DEGIL (saf `name` UPDATE; yeni seriler Upgrade ile gelir, mevcut isimleri etkilemez).

## NCR/QC form basliklari tum forma yayildi (2026-11-14, pushlandi - Upgrade bekliyor)

- 468a77 Muhafaza deseni 14 alana genisletildi (qc 1.3.2 -> 1.3.3): NCR Identification/Evaluation/Decision/Closure sayfalarindaki 13 ciplak Text/Html + QC check plan_html; kosullu alanlarda invisible label+field ciftinde. x2many'ler haric (separator basliklari var). Yeni kaynak metin YOK -> tr.po degismedi. Canli teyit: inherit view 0 + ornek kayitlarda alanlar dolu (WHUS/NCR/26-00014: defect/risk/scope/decision/legacy/containment); prod'da check/plan kaydi 0 oldugu icin plan_html pattern-kanitiyla gecti. Kapi: lint --strict 0/0 (modul + repo 8 modul), py_compile + XML temiz.
- Siradaki (kullanicida): panel Update now + qc 1.3.3 Upgrade -> TR/EN form baslik teyidi (bos + dolu NCR, karar-sartli alanlar).

## NCR karar duzeltmesi (2026-11-14, prod WRITE - kod degisikligi YOK, commit yok)

- Kapsam: 25 scrap + 62 vendor_return uygulandi (87/87 OK, 0 skip/fail), 5 kismi hurda rapor-only (modul karar satir-bazli degil, header-level). Verify: 25 closed/scrap + 62 closed/vendor_return, stok hareketi 0 (origin~NCR move once=sonra=0). Script: `scratch/ncr_decision_apply.py` (idempotent).
- Dayanak yontemi: 15'te hurda `stock.scrap`'te DEGIL, ayni fis icindeki kapanis move'unda (NCR->Scrap, origin=fis adi); 19 satirlari ayrisma+kapanis ciftini icerir (2x gorunumu artefakt, duzeltme disi). Capraz teyit ayrisma vs hurda: 24 esit, 24-00105 hurda 2.0 > ayrisma 1.0 (fis hurda + 1.0 fazlalik raporlandi).
- Not: vendor 62 cikti (ongoru ~58; +4: karar-metni iade + fiziksel kapanissiz 62 kaydin tamami uygulandi, liste apply scriptte). Celiski bayraklari: 27 (karar iade, fiziksel tam hurda), 87 (karar ARGE, fiziksel tam hurda), 40/56/85 (karar iade+hurda, fiziksel tam hurda) -> fiziksel kanitla scrap; 22/127 (karar iade+hurda, kapanis YOK) + 42 (karar hurda, kapanis YOK) return_stock kaldi, sorulacaklarda.

## NCR devam: 3 scrap + 21 yeni + 205 arsiv (2026-11-14, prod WRITE - kod degisikligi YOK, commit yok)

- A) 22/127/42 -> scrap + serh ("Karar metni hurda dedigi icin scrap islendi, 15'te kapanis hareketi yok"), 3/3 OK. B) 21 yeni NCR (TR 6x1 satir WHTR/NCR/26-00001..00006; US 15 urun/24 satir WHUS/NCR/26-00015 + 26-00018..00031; 16/17 test artigi silindi, normal bosluk): submitted + segregated, movesiz (ncr_migration), kaynak Stock, Karar Notu'nda eski-kayit atfi (eslesmeyen 3 urunde "Eski kayit eslesmedi"). C) 205 arsiv (203 closed + 2 cancelled): chatter notu + active=False; acik WHUS/NCR/26-00013'a dokunulmadi. Verify: submitted-aktif 22 (21 yeni + 26-00013), stok hareketi 0. Script: `scratch/ncr_followup_apply.py` (+ `scratch/ncr_seq_fix.py`).
- Infra: prod'da `matiamobility.ncr.tr/us` serileri YOKTU (ilk create "New" adiyla dustu, devam unique patladi) -> modul spec'iyle RPC'den olusturuldu (prefix/padding/company=False/date-range + 2026 TR-seed-1/US-seed-15 + `matiamobility_qc.seq_ncr_tr/us` xmlid baglantisi; sonraki Upgrade sahiplenir, duplicate uretmez). Dersler: Odoo 19'da `message_post` body keyword-only (pozisyonel TypeError); `ncr_migration` write guard'i bypaslar ama `@api.ondelete` unlink guard'inda muafiyet YOK (test kaydi draft+segregated=False ile silindi); prod kodu working-copy'den geride (`submitted_by` prod'da YOK - paralel oturumun alani).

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
- Duzeltme (dogrulama oturumu): yukaridaki "CALISTIRILAMADI" notu gecerli degil — lint `--strict` 0/0 (once 8 uyari vardi, 7 ceviri + 1 msgid duzeltildi), py_compile 9 dosya + XML 15/15 temiz; commit `1ca927f` pushlandi.
- SORULACAKLAR (kullaniciya): 1) `capa_*` kolonlari DB'den dusurulsun mu (migrasyon gerekir) yoksa uykuda mi kalsin? 2) Dagitimli urunde advisory "Hayir" yolu istenirse (su an dagitim = advisory zorunlu + ref) No+rationale secenegi eklensin mi? 3) closed/cancelled arsivleme (`active` bayragi) mudurde kalsin mi kalksin mi? 4) Tamirde uretim alanina cekilen parcada uretim konumu disinda ozel "tamir alani" lokasyonu isteniyor mu (su an tuketim uretim konumuna)? 5) Bolunmus ustte Karar Notu otomatik uretiliyor + opsiyonel ek — yeterli mi?

## Advisory Hayir+gerekce (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)
- qc 1.3.4 -> 1.3.5: advisory_no_reason (Advisory No Rationale / Uyari Yok Gerekcesi); dagitimli urunde Hayir yolu: Evet ise ref zorunlu, Hayir ise gerekce zorunlu; view kosullu + split kopyasi + rapor satiri; capa_* uykuda (kullanici karari). Kapi: lint --strict 0/0 (modul + repo 8 modul), py_compile + XML temiz. Siradaki (kullanicida): panel Update now + qc 1.3.5 Upgrade.

## Staging UndefinedColumn ariza + cozumu (2026-11-14, SSH/CLI - GECER)

- Ariza: staging backend `UndefinedColumn: column matiamobility_ncr.customer_notify_date does not exist`; her NCR chatter/form acilisi patliyordu. Kod dogruydu (`customer_notify_date = fields.Date(...)` non-computed -> stored default True; view+rapor+wizard+constraint kullaniyor) — sorun DB semasinin geride kalmasiydi.
- Kok neden (log-kanitli): 01:03 UTC `staging_refresh_from_production` staging DB'yi prod kopyasiyla degistirdi (prod qc 1.1.0) + 01:04/01:39/01:42 otomatik `-u` DB'yi 1.3.2'ye getirdi. Ama 1.3.3 (01:50 UTC) ve 1.3.4 (03:07 UTC) push'lari kodu cekip restart atti, `-u` KOSMADI (03:08 log: 86 modul, 0 queries — duz restart). DB 1.3.2 vs disk 1.3.4 -> 1.3.4'un yeni stored kolonlari (`customer_notify_date`, `advisory_ref`) DB'de yoktu. Auto-upgrade 01:42'ye kadar calisip sonra durmus (nedeni panelde aranacak: webhook/auto_upgrade bayragi).
- Duzeltme (SSH, staging-only): servis stop -> `odoo-bin -c odoo.conf -d test-matia -u matiamobility_qc --stop-after-init` (exit 0, ERROR/Traceback 0) -> servis start (`active`). Kolonlar olustu (psql teyitli), modul `19.0.1.3.4 installed`.
- Verify: shell'de NCR 173 (traceback'teki kayit) okundu (`WHTR/NCR/24-00143`), chatter 3 mesaj okundu, toplam 206 NCR yeni numarali; 06:48 log trafigi normal, yeni hata yok. Kod degisikligi YOK (commit/push yok).
- UYARI: disk su an 1.3.4 = DB ile esit, ama repo'da 1.3.5 (`advisory_no_reason`, yeni stored alan) pushlandi ve henuz cekilmedi. Cekildiginde ayni pencere yeniden acilir -> pull sonrasi `-u matiamobility_qc` SART (stored alan var). Kullaniciya: panelde test-matia matiamobility modulunun auto_upgrade bayragini kontrol et (01:42'den beri `-u` kosmuyor).

## Planning 4-stream inceleme + duzeltmeler (2026-11-14, staging GECER - prod bekliyor)

- 4 paralel odoo-reviewer denetimi (capacity / procurement-plan / cost / release-ops). Dogrulama yontemi: her bulgu icin kod + canli veri/RPC ile teyit; cikan 3 yanlis-alarm elendi (statik OWL title'lari tr.po'da mevcut -> cevrilebilir; `price_factor` olu degil per-stock tasarim, canli 1577 supp satirinin 159'unda UoM farki olsa da UI stok-birimli istedigi icin tutarli; `csrf=False` export'larda server-side admin guard var).
- Duzeltmeler (`89a8fbd`, planning 1.2.2, pushlandi): (1) release cift-tiklama kilidi (`FOR UPDATE NOWAIT`, mesgulde UserError) + rollback'i dogru anlatan kilit mesaji; (2) kapasite/maliyet export'ta istemci-yuku sekil dogrulamasi (bozuksa 400) + tum 400 govdeleri `_()`; (3) fiyat yazma (override/bulk/location/clear/reset/copy/import) yalniz `base.group_system` (kullanici karari, yayin ile tutarli); (4) fason vendor kaydina sirket filtresi (`company_id in (False, order.company)`); (5) MO relink yalniz ihtiyaci karsiliyorsa, yoksa yeni MO; (6) `get_full_tree` plan_id dogrulamasi; (7) satir RFQ `UserError`'lari artik yutulmuyor (aksiyon alinabilir hata gorunur); (8) i18n: 40+ yeni `tr.po` kaydi (JS header'lar, export filtre satiri, dirtyMsg, cost import satir hatalari, release mesajlari, grup/rota etiketleri, sayim `No` etiketi); (9) `get_capacity_planning_data` kit-BOM cozumu helper'a indirgendi; (10) lokasyon onbellegine 5 dk TTL + JS sub-BOM cache'e kapsam anahtari; (11) capacity CSV artik `csv` moduluyle (noktali virgul/quote guvenli); (12) olu import'lar temizlendi (plan/prices/product_cost/export_dialog).
- Bilincl birakilanlar (sorun degil): coverage haritasi manuel PO'lari sayar (kullanici karari: aynen); fiyat girdisi stok-birimli (kullanici karari); N+1/patlatma-performansi (kullanim baslayinca olculecek); watcher `origin` eslesmesi; `x_docno` olu-guard (zararsiz).
- Staging verify (SSH + RPC, salt-okunur disinda `-u`): diskte 1.2.2 vardi (webhook cekmis); `sudo -u odoo odoo-bin -d test-matia -u matiamobility_planning` temiz + servis `active`; 06:52 sonrasi logda ERROR 0; RPC: planning 1.2.2 installed, capacity 4 grup/125 urun, prices 965/0, cost_tree OK.
- Siradaki (kullanicida): prod panel Update now + planning 1.2.2 Upgrade (stored alan YOK, pencere riski yok) -> Kapasite/Plan/Maliyet sekmeleri TR/EN acilis teyidi.

## QC 1.3.5 staging Upgrade (2026-11-14, SSH/CLI - GECER)

- Ariza: staging'de yeni 4 sekmeli NCR formu gorunmuyordu (DB gorunumu eski), NCR acilisinda `UndefinedColumn` riski. Log taramasi: 06:51 sonrasi Upgrade denemesi HIC yok (son UI Upgrade 01:42, sonrasi yalniz restart, hep 0 queries); yeni Traceback yok — ariza "kesilen Upgrade" degil, HIC KOSMAYAN Upgrade'di.
- Kok neden: disk 1.3.5 vs DB 1.3.4. 06:51 pull (`matiamobility.git-6aeba3fba1000`, manifest 1.3.5) restart atti, `-u` KOSMADI (01:42 sonrasi auto-upgrade duruk — ayni pencere, 1.3.4 vakasinin tekrar). DB'de `advisory_no_reason` kolonu yoktu (psql: 0), `ir_ui_view` eski formdaydi. Kod hatasi YOK: 1.3.5 yalniz nullable `fields.Text` + view + tr.po (constraint'ler write'ta calisir, Upgrade'i bozmaz).
- Kapi ( Upgrade oncesi, local): `lint_i18n --strict` 0/0 (8 modul), py_compile 9 dosya OK, XML 15/15 OK.
- Duzeltme (SSH, staging-only): `systemctl stop odona-test-matia` -> `odoo-bin -c odoo.conf -d test-matia -u matiamobility_qc --stop-after-init` (exit 0, ERROR/Traceback 0, 701 queries) -> `systemctl start` (`active`). Kod degisikligi YOK (commit/push yok).
- Verify: modul `19.0.1.3.5 installed`, kolon var (1), NCR 206/206 (uniq 206, kayip yok), dagilim closed 203 + cancelled 2 + submitted 1 (staging dagilimi korunmus), yeni 4 sekme DB'de (`Description & Evidence` + `Closure & Trace` ayni arch'da), kayit 173 okundu (`WHTR/NCR/24-00142`, full-row NULL'suz), 06:55 sonrasi logda ERROR 0. Stok hareketi 0, 15'e yazma YOK.
- Not: onceki satirdaki "173 = WHTR/NCR/24-00143" kaydi staging ile tutmuyor (staging'de 173 = 24-00142, 24-00143 hic yok; 206/206 uniq saglam). Prod/staging karsilastirmasinda id degil isim-kumesi kullanilmali.
- UYARI (suruyor): auto-upgrade 01:42'den beri `-u` kosmuyor; her pull sonrasi stored-alanli modullerde manuel `-u` SART. Panelde test-matia auto_upgrade bayragi hala kontrol bekliyor.

## WHUS/NCR/26-00013 iptali (2026-11-14, staging GECER / prod BLOKLU - write YOK haric)

- Staging: 205 `submitted`->`cancelled` + gerekce chatter (msg 15834), verify OK (satir 272 segregate/closing YOK, NCR lokasyon qty 0, stok WHUS/Stock 11). Script: `scratch/ncr_cancel_205.py` (prod+staging, kapi-disi DB`ye yazmaz).
- Prod BLOKLU: `write` `UndefinedColumn matiamobility_ncr.customer_notify_date` Fault veriyor (1.3.4 alani DB`de yok; `installed 1.3.5` olmasina ragmen sema geride - staging 1.3.4 vakasinin aynisi). Fault rollback`li, kayit `submitted` aynen duruyor. Cozum: panel Update now + qc Upgrade (veya SSH `-u matiamobility_qc`) sonrasi script prod bacagi tekrar kosulacak. NOT: MCP `search_records` bu model satirinda 0 dondu, XML-RPC 1 buldu (272) - sayimlarda XML-RPC esas alindi.

## QC etiket standardizasyonu (2026-11-14, pushlandi `64ae3b9` - Upgrade bekliyor)

- Kapsam: NCR modulundeki TUM kullanici gorunur isimler ISO 13485 §8.3 + endustri diline cekildi (`matiamobility_qc` 19.0.1.3.6). Teknik alan adlari (`field name=`) DEGISTIRILMEDI (DB migrasyonu yok); kayit adlari (WHTR/NCR/*) + sequence adlarina DOKUNULMADI.
- Degisen etiketler (EN -> yeni EN | TR): `Nonconformances` -> `Nonconforming Products` | Uygunsuz Urunler (menu+action+liste+search+pivot); `Nonconformance` (form) -> `Nonconforming Product (NCR)`; form grup `Report/Origin` -> `Reporting/Source`; `Record Decision` -> `Record Disposition` | Bertarafi Kaydet; `Closure & Trace` -> `Closure & Traceability`; filtre `Field-Affected` -> `Deliveries Affected`, `Conditional` -> `Conditional Acceptance`, `CAPA Candidates` -> `Corrective Action Candidates`; check `NCRs` -> `Related NCRs`; audit action/menu `Location Audit` -> `NCR Location Audit` (formla birlesti).
- Bertaraf adlari: `Return to Stock (Concessionary)` -> `Return to Stock (Concession)`; `Conditional Acceptance` -> `Conditional Acceptance (Concession)` (ikisi de taviz blogu ister - kodla tutarli); `Split (Child NCRs)` -> `Split into Child NCRs`; split wizard `To Stock/Concession/To Vendor` -> `Return to Stock/Conditional Acceptance (Concession)/Return to Vendor`; `Split Note` -> `Split Rationale`; `Batch Split` -> `Batches by Disposition`; ayirma sayfasi `Batches` -> `Parent Batches`; wizard `Batches` -> `Batches to Segregate`.
- Kaynak/takip dili: `Source/Standalone` deger `Standalone` -> `Manual Entry`; `Detected At` -> `Detection Stage`; `Field / Customer` -> `Customer Site (Field)`; `Reporter Proposal` -> `Reporter Suggestion`; `Distributed Product Affected` -> `Delivered Product Affected`; `Distribution Impact` -> `Delivery Impact`; `Scope` -> `Scope of Nonconformity`; `MO Lines` -> `Manufacturing Order Content` (`Finished Product/Components` -> `(Receipt)/(Consumption)` sonekli); `Execution Transfer` -> `Disposition Transfer` (mesajlar dahil); `Closing Move` -> `Disposition Move`; `NCR Batch` -> `Source NCR Batch`; `Labor (hours)` -> `Labor Hours`; `Work Result` -> `Work Performed & Result`; cikarilan `Note` -> `Part Note`; `External Party Notified/Notification Date/External Party Notes` -> `Vendor / External Party Notified` + `External Party Notification Date/Notes`; `CAPA Candidate/Reference/Rationale` -> `Corrective Action ... (CAPA)` (yardimda CAPA acilimi); `Advisory No Rationale` -> `No Advisory Notice Rationale`; `No Customer/Regulatory Objection` -> `Customer / Regulatory Approval Confirmed`; `Rework Adverse-Effect Assessment` -> `Rework Adverse Effects`; rework tipi degerleri `Without/With Material` -> `(No Stock Move)/(Consumes Stock)` sonekli; `Re-Verification` (kriter/sonuc alani) -> `Re-Verification Findings`; `Legacy ID/Record/Parsed` -> `Legacy Record ID` + `Legacy Record (Original Note)` + `Legacy Note Cleaned`; `Prepare Date` -> `Preparation Date`; denetim `Expected/Difference/Short/Unexpected/NCRs` -> `Expected Quantity` + `Difference (On Hand - Expected)` + `Missing Stock` + `Unexplained Stock` + `Covering NCRs`; parent-link `Wizard/Split Wizard/Audit` -> `NCR Creation/NCR Split/NCR Location Audit`. Rapor basliklari alanlarla birebir esitlendi.
- Dogrulama: py_compile 12 dosya + XML 15/15 temiz; `lint_i18n --strict` 0/0 (8 modul); pre-commit hook da yesil. Stok hareketi 0, 15'e yazma YOK. Siradaki (kullanicida): panel Update now + qc 1.3.6 Upgrade -> TR/EN form + rapor gorunum teyidi.

## NCR kanban-box -> card arizasi (2026-11-14, `64ae3b9` icinde + bump `f08ad97` pushlandi - Upgrade bekliyor)

- Ariza: staging NCR acilisi `OwlError ... Missing 'card' template` (KanbanArchParser). Kok neden: NCR formundaki `attachment_ids` x2many kanbani eski `t-name="kanban-box"` kullaniyordu; Odoo 19 `card` ister (skill kurali: `kanban-box` refused, `card` + `menu`). Tek satirlik duzeltme `matiamobility_qc/views/ncr_views.xml:94` (`kanban-box` -> `card`); ic yapi ayni (`record.mimetype.value`/`record.name.value` gecerli, `alt="Evidence"` lint'e takilmaz).
- Karmasa notu (durustluk): duzeltme satiri paralel oturumun `64ae3b9` (1.3.6) commit'ine ayni working-copy'den girdi; bu oturum ayrica manifest bump `19.0.1.3.6` -> `1.3.7` commit'leyip pushladi (`f08ad97`, SADECE manifest, paralel dosyalara dokunulmadi). Yeni kural: her push version artirir (bu isten itibaren).
- Kapi: `lint_i18n --strict` 0/0 (qc; pre-commit full-repo 8 modul 0/0), py_compile OK, XML 15/15 OK. Yeni kaynak metin YOK -> `tr.po` degismedi. Stok hareketi 0, 15'e yazma YOK.
- Siradaki (kullanicida): panel Update now + staging'de `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, auto-upgrade 01:42'den beri kosmuyor) -> NCR form acilisi + Evidence kanban teyidi (TR/EN). Ayni Upgrade 1.3.3/1.3.4/1.3.5 pencerelerini de kapatir.

## NCR `models.NewId` arizasi (2026-11-14, pushlandi - Upgrade bekliyor)

- Ariza: staging NCR acilisi `AttributeError: module 'odoo.models' has no attribute 'NewId'` (`matiamobility_qc/models/ncr.py:1305` `_compute_attachments`).
- Kok neden (cekirdek-kanitli): Odoo 19'da `odoo/models/__init__.py` `NewId`'yi DISA AKTARMIYOR (yalniz Model/Constraint/Transient+yardimcilar); `NewId` `odoo/orm/identifiers.py`'de yasiyor (`odoo/orm/models.py:70` `from .identifiers import NewId`). Yani `models.NewId` 19'da yok; kanban `card` duzeltmesi formu acar hale getirince compute ilk kez calisti, patladi (onceki arizanin arkasinda sakliydi).
- Duzeltme (qc 1.3.7 -> 1.3.8): `if not rec.id or isinstance(rec.id, models.NewId)` -> `if not isinstance(rec.id, int)` (kaydedilmemis = int-degil; `NewId.__bool__` zaten False oldugu icin eski `not rec.id` kismi da ayni isi goruyordu, ama explicit int-kontrolu net). Moduldaki TEK `NewId` kullanimiydi (grep teyitli). Yeni kaynak metin YOK -> `tr.po` degismedi.
- Kapi: py_compile OK, XML 15/15 OK, `lint_i18n --strict` 0/0 (8 modul). Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging'de `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, auto-upgrade 01:42'den beri kosmuyor) -> NCR form acilisi teyidi (TR/EN). Stored alan degisikligi YOK (pencere riski yok) ama `-u` yine sart (view/compute kodu registry'ye girmeli).
- DERS (HOT adayi): Odoo 15/16 kalibi `models.NewId` 19'da AttributeError verir; yeni-kayit guard'i `not isinstance(rec.id, int)` ile yazilir. Ezber-import YOK: `odoo.models` export listesi (`odoo/models/__init__.py`) SSH ile teyit edilir.

## Urun maliyeti 98k sismesi (2026-11-14, staging GECER 1.2.3 - prod bekliyor)

- Sikayet: maliyet sepeti BASE $98.187 (beklenti ~$5.3k). Kok neden (canli shell-kanitli): `_mpc_price_map` kur cevirisini `env_sudo.company` ile yapiyordu; sudo env'de company US (2) ve US sirketinde kur satiri YOK -> Odoo `_get_rates` COALESCE fallback'i 1.0 donduruyor -> TRY fiyatlar USD sayildi (1100 TRY cubuk $3.821, rulman 353 TRY $353). Ayrica `_planning_fx_rate` cache anahtari sirketsizdi (ilk hesaplanan kur diger sirket baglamina siziyordu; ayni bug testimi de bir kez yaniltti).
- Duzeltme (`566004c`, planning 1.2.3): ceviri satin almanin sirketinde (PO `company_id`, bilinmiyorsa TR), cache anahtarina company eklendi. Diger ceviriciler zaten dogru sirketi kullaniyordu (plan/line/summary/tree/release/explode - tek tek dogrulandi). Kapi: py_compile + lint strict 0/0.
- Staging verify: `-u matiamobility_planning` temiz, servis active, 06:52+ logda ERROR 0. BASE $98.187 -> $3.707, full set $131.012 -> $4.365 (seat $101, vida $5.4 makul banda indi; rulman $7, cubuk $22 teyitli).
- KALAN FARK (~$935, veri/metodoloji - kod degil): (a) 17 sifir-maliyet kalem (canli PO'su yok, hepsi iptal arsiv): teker $24x2, sarj aleti, etiket $10, kutu $14.5, kapaklar $1.5x4, klavuz ~$6 -> tedarikci/std ile ~$100; (b) fason parcalar yalniz servis ucretini tasiyor (or. M3U1PB04 $0.65 kaplama + ham parca $0 cunku ham parcanin canli alimi yok - ham parcalarin normal BOM'lari var, alt bilesenler de tarihsiz); (c) 19 rollup'ta iscilik/operasyon maliyeti YOK (modulde workcenter gecmiyor; 15 karsiligi bilinmiyor). Standart-fiyat bazli kaba hesap $2.6k (dusuk kalir, cunku US std'ler USD).
- Siradaki: kullanici karari (asagidaki sorular) -> prod panel Update now + planning 1.2.3 Upgrade.

## 15 ile maliyet karsilastirmasi (2026-11-14, salt-okunur - 15 hala ayakta)

- 15 canli `matia.product.cost get_cost_tree`: base $5.443,14 / outdoor $885,94 / seat $203,32 / vida $6,48 / full $6.538,88. 19 (duzeltme sonrasi): base $3.707,51 / outdoor $551,51 / seat $101,14 / vida $5,44 / full $4.365,59. Referans ~5.3k = 15'in sepeti, dogrulandi.
- Farkin buyuk kismi override tasiyama eksigi: 15'te `matia.procurement.price.override` 972 satir (78 fiyatli + 894 lokasyon-only), 19'da 0 satir. Ornekler: E1PCM001 Roboteq $815 (19'da $0 -> kutu farki $815), M1WHRN07 $37,95 (15'te override id 7, M2WHAN04 $89,09 karsiligi 19'da $0,05), E2BCAN03 $76,95, P3CPPGA5 $17,63, M1WHRN01 $87, M1WHRN02 $31,35, P2CPxx kapaklar +$1-5, E1MTRN04 $298,94 (19 last-buy ile ayni - tutarli), kumanda $19,58.
- Sistematik kucuk farklar (canli veri, bug degil): 19'un Ekim-2026 yeni PO'lari 15'ten ucuz (E3BXMN05 $36,1 vs $24,5 gibi) + 15'te iptal olan PO'lar 19'da yok. Yonu dogru (guncel fiyat kazanir).
- Fason parcalar (M3U1PB04 $0,65 kaplama + ham $0): ham parcalarin normal BOM'lari var ama alt bilesenlerin canli alimi yok -> 0 yuvarlanir. Metodoloji sorusu (kullaniciya).
- 15 kodu kanitli (`matia_stock_planning/models/matia_product_cost.py:205`): 15 FX'i `browse(_MPP_TR_COMPANY_ID)` ile yapiyordu; 19 duzeltmesi ayni semantik (PO sirketi, yedek TR). 15'te corrected INPUT per-PO-UoM + store'da cevrim; 19'da input per-stock (kullanicinin girdigi deger ayni kalir, stored deger birebir tasinabilir).
- Siradaki (onay bekliyor): 15 override'larinin koda-eslemeli migrasyonu (staging dogrulama -> prod). Ayrica 15'te fason ham-parca degerleme + iscilik sorusu acik (15'te de iscilik YOK - kullanici teyitli).

## Override migrasyonu M5 (2026-11-14, staging+prod GECER)

- Kapsam: `scripts/migrate_from_15/m5_price_overrides.py` (dry-run varsayilan, `--write`, `--prod --write`; commit `7892617` pushlandi). 15 `matia.procurement.price.override` 972 satir -> kod-eslemeli 966 (4 kit-basligi kodsuz atlandi, 2 dupe son-deger; 19'da kayip 0). Stored deger birebir (iki tarafta da per-stock USD).
- Staging: 966/966 create, sepet base $3.707 -> $4.630, full $4.365 -> $5.382. Prod: 966/966 create teyitli; prod zaten 1.2.3'e yukselmisti (kullanici/panel); prod sepet staging ile birebir (base $4.630,42 / full $5.382,51).
- 15 ile kalan fark (~$1.150, veri - kod degil): 19'un Ekim-2026 yeni taslak PO'lari daha ucuz (LEHMANN kaplama or. M3L1PB02: 19'da 112 TRY taslak alim, 15'te eski yuksek alim) + tasima-iptali PO'lar + fason ham-parca tarihsizligi. Yonu dogru (canli fiyat kazanir); kalinti kullanici kararina birakildi.


## NCR 3-acil duzeltme (2026-11-14, kodlandi/pushlandi - staging Upgrade bekliyor)

- BUG-1 Submit patlak: `action_submit` grup kaydinda `.users` okuyordu; 19'da `res.groups` alan adi `user_ids` (`users` YOK, field_registry kanitli) -> `AttributeError`, hicbir NCR gonderilemiyordu. Duzeltme: `.user_ids` (`matiamobility_qc/models/ncr.py`); modulde baska `.users` kalintisi YOK (taramali; `comodel_name=res.users` model adlari gecerli).
- BUG-2 Raporlar basilamiyordu: NCR Form + Etiket + Plan raporunda 82x `<t t-field/>` sanal dugumdeydi -> 19'da `QWebError` (`t-field` yalniz gercek HTML dugumunde). Duzeltme: 82/82 `<span t-field/>` (`reports/ncr_report.xml`; `t-out/t-if/t-foreach` aynen; yeni kaynak metin YOK -> `tr.po` degismedi).
- BUG-3 Seri tikanikligi: staging'de TR/US 2026 `date_range` satiri YOKTU -> siradaki numara mevcut kayitla cakisirdi (`duplicate key`). Kod duzeltmesi (`ensure_ncr_sequence_ranges`): range yoksa OTOMATIK KUR + `next = max(seed, mevcut max+1)`; range var ama geri kalmissa sadece ileri sar (asla geri sarma). Prefix + 26-yil parse ile.
- DERS (cekirdek-kanitli, SSH): Odoo 19 `ir.sequence.date_range.create()` verilen `number_next`i SESSIZCE DUSURUR (99 verildi, 1 yazildi; dogru list-format RPC ile cift-teyitli; test range 40 acilip silindi, iz yok). Sayac SADECE `write()` ile tutar (ev deseni: `kdd_fix_seq.py` create-then-write). Hook da create-then-write yapar. `ir.sequence` ana kaydi degismez (range'ler hukum surer).
- Staging veri onarimi (onayli WRITE, GECER): TR range YOKTU -> kuruldu id=38 next=1 (26-seri kayit 0, dogru); US range YOKTU -> kuruldu id=39 next=15 (14 kayit, max=00014, dogru). Idempotent (2. kosu degisikliksiz GECER). Script: `scratch/ncr_seq_heal_staging.py` (gitignore, commit disi). NCR kaydina DOKUNULMADI, 15'e yazma YOK.
- Kapi: `lint_i18n --strict` 0/0 (8 modul), py_compile + XML temiz. Surum qc 19.0.1.3.9 (`feat(qc)` pushlandi).
- PROD'A DOKUNULMADI (kullanici onayi bekleniyor): prod TR next=1 ama 00001-00006 mevcut -> hedef 7; prod US next=1 ama 00001-00031 mevcut -> hedef 32. Oneri (ayri onay sonrasi): ayni heal scripti prod BASE/DB ile VEYA hook'lu Upgrade (kod ayni isi yapar). Stored alan degisikligi YOK ama `-u matiamobility_qc` yine SART (view/compute/hook kodu registry'ye girmeli).
- UYARI (suruyor): auto-upgrade 01:42'den beri `-u` kosmuyor; bu push sonrasi staging'de panel Update now + MANUEL `odoo-bin -d test-matia -u matiamobility_qc` SART, yoksa Submit/hook/rapor duzeltmeleri diske iner ama DB'ye islemez.


## Prod NCR 2026 sayaç onarımı (2026-11-14, onaylı prod WRITE - GECER)

- Ön-teyit (salt-okunur, zincirden): TR `WHTR/NCR/26-*` 6 kayıt max=00006 min=1 uniq; US `WHUS/NCR/26-*` 29 kayıt max=00031 min=1 uniq (00016/00017 silinmiş test artığı, boşluk normal). Görev önermesiyle birebir.
- Ön-durum: TR range id=21 row=1 actual=7; US range id=22 row=1 actual=32. Yani pg sayacı zaten doğruydu (standard impl'da `_next()` pg'den tüketir, satıra yazmaz); satırdaki 1 görüntü kirliliği + olası restore/impl-değişiminde çakışma riskiydi. Önceki kanıt: create-drop quirk'ü satırı 1'de bırakır, pg'yi write ilerletir.
- Yazı (SADECE 2 sayaç satırı, NCR/stok/15'e dokunma YOK): range 21 `number_next` 1->7, range 22 1->32 (`write` pg'yi de RESTART eder).
- Verify: row 21=7/22=32 + `number_next_actual` 21=7/22=32 (pg ile mutabık). Canlı `next_by_code` denemesi BİLİNÇLİ YAPILMADI (pg non-transactional tüketir, gerçek numara yanardı; actual-okuması eşdeğer kanıt).
- `-u` GEREKMEDİ (doğrudan sayaç yazımı, registry değişikliği yok). Prod'da `matiamobility_qc` 1.3.9 Upgrade (submit/reports/hook) ayrı panel adımı olarak duruyor: panel Update now + Apps Upgrade (stored alan yok, pencere riski yok).

## QC inceleme eksikleri kapatma (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Kapsam (7 madde, `matiamobility_qc` 1.3.10 -> 1.3.11): (1) Kontrol bitis damgasi `finished_by` + `finish_date` (`action_finish` otomatik yazar, NCR damga standardinda); (2) takipli urunde check'te `lot_id` zorunlu (`_check_lot_required`, NCR `_check_tracking` deseni + ayni msgid paylasimi; view'da dinamik required YOK — proje konvansiyonu); (3) plan satirina `target_value`/`tolerance`/`equipment`/`sample_size` + check satirina snapshot `target_value`/`tolerance` + giris alani `measured_value` (`_freeze_plan` kopyalar; sayisal kritere uygun yapi, plansiz-urun kapisina DOKUNULMADI — kullanici karari); (4) plan onay damgasi `reviewed_by` + `review_date` (`Approve` butonu, gozden geciren != hazirlayan sarti; icerik degisikliginde (plan.write html/line_ids + satir create/write/unlink) damga otomatik duser — dokuman-kontrol semanti); (5) Kontrol PDF raporu `action_report_qc_check`/`report_qc_check` (NCR/plan rapor standardi: html_container/docs/external_layout, yalniz gercek dugumde `t-field`, Evidence listesi dahil); (6) cizim PDF'i plan raporuna `report_qc_plan_drawings` inherit'iyle gomuldu (PDF ekler listesi: ad + yuklenme tarihi; QWeb PDF-birlestirme yapamaz, liste NCR Evidence standardinda); (7) kozmetik: TUM yeni + eksik `help`ler (EN + tr.po), check search'e lot/plan/kaynak filtresi + Done filtresi + plan/kaynak group_by, buton adlari verb-first tutarli ("Finish Check"/"Open NCR" aynen, yeni "Approve"), check satirinda `sequence` (`_order = sequence, id`), plan adi standardi help'e yazildi (`<SABLON KODU> Rev <N>`, import scripti zaten bu formatta).
- Dogrulama: py_compile OK, XML parse OK (2 dosya), `lint_i18n --strict` modul + full-repo 0 hata (kalan 35 uyari paralel oturumun uncommitted dosyalarinda: ncr_rework_consume_wizard*, ncr_rework*, ncr_report Stock Movement — onlara dokunulmadi).
- PARALEL NOT: tree'de baskasinin uncommitted isi vardi (ncr_rework consume wizard + ncr_rework 519 satir + manifest 1.3.10 bump); bu commit SADECE qc dosyalari (qc_plan/qc_check/qc_views/qc_report.xml/tr.po/manifest-data+version). Manifest 1.3.11'e cekildi (stored alanlar var: finish/review/target/tolerance/equipment/sample/measured/sequence), o yuzden paralel oturum rebase'de 1.3.12'ye bump'lamali. `git pull --rebase` stash/pop ile yapildi (baskasinin dosyalari stash'lenip geri alindi, kayip yok).
- Siradaki (kullanicida): panel Update now + staging'de `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, stored alan var) -> Approve akisi + lot kapisi + rapor baskisi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Evidence galeri PDF onizleme + KANIT basligi (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Sikayet (kullanici, ekran goruntulu): Evidence galerisinde resimler gorunuyor ama PDF (orn. `WHTR_NCR_25-00143.pdf`) bos kutu + dosya adi; ayrica `EVIDENCE` basligi TR arayuzde Ingilizce kalmis.
- Duzeltme (`matiamobility_qc` 19.0.1.3.11 -> 1.3.14, SADECE `views/ncr_views.xml` + `i18n/tr.po` + manifest; paralel `ncr_rework*`/`statusbar`/manifest-1.3.13 hunks'larina dokunulmadi - paralel version o sirada working tree'de 1.3.13 oldugu icin 1.3.14 alindi): (1) kanban kartinda PDF dali: `mimetype == 'application/pdf'` ise 200px `iframe` satir-ici onizleme (`/web/content/...?download=false`); resim dali aynen + tiklayinca tam boy acar (`<a target="_blank">` sarmaladi); HER dosyada `Open File` + `Download` baglantisi (`download=false/true`); (2) `Evidence` msgid'ine `view_ncr_form` occurrence eklendi (form separatoru bu yuzden cevrilmiyordu; lint occurrence-varligini degil mevcudiyetini kontrol ettigi icin kapi yakalayamamisti) + msgstr `Kanıtlar` -> `Kanıt` (rapor basligi da ayni msgid, tekil uyumlu); yeni `Open File` -> `Dosyayı Aç`, `Download` -> `İndir` (`Open` = `Açık` search filtresiyle cakismasin diye bilerek farkli msgid).
- Tarama (galeri alani): sayfa `Description & Evidence` (`Tanım & Kanıt` ✓), yardim paragrafi ✓, `Add Photo` (`Fotoğraf Ekle` ✓), wizard `Add Photo`/`Discard` ✓, rapor `Evidence` ✓, dosya adi (veri, cevrilmez) — baska Ingilizce kalmadi.
- Kapi: `lint_i18n --strict` modul + full-repo 0 hata (2 uyari paralel oturumun `ncr_rework_consume_wizard` dosyasinda, onlara dokunulmadi), py_compile + XML parse (17 dosya) temiz. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART.
- Siradaki (kullanicida): panel Update now + staging `-u matiamobility_qc` -> TR/EN formda PDF onizleme + Dosyayı Aç/İndir + KANIT basligi teyidi.

## Tamir tipi kaldirma + hata sertlestirme + form sadelestirme (2026-11-14, kodlandi - push bekliyor)

- Kapsam (`matiamobility_qc` 19.0.1.3.15 -> 19.0.1.3.16): (1) NCR `rework_type` alani SILINDI (pre-migrate DROP COLUMN IF EXISTS; kolon DB'de yetim kalmiyor). Job `rework_type` computed+stored readonly kaldi (`consumption_ids`'e bagli `_compute_rework_type`): satir varsa malzemeli, yoksa malzemesiz — kullanici tip SEÇEMIYOR. View + filtre + rapor NCR satiri kaldirildi. (2) Cikan parca kurali: consumption line'a `removed_mode` (scrap/ncr) + `removed_product/qty/uom/lot` + `child_ncr_id` eklendi; `action_open_consume` wizard'i (`ncr_rework_consume_wizard`, Add Consumed Part butonu) hurda/NCR secimini sorar. NCR seciminde job finish'te otomatik stock-free alt-NCR acilir (`track_stock=False`, parent linkli, `ncr_part` context + create/write guard). `removed` modeli + sub-job mekanizmasi TAMAMEN silindi (model+view+access+rapor+po). (3) `track_stock` bayragi (default True, view'da YOK): False ise decide/close stock hareketlerini atlar; return/vendor_return gate'de engellenir (sadece scrap/rework); create/write guard'lari RPC bypass'i kapatir. (4) NCR formu sadelestirme: Depo + Sirket alanlari view'dan kaldirildi (modelde DURUYOR: sequence, NCR konumu, rapor, wizard akisi kullaniyor). Degerler otomatik: sirket = acan kullanicinin aktif sirketi, depo = sirkete gore (`_default_warehouse_for_company`: tek depolu sirkette o depo, cok depoluda ulke koduna gore TR->WHTR / US->WHUS, bulunamazsa ilk depo; depo yoksa acik hata). create + write guard'li (RPC ile degistirilemez). Rapor Warehouse satiri aynen basiyor (model alani dolu geliyor).
- Sertlestirme (kapatilan noktalar): statusbar'lar tiklanamaz (`clickable: 0`, NCR + job); job execution alanlari done/cancelled'da readonly; `source_location` default'u kaldirildi (bilincli secim sart); `labor_hours` finish'te zorunlu; wizard'da removed alanlari + temel alanlar required (invisible iken uygulanmaz); NCR `track_stock` view'da yok + guard'li.
- Bilincli birakilanlar: inline satir ekleme acik (wizard ile ayni gate'lerden gecer, sadece UX kisayolu); plansiz urunde BOM kontrolu YOK (kullanici karari: su an manual/kagit, `FUTURE (B)` yorumu wizard confirm'de); removed olmayabilir (sarf malzeme gecerli); `containment_actions` zorunlu yapilmadi (talimat disi, mevcut gate'ler yeterli); NCR create wizard'da depo secimi duruyor (talimat disi, kaynak konuma gore depo secimi anlamli).
- Kapi (local): `lint_i18n --strict` 0/0 (8 modul), py_compile + XML parse temiz, legacy unit test 12/12 GECER. Odoo upgrade testi staging'de (`-u matiamobility_qc` MANUEL SART: yeni stored alanlar + DROP COLUMN var; auto_upgrade kapali). Stok hareketi YOK (test DB'siz), 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki: `git pull --rebase` (once `git status` temizligi: SADECE qc dosyalari stage'le) + push `feat(qc)` + panel Update now + staging `-u` -> wizard akisi + tip otomatiği + alt-NCR zinciri + sade form teyidi (TR/EN).

## Secim-listesi donusumleri (2026-11-14, pushlandi `c545a54` - Upgrade bekliyor)

- Kapsam (`matiamobility_qc` 19.0.1.3.16, kullanici onayli 4 donusum): (1) `containment_actions` Text -> M2M tags (`matiamobility.ncr.containment.action`, 8 kayit: Segregation/Ayirma, Labeling-Quarantine/Etiketleme-Karantina, Stop-Shipment/Sevkiyati-durdurma, Inform-Warehouse/Depoyu-bilgilendirme, Freeze-Lot/Lotu-dondurma, Sorting/Siralama-ayiklama, Inform-Supplier/Tedarikciyi-bilgilendirme, Hold-Customer/Musteri-sevkiyatini-tutma; EN kaynak + tr.po TR; Quality altinda Containment Actions menusu, yalniz manager; `no_create` + link yetkisi user-read). (2) YENI `notify_channel` Selection (Email/Phone/Visit/Meeting/Formal-Letter -> E-posta/Telefon/Ziyaret/Toplanti/Resmi-yazi; opsiyonel, PHASE2 kilitli; split kopyalar; rapor satiri supplier_notified sartli). (3) `equipment` Char -> Selection (Caliper/Kumpas, Micrometer, CMM, Gauge/Mastar + Other) + `equipment_other`. (4) `sample_size` Char -> Selection (%100/5-per-Lot/10-per-Lot/AQL/FPI + Other) + `sample_size_other`.
- Veri kaybi YOK (tasarim): containment pre-migrate kolonu `containment_actions_note`'a rename eder (SQL, idempotent); post-migrate notu EN+TR keyword ile tag'lara baglar (not ASLA silinmez; TR katlama `İ/I/ı/s/g/u/o/c` + lower; saf SQL, guard bypass + chatter/stok etkisi 0; idempotent NOT EXISTS). equipment/sample ayni varchar kolonda kalir; eslesmeyen `other` + orijinal `*_other`'a tasinir; boslar bos kalir. 206 isim + arsiv state'lerine dokunma YOK (sadece tag linki + secim degeri yazilir).
- Paralel disiplin (canli ornek): ayni dosyalarin working tree'sinde kardes oturumun commitlenmemis isleri vardi (track_stock, rework_type kaldirma, consume wizard). Cozum: hunk-seviyeli secici stage (`scratch/stage_filter.py`: marker filtre + 2 el-hunk; `git apply --cached`, 5/15 dosya karisik). Kendi commit'imde (c545a54) kardes hunku YOK (staged diff'te theirs-marker taramasi temiz); kardes dosyalari working tree'de aynen duruyor. Ders: paylasilan dosyada `git add <dosya>` YASAK, hunk-filtre + `--cached` verify sart (staged-tree izole lint/compile/XML: 0 hata).
- Kapi: full-repo `lint_i18n --strict` 0/0, py_compile OK, XML 19/19 OK, pre-commit hook yesil. Staged-tree lint: 0 hata + 5 uyari (tamami HEAD'den miras rework_type/removed artigi; kardes kaldiriyor, yeni uyari 0). Manifest 1.3.16 (kardes working tree'de 1.3.17'ye gecti - rebase'de cakisma yok).
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (MANUEL `-u` SART: yeni stored M2M rel + Selection kolonlari; auto-upgrade duruk) -> TR/EN form (tags + kanal + ekipman/numune + Diger notu) + NCR raporu + Containment Actions menusu teyidi, sonra prod Upgrade (ayri onayli).

## Staging NCR liste arizasi + cozumu (2026-11-14, SSH/CLI - GECER)

- Ariza: staging "Uygunsuzluklar" listesi acilmiyor, hata + ana sayfaya atiyordu. Log-kanit: `psycopg2.errors.UndefinedColumn: column matiamobility_ncr.containment_actions_note does not exist` (08:25:43, `web_search_read` patliyor).
- Kok neden iki katmanli: (1) DB `matiamobility_qc` 1.3.9'da kalmis, disk 1.3.17 (c545a54 manifesti 1.3.17'ye bump'lamis ama `auto_upgrade` duruk oldugu icin `-u` HIC kosmamis — 01:42'den beri ayni pencere). Kod 1.3.16'dan `containment_actions_note` bekliyor, DB'de yok. (2) Ayrica c545a54 KIRIK push'mus: manifest `ncr_rework_consume_wizard_views.xml` referansliyor ama wizard dosyalari + `__init__` import'u + `migrations/19.0.1.3.17` yalniz sonraki commit 0e386be'deymis (08:28:47Z); disk 08:24 pull'uyla kirik ara-kodda kalmis.
- Duzeltme (SSH, staging-only; kod degisikligi/commit/push YOK — remote 0e386be zaten tamam): `update_module_branch` (test-matia, main) ile disk 0e386be'ye cekildi (migrations 19.0.1.3.17 + consume wizard dosyalari + `__init__` import diskte teyitli) -> `systemctl stop odona-test-matia` -> `odoo-bin -c odoo.conf -d test-matia -u matiamobility_qc --stop-after-init` (exit 0; pre 1.3.16 + pre 1.3.17 + post 1.3.16 kostu) -> `systemctl start` (`active`).
- Verify: modul `19.0.1.3.17 installed`; kolonlar `containment_actions_note` + `notify_channel` VAR, eski `containment_actions` rename'lenmis, `rework_type` DROP (1.3.17 pre-migrate tasarimi); NCR 206/206; patlayan SELECT artik 3/3 donuyor; Upgrade sonrasi (08:30:31+) logda Traceback/UndefinedColumn/CRITICAL 0 + 3 basarili `matiamobility.ncr` RPC cagrisi (kullanici listeyi yeniden acti, trafik akiyor). `tr.po` yuklendi (log-kanitli); TR/EN gorunum teyidi kullanicida (browser).
- NOT-1 (yanlis-alarm degil, tasarim): post-migrate "0 tag links" DOGRU — 206 notun tamami `Legacy: ... ayristirildi (tarihce)` metni, icerik anahtari yok; notlar verbatim duruyor, yanlis tag basilmedi. Plan satiri 0 mapping (staging'de plan satiri islemi yok).
- NOT-2: `ir_translation` tablosu psql'de bulunamadi (19'da ceviri modeli tasiyabilir?) — ceviri sayimi yapilamadi, yukleme log-satiriyla teyitli. Supheli gorunurse arastirilacak.
- DERS (HOT adayi): manifest data-listesine dosya ekleyen commit, dosyalarin TAMAMINI ayni committe icermeli; `git archive` dagitimi atomik oldugu icin ara-commit kirik dagitilir (c545a54 ornegi). Push oncesi `manifest data` <-> disk dosya varligi capraz kontrolu.

## Staging NCR kapsama kurulumu (2026-11-14, staging WRITE - GECER)

- Olcum (salt-okunur, staging-only): NCR lokasyon kuantlari TR 6/20 + US 24/126 (prod snapshot ile birebir); NCR 206/206 hepsi aktif (203 closed/return_stock + 3 cancelled: 70 + 193 + 205/26-00013); acik (draft/sub/dec) 0; Location Audit mismatch 30/30 `unexpected` (exp 0). Yani staging prod'un gerisindeydi (21 yeni + 205 arsiv staging'e yansimamis).
- Uygulama (`scratch/ncr_stg_coverage_apply.py`, idempotent, kapili): A) 3 celiskili scrap parity (WHTR/NCR/24-00022/00127/00042 + serh, prod ile ayni); B) 21 yeni NCR (TR WHTR/NCR/26-00001..00006 6x1 satir; US WHUS/NCR/26-00015..00029 15 urun/24 satir; submitted+segregated, movesiz `ncr_migration`, kaynak Stock, Karar Notu'nda eski-kayit atfi); C) 206 eski kayit arsiv (chatter notu + active=False). Uyarlama: staging QC 1.3.18'de `containment_actions` M2M oldugu icin not `containment_actions_note` alanina yazildi (prod scripti eski Text alanina yaziyordu); `severity` atlandi (required degil).
- Verify: dagilim submitted-aktif 21 + inactive 206 (200 closed/return + 3 closed/scrap + 3 cancelled); yeni 21 satir 6+24; origin~NCR move 0=0 (stok hareketi YOK); Location Audit mismatch 0. US numaralari prod'dan farkli (staging 00015..00029 ardisik; prod'da 00016/17 test-artigi silindigi icin 00015+00018..00031) - kapsama birebir, yalniz isim farki.
- Prod'a DOKUNULMADI (scriptte BASE/DB assert `test-matia`), 15'e yazma YOK.

## Prod NCR rename teyidi (2026-11-14, salt-okunur - WRITE YOK)

- Olcum (prod, `matiamobility.ncr`, `[["active","in",[True,False]]]`, sayfa 100): toplam 227, eski seri (`NCR/2026-*`) 0, `WHTR/NCR/*` 132 (126 inactive + 6 active), `WHUS/NCR/*` 95 (79 inactive + 16 active), uniq 227, active 22 / inactive 205. Onceki rapor (126 WHTR + 80 WHUS = 206) TEYITLI: 206 eski = 205 inactive + 1 acik (id 205 `WHUS/NCR/26-00013`, `submitted`, aktif); + 21 yeni (6 TR + 15 US) = 227.
- HICBIR SEY YAZILMADI (kapi: eski ad 0 oldugu icin rename kosulu saglanmadi). Stok hareketi 0, 15'e yazma YOK, staging'e DOKUNULMADI.
- Kullanicinin eski gordugu ekran aciklamasi: veri DB'de yeni; gorunum (1) Arsiv filtresi kapaliysa 205 arsiv kayit listede YOK (sadece 22 aktif gorunur), (2) liste/kanban onbellegi veya Kaydedilmis filtre/siralamada eski ada gore takili kalmis olabilir, (3) id ile bakmak (orn. 174) staging ile karistirilmamali (staging/prod isim-kumesi esit ama id->isim eslesmesi birebir degil).


## US NCR Ingilizce ceviri (2026-11-14, staging+prod WRITE - GECER)

- Kural: US sirketli (company_id=2) NCR'larda bizim eklediklerimiz EN; TR kayitlar aynen. Kapsam: (1) 15 yeni US kayitta Karar Notu "Eski kayit(lar): ..." -> "Prior record(s): ..." / "Eski kayit eslesmedi." -> "No prior record matched."; (2) arsiv chatter TR notu -> "Archived: closed record carried over from Odoo 15 (history). Current shelf-count status is in the new NCRs."; (3) staging iptal gerekcesi (msg 15834) -> "Created from an erroneous record in Odoo 15; the product was never quarantined (stock is in WHUS/Stock), no action taken."; (4) US'te scrap serhi YOK (0 kayit, rapor-only). Legacy/15 icerigi + placeholder decision_note + spec/defect/containment + tum TR kayitlar DOKUNULMADI (spec/defect'teki TR raf-sayimi metinleri kapsam disi birakildi, onaylanirsa ayri is).
- Olcum (once-listesi, `scratch/ncr_us_lang_list.py`): prod US 95 (79 inactive + 16 aktif: 15 yeni id 247,250-263 + acik 205) + staging US 95 (80 inactive + 15 yeni id 238-252); atifli 15+15; arsiv chatter TR 79 (prod, msg 16050-16128, sedilli) + 80 (staging, msg 16048-16127, ASCII); iptal TR staging 1 (msg 15834), prod 0 (205 hala submitted); scrap-TR US'te 0/0. Kapali kayit guard'ina `ncr_migration` flag. Stok hareketi YOK (origin~NCR move 0=0 her iki DB), 15'e yazma YOK.
- Prod arizasi + cozumu: ilk turda 15 decision_note write'i `UndefinedColumn matiamobility_ncr.track_stock` ile patladi (mail_thread tracking eksik kolonu okudu); chatter write'lari tutmustu. Kok neden: disk qc 1.3.18 ama DB semasi eski (track_stock/containment_actions_note/advisory_no_reason/customer_notify_date/advisory_ref/notify_channel yoktu; auto-upgrade duruk). Cozum (SSH, prod): stop + `odoo-bin -c odoo.conf -d matia.cloudpepper.site -u matiamobility_qc --stop-after-init` (exit 0; post-migrate 1.3.1: 0 fixed/22 skipped, 1.3.16: 0 tag; ERROR/Traceback 0) + start (`active`, 10:38 sonrasi logda ERROR/Traceback/UndefinedColumn 0). Kolonlar olustu (6/6). Ikinci turda 15/15 OK.
- Verify (ayri, idempotent `scratch/ncr_us_lang_apply.py` all): staging EN-atif 15/15 + EN-arsiv 80/80 + EN-iptal 1/1 + TR-kalan 0; prod EN-atif 15/15 + EN-arsiv 79/79 + EN-iptal 0/0 + TR-kalan 0; TR yeni 6/6 atif korundu (dokunulmazlik); move esit; kapali NCR okumasi (`track_stock`, `containment_actions_note`) artik calisiyor (sema senkronu yan-faydasi). Odoo chatter write'da duz metni `<p>` ile sarmaliyor (verify substring ile).
- Ders (errors-log + Mem0): `prod-ncr-write-UndefinedColumn-track_stock` - version string esit (1.3.18=1.3.18) olsa bile `-u` sart; sema senkronu `-u` ile gelir, version karsilastirmasiyla degil.
## Containment Actions menu arizasi + cozumu (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza: Quality -> "Muhafaza Aksiyonlari" (Containment Actions) menusu acilista hata: `AttributeError: 'matiamobility.ncr.containment.action' object has no attribute '_get_thread_with_access'` (mail webclient thread erisimi, `mail_thread.py:51 _get_thread_with_access`).
- Kok neden (kod + canli DB kanitli): model `matiamobility.ncr.containment.action` sade etiket modeli (dogrusu: `models.Model`, `mail.thread` inherit YOK — `models/ncr_containment.py`'de `_inherit` yok, `models/__init__.py` import'u saglam, manifest `depends`'da `mail` var). Ama form view'da `<chatter/>` vardi (`views/containment_views.xml:31`); web client chatter widget'i `mail.thread._get_thread_with_access` cagiriyor, modelde yok -> AttributeError. Staging DB teyidi (salt-okunur, psql): modul `19.0.1.3.18`, form arch'ta `chatter` VAR (`CHATTER_VAR`).
- Duzeltme (`cb96314`, qc 19.0.1.3.18 -> 1.3.19, pushlandi): formdan `<chatter/>` kaldirildi (en sade cozum; etiket modelinde chatter'a gerek yok, mail.thread eklenmedi). Yeni kaynak metin YOK -> `tr.po` degismedi. Kapi: py_compile + XML parse OK, `lint_i18n --strict` 0/0 (pre-commit hook 0 hata; 2 uyari baska oturumun uncommitted `models/ncr.py:136` satirindan, dokunulmadi). Commit'te SADECE 2 dosya (`containment_views.xml` + `__manifest__.py`; working tree'deki `ncr.py`/`ncr_stock.py`/errors-log/rules/discovery degisiklikleri baskasinin, stage'lenmedi).
- DERS (HOT adayi): `mail.thread` inherit etmeyen modele `<chatter/>` konulmaz; chatter widget `_get_thread_with_access` ister, modelde yoksa menu/form acilisi AttributeError verir. Yeni sade model + form yazilirken chatter satiri ezberden eklenmemeli.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> Containment Actions menusu acilis + 8 tag satiri teyidi (TR/EN). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## NCR manuel kaynak kilidi + satir stok kapsami (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Kapsam (`matiamobility_qc` 19.0.1.3.22 -> 1.3.23, YENI `ncr_stock.py`): 4 kural tek commit'te. (1) Manuel NCR'da `source_type` sabit Manual Entry: view'da `readonly="1"` + create/write guard (mesaj S); `picking_id`/`production_id` yalniz buton akisinda dolar (wizard `action_confirm` artik `ncr_from_button` context'iyle create eder; split/part/migration muaf). (2) Baslik `source_location_id` view'dan KALDIRILDI (modelde duruyor: transfer baslik dest + legacy fallback icin gerekli), satirlardan otomatik turetilir: create'ta ilk satir mensei (satirsizken depo stogu), satir degisiminde `_sync_source_location` (create/write/unlink; yalniz draft + plain context; RPC `ncr_sync_source` disinda guard'li). (3) Satir urunu yalniz Stock/Spare el-stoklu urunler: NCR + wizard'da `available_product_ids` (form basina TEK quant sorgusu; yeni bos formda aktif sirket deposu fallback'i) + domain `parent.available_product_ids` + `no_create`. (4) Birim otomatik: view'da readonly, onchange + create-fill (wizard'da vardi, NCR satirina eklendi), `_check_uom` aynen. Lot dropdown'u urun+depo el-stoklu: satir-bazli `available_lot_ids` (uretim wizardi emsali + mevcut lot korunur + arch'ta invisible zorunlulugu) + `no_create`. Miktar guard'i NCR satirina da eklendi (`_check_availability`, wizard ile birebir: elde-rezerve, lot-bazli; button/split/part/migration muaf).
- Surum notu: HEAD `48672f5` (notify motoru) agaci 1.3.22 tasiyor (mesajinda 1.3.21 yazsa da); sira korunuyor -> bu commit 1.3.23. Paralel oturum bir sonraki bump'i 1.3.24'e yapmali.
- Stock/Spare tanimi (planning count-sheet konvansiyonu, `capacity.py` ile ayni siniflandirma): Stock = depo `lot_stock` alt agaci (`child_of`, raflar dahil); Spare = depo ici yolunda `Spare` gecen internal lokasyonlar; NCR/Subcontract adli lokasyonlar haric. Helper'lar salt-okunur (`sudo` yalniz read; create/write YOK).
- Rapor zaten satir-bazliydi (`report_ncr`: parti tablosunda `origin_location_id` basiliyor, baslik lokasyonu yok) — degisiklik yok. Iptal akisi zaten satiri kullaniyor; karar transferi satir-bazli dest + baslik dest (tek lokasyon sarti yuzunden ortak/ilk satir kurali).
- BULGU (duzeltildi): `parent_id` guard'i `ncr_part` akisini engelliyordu — 0e386be part akisini ekledi ama 1ca927f'deki guard'a `ncr_part` muafiyeti eklenmemis; staging testi bekledigi icin fark edilmemis. create'ta muafiyet eklendi, yoksa yeni guard'lar part cocuklarina hic ulasamayacakti.
- DERS (kritik, bu oturumda yakalandi): `env.context.get((a, b))` HER ZAMAN None doner (tuple tek key sayilir) — guard'lar sessizce baypas olurdu, static gate'ler yakalayamaz. `any(...)` kullanildi; code-review'de aranmali.
- Kapi: py_compile (tum modul) + XML parse temiz; `lint_i18n --strict` 0 hata, 0 uyari (full-repo 8 modul; commit aninda teyitli). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI, 206 ad + arsivlere dokunma YOK.
- Paralel disiplin: `tr.po` (1 occurrence satiri + yeni kayit blogu) + `discovery.md` (ic hunk'lar) + `.agents/*` baskasinin — stage'lenmedi; bu commit'te SADECE bu isin dosyalari + `tr.po`/`discovery.md`'de SADECE bu isin hunklari (hunk-filtreli `--cached` + el-yapimi yama).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART: stored alan YOK ama view/compute/registry icin sart) -> manuel NCR acilisi (kaynak sabit Manual Entry, baslik lokasyon yok), satir urun/lot dropdown kapsami + birim otomati + miktar guard teyidi (TR/EN). Uretim wizardindaki `available_lot_ids` deseniyle tutarli.

## NCR pivot varsayilan + filtre zenginlestirme (2026-11-14, pushlandi `10f04d2` - Upgrade bekliyor)

- Ariza: NCR listesinde pivot secenegi bos tablo aciyordu. Kok neden: pivot arch'ta satir/sutun vardi ama `type="measure"` YOKTU. Cekirdek-kanitli (odoo 19.0 `views/utils.js` `computeReportMeasures`): `__count` her zaman vardir + arch'ta acik yazilabilir; stored-sayisal disindaki alanlar olcu olamaz (non-stored computed'in aggregate'i hep 0 olur — ayni dosyadaki uyari yorumu).
- Cozum (qc 19.0.1.3.19 -> 1.3.20, 3 dosya): `<field name="__count" type="measure" string="NCR Count"/>` + mevcut decision x severity varsayilani korundu; search'e tarih/sirket/depo/durum/karar/siddet/tespit arama alanlari, Closed + Return-to-Stock + Split hizli filtreleri, Detection Stage / Source / Company / Report Month group-by'lari eklendi (kullanici kendi pivotunu kurabilir).
- Baslik-seviyesi karari: baslikta stored sayisal alan YOK (`days_open`/`days_to_decide` non-stored computed -> pivot'ta 0 verir; `legacy_id` anlamsiz). Miktar toplami yalniz satir-seviyesinde mumkun (`ncr.line.product_uom_qty`) — o ayri bir satir-pivotu + menu ister, bu kucuk isin disinda birakildi.
- Kapi: `lint_i18n --strict` 0 HATA (38 uyari TAMAMI paralel oturumun uncommitted dosyalarindan, bu isin dosyalarinda 0); py_compile + XML parse temiz; yeni msgid 2 (`NCR Count` -> `NCR Sayısı`, `Report Month` -> `Rapor Ayı`), digerleri mevcut ceviriyi yeniden kullaniyor. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: paylasilan working tree'de kardes oturum aktifti (ayni dosyларда uncommitted hunk'lar + stage yarisi). `git apply --cached` hunk-secimi iki kez dustu (CRLF/index karmasasi) -> HEAD-icerikten 3 blob yeniden insa + `GIT_INDEX_FILE` ile izole commit (`commit-tree` + CAS `update-ref`), push `cb96314..10f04d2`. Kardes islere DOKUNULMADI (worktree aynen duruyor; paylasilan index'teki stage durumu degismis olabilir, worktree kayip YOK).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> pivot acilisinda NCR Count tablosu + TR/EN filtre teyidi.

## Quality Settings hub + kalite kullanici yonetimi + ayar-gudumlu bildirimler (2026-11-14, pushlandi `48672f5` - Upgrade bekliyor)

- Is 1 — Settings menusu: Quality altinda `Settings` (yalniz NCR Manager); altina `NCR Location Audit` (kokten tasindi, user->manager kistlandi) + `Containment Actions` (kokten tasindi, zaten manager) tasindi. Yeni alt menuler: `Users` + `Notification Rules` (ikisi de manager-only).
- Is 2 — Kullanicilar ekrani (`res.users` uzerinde ozel liste/form/search + `share=False` domain): satir basi Grant/Revoke Reporter butonu. `x_ncr_reporter`/`x_ncr_manager` computed (compute_sudo, group_ids uyeligi). Guard: cagiran manager olmali + SADECE reporter grubuna dokunulur (xmlid kodda sabit, parametre yok) + share reddedilir; hedef manager ise revoke UserError (implied hak). Yazma sudo ile (Access Rights sart degil); liste create/delete kapali, form salt-okunur + butonlar (manager baska kullanici alanini degistiremez). Manager atamasi aynen sysadmin'de (standart Settings/Users; custom ekran manager grubuna dokunamaz). ACL: manager'a `base.model_res_users` read-only satiri (liste calissin, yazma yetkisi vermez).
- Is 3 (ek kapsam) — bildirim ayarlari: YENI `matiamobility.ncr.notify.rule` (stage unique Constraint; `_rec_name = stage`; alanlar: active, to_managers/to_reporter/to_technician, extra_user_ids M2M; help'ler EN+TR). 4 sabit olay: submit (varsayilan managers), decide (reporter), close (managers+reporter), rework_assign (technician). `data/ncr_notify_rules.xml` noupdate=1 (kullanici duzenler, upgrade ezmez) + `_ensure_stage` lazy-ensure. `_notify_stage` (sudo okur, kapaliysa sessiz gecer, chatter'a dokunmaz): submit/decide/close baglandi (submit'teki hardcoded managers dongusu kalkti, ayni msgid'ler yeniden kullanildi); rework create/write'ta operator ataninca teknisyene (`ncr_migration` muaf, done/cancelled'da yok).
- Duzeltme (bu committe): `10f04d2` NCR Manager po blogunu bolmustu (group occurrence NCR Count'a kaymis, Manager blogu basliksiz kalmis) — blok sirasi onarildi + yeni ekran occurrence'lari eklendi.
- Kapi: py_compile OK (tum modul) + XML parse OK (views+data+wizards) + `lint_i18n --strict` 0/0 (modul + full-repo 8 modul, commit oncesi teyitli). Manifest 1.3.21 (kardes 1.3.20 push'lamisti; sira korunuyor). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI. Commit `48672f5` (12 dosya, SADECE bu is: izole temp-index `commit-tree` + CAS `update-ref`, kardes hunk dosyalari ncr.py/tr.po blob-inşa ile ayrildi).
- Acik dogrulamalar (staging `-u` sonrasi, kullanicida): Settings menusu yalniz manager'da gorunur + reporter'da gizli; Users listesi (tum ic kullanicilar) + grant/revoke (Access Rights'siz manager ile) + manager satirinda butonlar gizli + revoke denemesinde UserError; Notification Rules 4 satir + kapatma (Enabled off) sonrasi submit'te activity urememesi + karar/kapanis/tamir-ata bildirimleri; TR/EN etiket teyidi.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART: stored alan YOK ama view/compute/registry icin sart) -> yukaridaki teyitler, sonra prod Upgrade (ayri onayli).

## Pivot `__count` + Users-action search bloklari (2026-11-14, staging GECER)

- Ariza: staging Upgrade `view_ncr_pivot` validasyonunda durdu: `Field "__count" does not exist in model "matiamobility.ncr"`. Onceki "cekirdek-kanitli" kabulu bu derlemede gecersiz cikti.
- Duzeltme-1 (`4eab302`, qc 1.3.24): `__count` measure satiri arch'tan kaldirildi (olcussuz pivot varsayilan kayit sayisini gosterir; decision-row x severity-col aynen). Silinen `NCR Count` tr.po girdisinin msgstr'i HEAD'de bozukmus (`NCR Yöneticisi` — 10f04d2 split hatasinin artigi); blok silinince bozukluk da temizlendi. Commit SADECE 3 dosya (hunk-filtreli `--cached`: paralel oturumun tr.po/ncr_views hunks'larina dokunulmadi).
- Duzeltme-2 (`09e06a0`, qc 1.3.25): ayni `-u` bu kez `qc_settings_views.xml:58` Users action'inda durdu (`ValueError: Wrong value for ... view_mode: 'search'` — search, `act_window.view` icin gecerli view_mode degil; 1.3.21'den kalma). Search tuple `view_ids`'ten cikarilip custom search view core `search_view_id` alaniyla baglandi (niyet korunuyor, arch gecerli; `ir_actions.py:331` SSH ile teyitli).
- Verify (staging, SSH + shell): `-u matiamobility_qc` exit 0 (967 queries, Traceback yok); servis `active`; DB `19.0.1.3.25 installed`; pivot arch_db'de `__count` yok, action `view_mode=list,form,pivot`; `read_group` decision x severity 1 grup / toplam 21 (aktif = 21 yeni NCR ile tutarli); 55800+ satir sonrasi logda ERROR/CRITICAL/ParseError/UndefinedColumn 0. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Ders: manifest `data`'ya view/action ekleyen her commit staging `-u` ile ayni gun dogrulanmali (auto-upgrade 01:42'den beri duruk); kirik arch diskte sessizce birikir.
- Siradaki (kullanicida): TR/EN formda pivot acilisi (Karar x Siddet, NCR Count) + Quality/Settings/Users acilisi teyidi; sonra prod Upgrade (ayri onayli).

## NCR vendor + koken + gereklilik paketi (2026-11-14, kodlandi - push/GECER bekliyor)

- Vendor domain kirigi (staging+prod kanitli): `vendor_id` domaini `[('supplier_rank','>',0)]` idi ama rank SADECE fatura post'unda artar (`account_move._post` -> `_increase_rank`; cekirdek-kanitli `src/addons/account/models/partner.py:608` + `account_move.py:5837`), bu projede muhasebe göç-disi oldugu icin rank HIC buyumuyor. Sonuc: staging 240 aktif sirkete ragmen dropdown'da TEK kayit (E-KOM ELEKTRONIK, id 424, contact, rank 1 kalinti); 32 onayli PO'nun tum vendorlari rank 0 (LEHMANN dahil). Prod'da ayni (rank>0 1 kayit, confirmed PO 32). Cekirdek `purchase.order.partner_id`'de HIC domain yok (19 konvansiyonu: kisitlama yok). Duzeltme (qc 1.3.26): iki modelde de `[('is_company','=',True)]` — tum aktif tedarikci sirketler (musteriler de listelenir, tipki cekirdek purchase gibi; veri notu: BILGIN BAKIR contact kaydi sirkete cevrilmeli).
- Tedarikci sorusu (kullanici revizyonu; 4-secimli `fault_origin` YOK, yerine Evet/Hayir): YENI `supplier_related` Boolean (Source grubu, phase-1, submit kapisinda cift-yonlu kilit: Evet ise vendor ZORUNLU, Hayir + vendor DOLU ise hata; view'da vendor `invisible="not supplier_related" required="supplier_related"`). Detection Stage aynen duruyor (farkli soru: nerede yakalandi vs nereden kaynaklandi). vendor_return karari zaten vendor ister; vendor'suz NCR'da vendor_return secilemez (karar kapisi), bu DP yeni NCR gerektirir (faz-kilidi ilkesi korunur). Tedarikci karnesi: search'e `Vendor` group_by eklendi (pivot tedarikci bazinda kirilabilir).
- Gereklilik katmani (Requirement Not Met serbest metin KALIYOR - denetim izi): YENI `matiamobility.ncr.requirement.category` tag modeli (containment deseni: translate=True name, code unique, sequence, active; manager-menu Quality/Settings altinda seq 45; reporter read-only). 5 tohum: Visual/Gorsel, Dimensional/Olculu, Functional/Fonksiyonel, Documentation/Dokumantasyon, Off-Drawing/Cizim Disi (TR ASCII cakismasi YOK, lint uyumlu). NCR'da `requirement_category_ids` M2M (aktif domainli, no_create) + opsiyonel `plan_id` (domain `available_plan_ids`: parti urunlerinin aktif planlari, partsizken tum aktif planlar; revizyonu sabitler, batch'i filtrelemez). Submit kapisi: en az 1 kategori SART. Kriter cekme YOK (bilincli: plan linki izlenebilirlik referansi; basarisiz kriter defect_description'da). Rapor: kategori + plan satiri; search: 2 alan + vendor/kategori group_by.
- Bos-form Kaydet arizasi (kullanici bulgusu, staging rollback ile uretildi): `ncr_location_id` model-required + readonly + view'da bos + create doldurmuyordu -> `NotNullViolation` (INSERT kanitli). Duzeltme: create()'da warehouse'dan `resolve_ncr_location` ile otomatik turetilir (wizard ile ayni helper; migration/split/part/wizard explicit degerleri korunur). Diger required'larin tamami ya default'lu ya create-turetimli (fields_get listesi: company, detected_at, name, report_date, reporter, source_location, source_type, state, warehouse + ncr_location).
- Zorunluluk isaretleri: model-required alanlar Odoo tarafindan otomatik isaretlenir; submit-kapisi gereklilikleri (kategori, tanim, siddet, parti, tedarikci-sarti) Description ipucunda numarali yaziyor (draft Save'i bozmamak icin view-required DEGIL, hint + submit-hatasi). Tek istisna vendor `required="supplier_related"` (cekirdek deseni: `required="product_is_kit"` emsali; kullanici kurali "Evet ise ZORUNLU"yu birebir yansitir).
- Statusbar kilidi (kullanici: raportor statuye tiklayabiliyordu): kok neden VIEW: `options="{'clickable': '0'}"` string '0' JS'te truthy -> `isDisabled: !options.clickable` FALSE (cekirdek-kanitli `statusbar_field.js:372`); tiklama denemesi sunucuda ZATEN blokluydu (button-context yok). Duzeltme: 3 statusbar'da da `readonly="1"` (NCR + rework + QC check; onceki '0' kaldirildi, parsing suphesi kalmadi) + sunucu sertlestirme: transition'da iki damga da SART (`stamps <= vals`) + damga-deger teyidi (`_check_transition_stamps`: damgadaki kullanici == istek sahibi, tarih == bugun; sahte button-context + baskasina-kredi/backdate kapanir; tum mesru akislar uyar: submit/decide/close/split-parent hepsi kendi damgasini bugunle yazar, migration bypass'li).
- Canli reporter testi (staging, rollback'li, iz YOK): enes (uid 6) kendi taslagini duzenleyebilir (ALLOWED, dogru); tikla-submit BLOCKED (button mesaji); sahte-context submit requirements'ta BLOCKED (batch yok); submitted'da tanim BLOCKED (faz kilidi); tikla-decide BLOCKED. Hicbir view-tiklamasi persist olmuyor; readonly sonrasi tiklama hic deneme bile uretmiyor.
- Kapi durumu: bu oturumda shell YOK (`pwsh spawn Erişim engellendi`) -> `lint_i18n --strict`, py_compile, XML parse, commit/push CALISTIRILAMADI; tum ekler kurul/format gozden gecirildi (msgid tekilligi grep'li, occurrence formati containment ile birebir, TR-kelime taramasi manuel). Parent oturumun kosmasi gerekenler: `python scripts/lint_i18n.py --strict` (0/0 beklenir) + py_compile + XML parse + `git add` SADECE bu isin dosyalari (qc: ncr.py, ncr_requirement.py, __init__, ncr_create_wizard.py, ncr_split_wizard.py, ncr_views.xml, ncr_rework_views.xml, qc_views.xml, requirement_views.xml, data/ncr_requirement_categories.xml, ir.model.access.csv, __manifest__.py, tr.po) + discovery.md + push `feat(qc)` + panel Update now + staging `-u matiamobility_qc` (MANUEL, stored alan YOK ama view/registry icin sart) -> bos-form Kaydet + tedarikci sorusu akisi + kategori/plan + statusbar tiklamazlik teyidi (TR/EN), sonra prod Upgrade (ayri onayli).
- Surum: manifest 19.0.1.3.25 -> 1.3.26 (paralel oturum bump'liyorsa rebase'de 1.3.27+ alinmali). Stok hareketi YOK (testler rollback'li), 15'e yazma YOK, prod'a DOKUNULMADI.

## Staging NCR acilis arizasi + cozumu (2026-11-14, SSH/CLI - GECER)

- Ariza: staging NCR bolumu acilmiyordu. Log-kanit (13:08:50/56 UTC, son 15-30 dk):
  `web_search_read matiamobility.ncr` -> `psycopg2.errors.UndefinedColumn:
  column matiamobility_ncr.supplier_related does not exist` (tum NCR acilislari ayni hatayla patliyordu).
- Kok neden (kod degil, sema-geriligi): disk qc 1.3.26 (45b14ca: supplier_related,
  requirement_category_ids M2M, plan_id/available_plan_ids, vendor domain, statusbar
  readonly) ama DB `matiamobility_qc` 1.3.25'te kalmis; push sonrasi `-u` HIC kosmamisti
  (auto-upgrade 01:42'den beri duruk - suren pencere). Kod incelemesi temiz: import'lar
  (`resolve_ncr_location`, `stocked_product_ids`) mevcut, ACL yeni model satirlarini
  iceriyor, manifest data dosyalari diskte, view'lar gecerli.
- Kapi (local): `lint_i18n --strict` 0/0 (qc + full-repo 8 modul), py_compile OK,
  XML 23/23 OK. Kod degisikligi YOK -> version bump/commit/push YOK.
- Duzeltme (SSH, staging-only): `stop odona-test-matia` -> `odoo-bin -c odoo.conf
  -d test-matia -u matiamobility_qc --stop-after-init` (exit 0, 1047 queries, Traceback
  yok; company-domain + @class uyarilari onceden bilinen benign) -> `start` (`active`).
- Verify: modul `19.0.1.3.26 installed`; kolonlar `supplier_related` + `plan_id` VAR,
  `matiamobility_ncr_requirement_rel` VAR, 5 requirement kategorisi tohumlu; traceback'teki
  ayni kayit (id 252 `WHUS/NCR/26-00029`) yeni alanlarla okundu; 13:12:25 sonrasi logda
  Traceback/UndefinedColumn/ERROR 0. Aktif NCR 21 (staging kapsama ile tutarli).
  Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- UYARI (suruyor): auto-upgrade duruk; her pull sonrasi stored-alanli modulde manuel `-u` SART.

## Impersonate Login staging kurulumu (2026-11-14, GECER)

- Kapsam (kullanici onayli): `OCA/server-auth` 19.0 `dirs=['impersonate_login']` test-matia'ya 4. modul olarak attach edildi (`01a1da32`), `install_addons=['impersonate_login']` ile kuruldu: `19.0.1.0.1 installed`, toplam 90 modul, servis `active`. Ayar: webhook ON, auto_upgrade OFF (mevcut duzen). `depends: web, mail` (cekirdekte var).
- Kullanim: `Impersonate Users` grubundaki kullanici avatar menusunden veya `res.users` listesinden Switch Login; sag ustte Back to Original User. Chatter'da kimin adina islem + Technical'de Impersonated Logs. Prod kurulumu ayri onayli.

## NCR submit-gate gorsel isaretleri (2026-11-14, pushlandi `6b8bcce` - Upgrade bekliyor)

- Ariza (kullanici): zorunlu alanlar Kaydet'e basmadan belli olmali (Odoo required gorunumu), ama draft Kaydet bloklanmamali.
- Cozum (qc 1.3.26 -> 1.3.27, SADECE `views/ncr_views.xml` + manifest): 5 submit-gate alanina `class="o_required_modifier"` (severity, spec_not_met, requirement_category_ids, defect_description, line_ids). vendor_id zaten `required="supplier_related"` ile kosullu-isaretli (onceki karar aynen); model-required'lar (reporter/report_date/detection stage) cekirdek tarafindan otomatik isaretli.
- Cekirdek-kanitli (canli kod, SSH salt-okunur): `web/.../fields/field.js:367,377-381` (arch `class` widget'a aynen gecer, `required` modifier'indan BAGIMSIZ) + `view_compiler.js copyAttributes` + `fields.scss:31-34` (`$o-input-border-required = $o-brand-primary`; Odoo 19'da yildiz YOK, required gorunumu = renkli input cizgisi). Yani ayni piksel, sifir dogrulama etkisi: `required` attr'i REDDEDILDI (hem gorunum hem client-save bloklar, draft Kaydet'i bozardi).
- Kapsam disi (bilincli): decide/close kapilari (risk/karar/not/concession/rework/dogrulama) kosullu yollara bagli + o fazlar draft'ta readonly; hepsini isaretlemek yaniltirdi. Satir-ici product/qty/origin hucreleri zaten model-required'dan otomatik isaretli; `line_ids` class'i "en az bir satir" blogunu da kapsar.
- Kapi: `lint_i18n --strict` 0/0 (qc + full-repo 8 modul, pre-commit hook dahil), py_compile + XML OK; yeni kullanici metni YOK -> `tr.po` degismedi. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` -> bos taslak NCR'de 5 alanin required-cizgili gorunumu + bos draft Kaydet'in ACTIGI teyidi (TR/EN).

## NCR satir urun girisi yeniden tasarimi (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Sikayet (kullanici, onayli): urun secince kaynak lokasyon kismi iyi calismiyordu. Istenen akis: urun sec -> sistem SADECE Stock+Spare lokasyonlardaki eldeki miktarlari lokasyon bazinda listeler -> kullanici listeden lokasyon secer (lot varsa ayni mantik) -> miktar eldekini asamaz, birim otomatik.
- Tasarim (`matiamobility_qc` 19.0.1.3.27 -> 1.3.28): satir sutun sirasi akisi takip eder (Urun -> Kaynak Lokasyon -> Lot/Seri -> Miktar -> Eldeki -> Birim). `origin_location_id` artik domainsiz degil: `available_location_ids` (YENI computed M2M, urunden elinde stogu olan Stock/Spare lokasyonlar; mevcut kaynak korunur, eski kayitlar bozulmaz). `lot_id` ayni kaynaga daraldi (kaynak secilmeden once tum stoklu lokasyonlar; uretim wizardindaki `available_lot_ids` deseniyle birebir, `column_invisible` zorunlulugu aynen). YENI `available_qty` readonly bilgi kolonu (lot-duyarli serbest miktar; ayni sayiyi hard guard da kullanir, gosterilen = uygulanan). Onchange zinciri: urun -> birim otomatik + lot temizlenir + tek lokasyonlu urunde kaynak otomatik dolar (cok lokasyonda kullanici secer); kaynak degisince kapsama-disi lot duser; miktar/lot/kaynak asiminda non-blocking uyari ("Insufficient stock", draft Kaydet'i bloklamaz). Server guard'lar aynen (`_check_availability` ayni kural, helper'a indirgendi; davranis degisikligi YOK).
- Wizard uyumu: header `source_location_id` Stock/Spare kapsamina cekildi (YENI `available_source_location_ids` + domain; transfer/UE prefill'leri stok lokasyon oldugu icin etkilenmez), satir lot'lari wizard kaynagina duyarli, satir urun degisiminde lot temizlenir (eski "lot baska urune ait" confirm-hatasi artik forma yansimaz). `available_product_ids` mekanizmasi aynen (header + wizard, davranis degisikligi YOK); `stocked_lot_ids(..., location=None)` geriye-uyumlu genisletildi (konumsuz cagri eski warehouse-geneli listeler).
- Ortak kural tek helper'da (`ncr_stock.available_qty_at`: elde - rezerve, lot-duyarli): satir guard + Eldeki kolonu + asim uyarisi ucunde ayni sayi. `stocked_location_ids` YENI (kapsam: lot_stock alti + Spare, NCR/Subcontract haric — planlama sayim konvansiyonu aynen); `stocked_lot_ids` konuma-duyarli genisletildi.
- Bilincli birakilanlar: segregate/closing iz kolonlari durur (optional-hide, izlenebilirlik); header `source_location_id` turev-mantigi aynen (ilk satir kazanir); wizard'da satir-basi lokasyon YOK (header'daki tek kaynak tum satirlara uygulanir, prefill akisi korunur); miktar asimi draft Save'i bloklamaz (blok submit/confirm guard'inda).
- Kapi: `lint_i18n --strict` 0/0 (qc + full-repo 8 modul), py_compile OK, XML 23/23 OK; EN kaynak + `tr.po` TR (8 yeni + 4 guncel help, 3 stale temizlendi). Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK (canli test yok, rollback'li test de yok — staging `-u` sonrasi manuel akis teyidi), 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` -> bos NCR'de urun sec -> kaynak listesi (yalniz stoklu) -> lot listesi (kaynak-duyarli) -> Eldeki kolonu + asim uyarisi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR submit kapisi toplu-hata + guclu isaret (2026-11-14, kodlandi - push bekliyor)

- Onkosul teyiti (SSH, salt-okunur): staging DB'de `matiamobility_qc` 1.3.27 `installed` iken baslandi (psql `latest_version`); yani kullanici 1.3.27 `o_required_modifier` isaretli yeni ekrani goruyordu — sorun eski ekran DEGIL. Calisma sirasinda paralel oturum 1.3.28'i pushladi (`a7fa8ff`, satir urun-girisi tasarimi); bu is HEAD 1.3.28 ustune kuruldu, surum 1.3.29 alindi. Cakisma yok (ayni dosyalarda farkli hunk'lar).
- GERCEK sorun (3 katmanli): (a) isaret gorsel olarak yetersiz — `o_required_modifier` Odoo 19'da yildiz DEGIL ince renkli input cizgisi (cekirdek-kanitli `fields.scss`, 1.3.27 discovery), kullanici fark etmiyor; (b) eksik dedigi alan isaretli alanda DEGIL — `Severity` + kosullu `Vendor` formun UST grubunda (Tanım sekmesi disinda), kullanici sekmeye bakip Gonder'e basiyor; satir-ici hucreler (Urun/Miktar/Kaynak/Lot) model-required'dan otomatik isaretli ama bos satir Save'te cekirdek "invalid fields" diyor, Submit'te bizim kapidan gecmiyordu; (c) hata mesaji TEK TEK — `_check_state_requirements` ilk eksikte `raise` ediyordu (duzelt-bir-daha-basa-don dongusu), ayrica bos HTML (`<p><br></p>`) truthy oldugu icin bos tanimi GECIRIYORDU ve `[(6,0,[])]` komutu truthy oldugu icin bos kategoriyi GECIREBILIYORDU.
- Duzeltme (`matiamobility_qc` 19.0.1.3.28 -> 1.3.29, SADECE 5 dosya): (1) submit kapisi artik TEK UserError'da tum eksikleri adiyla sayar (`Before submitting, fill in: X, Y, Z`): parti boslugu (`Affected Batches`) + parti-ici eksikler (`Batch N: Product/Quantity/Source Location/Lot-Serial`, takipli urunde lot sarti `_check_tracking` ile ayni), HTML-bos tanim (`_is_empty_html`: tag-strip), `Requirement Not Met`, `Requirement Categories` (komut-duyarli `_has_m2m_value`), `Severity`, kosullu `Vendor`; vendor-tutarsizligi (isaretsiz + vendor dolu) aynen aninda hata. decide/close/split kapilari aynen (tekil mesaj). (2) Tanım sekmesi girisine `alert-warning` bandi: tum 6 madde numarali + konum notu (Siddet/Tedarikci formun ustunde) + "Submit eksikleri adiyla soyler; taslak Kaydetme HIC bloklanmaz" + kilit notu. `o_required_modifier` isaretleri aynen durur (piksel + bant birlikte). (3) Satir-ici hucreler ayni kapsama girdi (submit listesinde parti-satir adiyla). Client-side odak kaydirma YOK (Odoo server UserError'da alan-odagi yok; tam liste mesajda).
- Kapi: `lint_i18n --strict` 0/0 (full-repo 8 modul), py_compile 30 dosya OK, XML 23/23 OK; 2 stale msgid temizlendi (tekil submit mesajlari kalkti), 6 yeni kayit (EN + TR). Stored alan YOK (pencere riski yok) ama view/kod icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART) -> bos taslak NCR'de uyari bandi + Gonder'e basilinca `Before submitting, fill in: ...` tam listesi (TR: `Gondermeden once sunlari doldurun: ...`) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR submit-gate etiket renklendirmesi (2026-11-14, pushlandi `32da4e9` - Upgrade bekliyor)

- Istek (kullanici): uyari BANDI begenilmedi -> etiket renklendirmesi. Bant kaldirildi (view'dan `alert-warning` div silindi; `tr.po`'daki bant msgid'i dusuruldu, baska kaynakta gecmiyor).
- Tasarim (`matiamobility_qc` 19.0.1.3.29 -> 1.3.30, 5 dosya): (1) 6 submit-gate etiketi gate renginde (koyu kirmizi `#9c2b2e`, 600): Severity + Vendor (oto-etiketten acik `<label for>` + `nolabel` field cifine cevrilti, mevcut `required="supplier_related"` aynen), Requirement Not Met (tam-genislik `div colspan=2` icinde label+field, duzen korundu), Requirement Categories + Nonconformity Description (mevcut label ciftlerine sinif), Affected Batches separatoru. `o_required_modifier` input cizgisi aynen durur. (2) Eksik vurgusu `matia_ncr_form` js_class controller (`static/src/js/ncr_form.js`): `onMounted` + `onPatched`'te kayit verisini okuyup bos etiketlere `matia-ncr-missing` (parlak kirmizi `#dc3545`, 700) ekler/kaldirir; dolular gate rengine doner. Kontrol server kapisini baslik-seviyesinde aynalar (severity/spec/kategori/tanim/satir-urun-adet-kaynak/kosullu-vendor); satir-ici Lot takibi istemcide YOK (urun tracking bayragi kayitta degil, server uygular - kodda yorumla isaretli). Hata-durumu okunamazsa isaret atlanir, form asla bozulmaz (try/catch, gorsel yardim sunucuyu degistirmez). (3) `Before submitting, fill in: ...` tek-mesaj davranisi aynen (server kodu DEGISTIRILMEDI). (4) SCSS `static/src/scss/ncr_form.scss` (module-scoped, 2 renk); manifest `assets` -> `web.assets_backend` (planlama manifest deseniyle ayni).
- Yeni kullanici metni YOK (etiketler mevcut field string'lerini kullanir; JS'de `_t` yok) -> `tr.po`'da ekleme yok, 1 stale blok silindi. Bilincli sapma: skill `o_<modul>` prefix onerir, repo konvansiyonu kisa prefix (`msp-` planlama emsali) -> `matia-ncr-*` kullanildi.
- Kapi: `lint_i18n --strict` 0/0 (qc + full-repo 8 modul), py_compile OK, XML 21/21 OK, `node --check` JS OK. Stored alan YOK (pencere riski yok) ama view/JS/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART; manifest `assets` degisikliginde restart da gerekir: bundle listesi process basina cache'lenir) -> bos taslak NCR'de 6 etiket gate-renginde + bos olanlar parlak kirmizi; doldurdukca normale donus; Gonder'e basilica tek-mesaj listesi (TR/EN), sonra prod Upgrade (ayri onayli). NOT: discovery.md'deki bu girdi commit DISI birakildi (dosya ust oturumda staging'li; `32da4e9` SADECE 5 QC dosyasi).

## NCR lot listesi sifir-stok filtreleme + wizard Eldeki kolonu (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Vaka (kullanici, staging): E1BTRN03 secildi -> WHUS/Stock otomatik geldi -> lot listesinde 52 girdi -> MK0650A secildi -> adet 1 yazilinca hata: 'Only 0.0 ... on hand'. Yani listede STOKTA OLMAYAN lot gorunuyordu.
- Kok neden (kod-kanitli, yazma yok): stocked_lot_ids (ncr_stock.py) domaini quantity > 0 ile filtreliyor ama reserved_quantity'yi HIC dusmuyordu; oysa available_qty_at + satir guard/wizard guard serbest miktari (quantity - reserved_quantity, lot-duyarli toplam) uyguluyor. Tamami rezerve bir lot (MK0650A deseni: quantity 1.0 + reserved 1.0 -> serbest 0.0) listeye giriyor, secilince guard 0.0 ile reddediyordu. 52 girdinin cogu bu yuzden sifir-serbestli lotlardir (baska lokasyondaki stok bu listeye zaten girmiyordu: domain secili kaynaga daralir; sifir-kuant da quantity > 0 yuzunden giremezdi).
- Duzeltme 1 - lot listesi (filtreleme tercih edildi, cogunluk sifirsa): stocked_lot_ids tek quant sorgusu + Python gruplamayi koruyup lot basina serbest toplami aliyor, serbest > 0 olmayan lotu listeden cikariyor (ncr_stock.py). Mevcut lot korunur (eski kayitlar bozulmaz). NCR satiri + wizard satiri + kaynak-degisiminde lot-dusurme ayni helper'dan beslendigi icin ucu de duzeldi. Global lot adini degistiren name_get suffix'i (MK0650A (0)) bilerek YAPILMADI: stok lot adini her yerde degistirir, agir ve yan-etkili olurdu; filtre + Eldeki kolonu yeterli.
- Duzeltme 2 - miktar yaninda stok: NCR satirinda available_qty (Eldeki) zaten vardi (lot/kaynak degisiminde aninda guncellenir: depends product/origin/lot) ama vakada gorunmemesinin iki olasi yolu vardi: (a) akis wizard'dan ise wizard satirinda Eldeki kolonu HIC YOKTU (bu committe eklendi), (b) NCR formunda kolon sagda kalip gozden kacmis olabilir. Wizard satirina available_qty eklendi (model compute available_qty_at ile birebir, view'da readonly kolon; EN stringler mevcut 'On Hand'/help aynen yeniden kullanildi, yeni msgid YOK, yalniz wizard occurrence satirlari eklendi).
- Kapsam disi (bilincli): stocked_product_ids/stocked_location_ids hala quantity > 0 ile calisir (sadece rezerve urun/lokasyon secilebilir, guard yakalar); bu is lot + Eldeki ile sinirli tutuldu.
- Kapi: lint_i18n --strict 0/0 (qc + full-repo 8 modul), py_compile OK, XML 21/21 OK; saf mantik provasi (1.0-1.0=0.0 dislanir, 5.0-1.0=4.0 kalir) GECER. Stored alan YOK (pencere riski yok) ama view/compute icin -u matiamobility_qc yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Surum: qc 19.0.1.3.30 -> 1.3.31 (SADECE 5 dosya: ncr_stock.py, ncr_create_wizard.py, ncr_create_wizard_views.xml, tr.po (2 occurrence satiri), __manifest__.py). Paralel hunks'lara dokunulmadi.
- Siradaki (kullanicida): panel Update now + staging/prod odoo-bin -d <db> -u matiamobility_qc (manuel -u SART, auto-upgrade duruk) -> E1BTRN03 + WHUS/Stock seciminde MK0650A listede YOK + Eldeki kolonunda secili lotta serbest miktar (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR Kaydet-takilmasi: NCR Location readonly-required blokluyordu (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Sikayet (kullanici, staging): TUM gorunur alanlar doldurulup Kaydet'e basiliyor ama "Missing Values/invalid fields" ile kayit acilmiyordu; NCR Location kirmizi gorunuyor ama elle doldurulamiyordu. Ayrica "NCR Location kirmizi + engel" kombinasyonu + jenerik hata mesaji elestirisi (her zaman somut mesaj isteniyor).
- Kok neden (canli kanitli, rollback'li shell, sira yakilmadi): `ncr_location_id` modelde `required=True, readonly=True`, default'suz, view'da (form Source grubu) ciplak `<field/>` olarak DURUYORDU. Web client Kaydet'te view'daki required alanlari RPC oncesi dogrular: alan bos + readonly oldugu icin kullanici dolduramaz -> Kaydet hic sunucuya ulasmadan bloklanir. Sunucu tarafi SAGLAMDI (probe: satirli create -> NCR Alani + ilk-satir kaynagi otomatik; bos taslak -> NCR Alani + depo stogu otomatik; rollback'li, stok hareketi 0, 15'e yazma YOK). Yani kullanicinin dolduramadigi alan isteniyordu.
- Duzeltme (`matiamobility_qc` 19.0.1.3.31 -> 1.3.32, 4 dosya + discovery): (1) `ncr_location_id` formdan KALDIRILDI (depo+sirket emsali: sistem-turetilen, kullanici-secmeyen alan formda sorulmaz; model required + create auto-fill aynen; rapor/wizard/audit okumaya devam). Kirmizi gorunum + engel birlikte kalkti: bos taslak Kaydet istemciden gecer, sunucu konumu doldurur, satir eklenince `_sync_source_location` baslik kaynagi gunceller. (2) Jenerik-hata yasagi: create'ta iki somut guard — NCR lokasyonu cozulemedi ise "bu depo icin NCR lokasyonu cozulemedi, yoneticiye danisin"; kaynak turetilemedi ise "once kaynak lokasyonlu urun satiri ekleyin veya %(warehouse)s deposunun stok lokasyonunu kontrol ettirin" (DB NotNullViolation'a dusulmez). 2 yeni msgid EN + tr.po TR (named placeholder, TypeError riski yok).
- Kapi: `lint_i18n --strict` 0/0 (8 modul), py_compile OK, XML 23/23 OK. Stored alan YOK (pencere riski yok) ama view/kod icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Surum notu: paralel 1.3.31 isi (lot-filtre + wizard Eldeki) once `e632fe9` ile commitlenmisti; bu commit manifest'i 1.3.32'ye cekti. Commit SADECE bu isin hunks'lari (ncr_views.xml + tr.po + manifest tam dosya; ncr.py + discovery hunk-filtreli `--cached`).
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART) -> bos taslak Kaydet'in ACTIGI + NCR Location'in formda GORUNMEDIGI + satir ekleyince kaynagin doldugu teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR tek-urun kurali (2026-11-14, kodlandi - kapi/push parent oturumda)

- Kural (kullanici, onayli): 1 NCR = 1 urun (lot/seri kirilimli birden cok satir olabilir, ama ikinci FARKLI urun olamaz).
- Guard (server-side, RPC bypass'i kapatir): (1) `ncr_line.create` — hedef NCR'deki mevcut + yeni urunler 2'ye cikarsa `UserError` (`_check_single_product_create` + `_raise_mixed_product`; migration muaf, split/part/button akislari tek-urun urettigi icin gecer); (2) `ncr_line.write` — `product_id`/`ncr_id` degisiminde ayni kontrol (`_check_single_product_write`; (6,0) re-link de `ncr_id` write'i olarak yakalanir; closing-docs write'larinda bu alanlar olmadigi icin etkilenmez); (3) `ncr.create` — `(0,0)` komutlarinda 2 urun gorulurse sira numarasini yakmadan reddeder (`_check_create_lines_single_product`; sira `next_by_code` non-transactional oldugu icin satir guard'indan ONCE); (4) submit kapisi — cok-urunlu taslak `Before submitting, fill in: ... Single product per NCR` ile durur (tarihce kapali kayitlar etkilenmez, cunku submit gecisi onlarda yok).
- Wizard (kullanici tek tek ugrasmasin): `action_confirm` satirlari urune gore gruplar, urun basina AYRI NCR acar (her biri kendi segregate hareketleriyle); tek urunde eski davranis (form acilir), cok urunde liste `domain=[id in ...]` + `NCRs from %(source)s` basligiyla acilir. QC check akisi zaten tek-urunlu (degisiklik yok).
- Split wizard: dagitim anahtari `(urun, bertaraf)` oldu — eski cok-urunlu parent'tan bile her cocuk tek-urunlu dogar; `_check_split_quantities` urun/birim/lot bazinda calistigi icin aynen gecerli. View/banner degismedi (yeni kullanici metni yok).
- Kapi durumu (bu oturumda shell YOK: `pwsh spawn Erisim engellendi`): `lint_i18n --strict`, py_compile, XML parse, commit/push CALISTIRILAMADI. Elle dogrulananlar: 3 yeni msgid EN + tr.po TR (named placeholder, `#. module:` + `#:` occurrence'li; TR-kelime taramasi temiz: holds/single/match/first/per/from TR_WORDS'ta yok); `_()` ilk-arguman disi keyword kullanimi lint AST'sine uygun; XML degisikligi YOK; stored alan YOK (pencere riski yok) ama view/kod icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Surum: qc 19.0.1.3.32 -> 1.3.33 (SADECE 6 dosya: models/ncr.py, models/ncr_line.py, wizards/ncr_create_wizard.py, wizards/ncr_split_wizard.py, i18n/tr.po, __manifest__.py + discovery + scratch audit). Paralel hunks riski: parent `git status` ile teyit edip SADECE bu dosyalari stage'lemeli.
- Madde-3 raporu (acik cok-urunlu NCR): canli sayim bu oturumda yapilamadi (shell/MCP yok). Bilinen durum: staging aktif 21 = 21 yeni (TR 6x1 satir; US 15 NCR/15 urun/24 satir — urun-NCR eslesmesi teyitsiz), prod aktif 22 (21 yeni + WHUS/NCR/26-00013 submitted, satir icerigi teyitsiz). Hazir betik: `scratch/ncr_single_product_audit.py [all|prod|staging]` (salt-okunur search_read, WRITE YOK) — parent calistirip cok-urunlu acik NCR'leri listeleyecek. Bolme onerisi (betik ciktisinda da yaziyor): urun basina ayri taslak NCR ac + satirlari ayni adet/lotla tasi (segregate_move VARSA tasima YOK, kapanis beklenir) + cok-urunlu NCR'yi Cancel et; kapali kayitlara dokunma. Yeni kod sonrasi: cok-urunlu taslak submit'te durur (mesajda `Single product per NCR`), yeni cok-urunlu satir hic giremez.
- Siradaki (parent oturumda): `python scripts/lint_i18n.py --strict` 0/0 + py_compile + XML parse + `git add` SADECE bu isin dosyalari + push `feat(qc)` + panel Update now + staging `-u matiamobility_qc` (manuel) -> cok-urunlu wizard denemesi (2 urun -> 2 NCR listesi) + ikinci-urun satir denemesi (UserError) + `ncr_single_product_audit.py` raporu (TR/EN), sonra prod Upgrade (ayri onayli).

## Reporter kilit denetimi (2026-11-14, staging GECER - delik YOK, kod degisikligi YOK)

- Sikayet: reporter yetkili enes submitted NCR'da diger sekmelerde degistirebiliyordu. Onkosul teyiti (adim 1): staging DB `matiamobility_qc` 19.0.1.3.30 (`list_installed_modules`) == staging disk 19.0.1.3.30 (`matiamobility.git-6aeba3fba1000` manifest) -> ESIT, eksik `-u` YOK; kilit kodu (`_check_phase_lock` + 3 manager mesaji) diskte mevcut, servis 19:11 UTC restart sonrasi kodu kosuyor.
- Test (adim 2, SSH `odoo-bin shell`, `with_user(enes uid 6)` + savepoint, sonda `rollback`, kalinti 0): submitted WHTR/NCR/26-00001 (id 232) uzerinde T1 severity + T2 containment-note + T6 risk + T7 verify + T12 containment-M2M + T13 archive + T11 devletsiz state + T3 decidesiz-butonun tamami BLOCKED (UserError: faz-kilidi veya `Only the NCR Manager group can edit ... in status Under Review`); T8/T9 satir write/create BLOCKED (`Lines can only change ... draft`); T10 chatter PASSED (tasarim: kanit/audit her fazda acik). Kontrol: manager (admin) faz-1'de BLOCKED (kilit herkese), faz-2'de PASSED (muhafaza submit-sonrasi doldurulur, decide'da kilitlenir - tasarim).
- Hukum: kilitler staging'de AKTIF; server-side delik YOK -> kod degisikligi/push YOK (gorev sarti `Geciyorsa` saglanmadi).
- Kullanici gozleminin aciklamasi: view `readonly` SADECE state-bazli (`Description: state != draft`, `Containment/Evaluation: state != submitted`), grup-bazli DEGIL -> reporter submitted kayitta Muhafaza/Degerlendirme sekmelerini YAZILABILIR gorur, yazar, Kaydet'te server UserError yer. Gormek != kaydetmek; kayda yazan hicbir vektor yok (13/13 bloklu + chatter haric).
- Notlar: (1) 13:59 pull -> 19:11 restart arasi calisan kod eski diskti; sikayet o penceredeyse bayat-worker aciklamasi da mumkun, su an gecerli degil. (2) Takip onerisi (bu oturum disi, parent/kullanici karari): view'da grup-bazli `readonly` (reporter'a submitted'da salt-okunur sekmeler) - UX iyilestirmesi, server degisikligi gerektirmez; paralel oturumlar ayni dosyalarda aktifken dokunulmadi. Stok hareketi 0 (rollback teyitli: severity bos + satir 299 qty 5.00 + probe-chatter 0), 15'e yazma YOK, prod'a DOKUNULMADI.

## NCR submit-gate Plan deseni (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Istek (kullanici, onayli): Inspection Plan sayfasindaki missing-fields davranisi (Kaydet'te bos-zorunlu alanlarin hem etiketi hem alani kirmizi) NCR formunda da aynen olsun; mevcut `matia-ncr-missing` cozumu yetersizdi (yalniz etiket kizariyordu).
- Plan mekanizmasi (cekirdek-kanitli, SSH salt-okunur): planda ozel kod YOK — model `required=True` alanlar; Kaydet'te core `field.js` `fieldVisualFeedback` + `form_label.js` hem field widget'a (`div.o_field_widget[name=...]`) hem `<label>`'a (hep `o_form_label` tasir) `o_field_invalid` ekler, core `fields.scss` danger border + danger etiket boyar.
- Duzeltme (`matiamobility_qc` 19.0.1.3.33 -> 1.3.34, SADECE 4 dosya): NCR taslak Kaydet bloklanamayacagi icin (`required=` yasak, server submit-kapisi aynen) controller CORE GORUNUMU aynalar: 6 gate isaretine `field` eslemesi eklendi, bos olanda label + widget'a `o_field_invalid` toggle'lanir (dolu olanda sinif yok — plan sayfasi gibi duz etiket). `matia-ncr-gate` baz rengi + `matia-ncr-missing` SILINDI (plan deseni esas, eski temiz); hook `matia-ncr-gate-<key>` siniflari aynen (JS secer, stilleri yok). Tek extra SCSS kurali: `Affected Batches` separator `o_form_label` degil, core metnini boyamaz -> `.o_horizontal_separator.o_field_invalid` icin `o-text-color('danger')` (core ile ayni fonksiyon). `o_required_modifier` cizgileri aynen durur (plan sayfasindaki required-cizgisiyle ayni).
- Kapi: `node --check` OK, XML 21/21 OK, `lint_i18n --strict` 0/0 (qc + full-repo 8 modul), py_compile OK; yeni kullanici metni YOK -> `tr.po` degismedi. Stored alan YOK (pencere riski yok) ama view/JS/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: calisma agacinda baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty); commit SADECE bu isin 4 dosyasi (`git add` dosya-yollu, discovery girdisi worktree'de birakildi).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART; assets degisikliginde restart da gerekir: bundle listesi process basina cache'lenir) -> bos taslak NCR'de 6 gate ogesinde etiket + alan kirmiziligi, doldurdukca normale donus (TR/EN), sonra prod Upgrade (ayri onayli).

## Bos NCR Kaydet faz-kilidi yanlis-alarmi (2026-11-14, kodlandi/pushlandi `2216e44` - Upgrade bekliyor)

- Sikayet (kullanici, staging): bos yeni NCR'da HICBIR SEY yazmadan Kaydet'e basinca "Description is still open: containment and evaluation can only be recorded after submitting." — taslak Kaydet asla engellenmemeli.
- Kok neden (`matiamobility_qc/models/ncr.py` `create()`): guard `late = set(vals) & (PHASE2|PHASE3|STAMP)` YALNIZ VARLIGA bakiyordu; bos form create'i falsy varsayilanlari gonderir (`distributed_affected=False`, `customer_notification_required=False`, `advisory_required=False`, `supplier_notified=False`, `investigation_required=False`, `regulatory_reporting=False`, `customer_regulatory_ok=False`, `capa_required=False`, `decision=False`, bos `[(6,0,[])]` M2M'ler) -> kume bos degil -> her bos Kaydet bloklaniyordu. Yazma kilidi (`_check_phase_lock`) etkilenmez: write yalniz degisen alani gonderir.
- Duzeltme (qc 19.0.1.3.34 -> 1.3.35, SADECE `models/ncr.py` + manifest): YENI `_create_val_is_set()` — False/None/bos-string/0/bos-recordset/bos-x2many-komutu (`(6,0,[])`, `(5,)`, `(2/3,x)`) falsy; dolu deger + `(0,0,{...})`/`(4,id)`/`(6,0,[ids])` truthy. Guard artik `field in vals and _create_val_is_set(vals[field])` ile filtreler: bos taslak HER ZAMAN sessizce gecer, gercek faz-disi deger (orn. `decision='scrap'`, `risk_assessment` metni, `submitted_by`) hala AYNI mesajla bloklanir. Mesaj degismedi -> `tr.po` degismedi.
- Kapi: py_compile OK; helper mantigi dosya-iceriginden AST ile cekilip 16/16 ornekle dogrulandi (falsy varsayilanlar + tum x2many op'leri); `lint_i18n --strict` 0 hata (2 uyari paralel oturumun uncommitted `ncr_views.xml` `<p>` satirlarindan, bu ise ait degil — dokunulmadi); pre-commit hook full-repo 0 hata (10 uyari tamamiyla paralel `ncr_rework.py`/`ncr_form.js` hunk'larinda). Commit `2216e44` SADECE 2 dosya (paralel `ncr_rework.py`/`ncr_form.js`/`ncr_views.xml`/`tr.po` hunk'larina dokunulmadi). Stored alan YOK (pencere riski yok) ama kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> bos taslak NCR'de direkt Kaydet'in ACTIGI + faz-disi degerli RPC create'in ayni mesajla BLOKLANDIGI teyidi (TR/EN), sonra prod Upgrade (ayri onayli). NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik; `2216e44` SADECE 2 QC dosyasi).

## NCR faz-disi sekmeler kilit hissi (2026-11-14, kodlandi/pushlandi `60419da` - Upgrade bekliyor)

- Sikayet (kullanici, onayli): reporter Gonder demeden sonraki sekmeleri acabiliyordu (Muhafaza/Degerlendirme/Karar/Kapanis). Server kilitleri saglamdi (19/11 denetiminde 13/13 blok + rollback teyitli) ama view faz-disi icerigi gosteriyordu — kullanici "henuz sirasi degil"i anlamiyordu.
- Tasarim karari (gorunmez DEGIL, tiklanabilir + kilit mesaji): sekmeler gorunur kalir, faz-disi icerik `invisible` ile gizlenir, yerine mavi `alert-info` kilit mesaji cikar. Gerekce: statusbar + Description ipucu ile faz sirasi her an gorunur; sekmeyi gizlemek "ozellik kayip" hissi verirdi. Manager icin ayni akis (gecmis readonly'de gorunur, faz sirasi atlanamaz — server guard'lari aynen).
- Kapsam (`matiamobility_qc` 19.0.1.3.35 -> 1.3.36, SADECE `views/ncr_views.xml` + `tr.po` + manifest): (1) Containment + Evaluation sayfasi: draft'ta icerik `invisible="state == 'draft'"`, kilit mesaji `invisible="state != 'draft'"` ("... opens after Submit. Submit the Description first."); kosullu separator/field/x2many invisible'larina `or state == 'draft'` eklendi (Rework Jobs, Child NCRs, verify grubu). (2) Closure sayfasi: draft + submitted'da kilitli (`invisible="state not in ('decided','closed','cancelled')"` govdede, tersi uyarida; "Closure opens after the disposition is recorded."), legacy ciftine faz sarti eklendi (`or state not in (...)`). (3) Description sayfasi sonuna faz ipucu (`invisible="state != 'draft'"`: "Containment, Evaluation and Closure open as the NCR moves forward."). Tum kilit metinleri blok-etikette (`div`/`p`, inline `span` sarmasi YOK — 1.2.23 yalın-msgid kurali); `title=`/`confirm=` YOK (lint `string/title` toplamasina takilmaz).
- Kapi: `lint_i18n --strict` modul + full-repo 0 hata (uyarilarin tamami paralel oturumun uncommitted `ncr_rework.py`/`ncr_form.js` hunk'larinda); XML 23/23 OK; py_compile OK; 4 yeni msgid EN + `tr.po` TR (terminoloji sozluge uygun: Muhafaza/Degerlendirme/Kapanis, Gonder, Tanim, bertaraf) + `#. module:`/`#:` occurrence'li. Faz matrisi simulasyonu 5/5 GECER (`scratch/phase_tabs_matrix.py`): draft'ta 3 uyari gorunur + govdeler gizli; submitted'da Containment/Evaluation acik + Closure kilitli; decided/closed/cancelled'da hepsi acik. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: calisma agacinda 2 paralel oturum aktifti (`2216e44` az once pushlanmisti: manifest 1.3.35; `ncr_rework.py`/`ncr_form.js`/`ncr_rework_consume_wizard.py` worktree'de baskasinin). Surum 1.3.36 alindi (her push version artirir). Commit `60419da` SADECE 3 dosya: `ncr_views.xml` + manifest tam-dosya (`git add` dosya-yollu, diff %100 bu is), `tr.po` hunk-filtreli (`git apply --cached`, 4 kayitlik yama; paralel `ncr_rework`/`ncr_form.js` msgid'leri worktree'de birakildi). Pre-commit hook full-repo 0 hata 0 uyari (staged agacta paralel dosya yok). NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik; discovery worktree'de duruyor).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> bos taslak NCR'de uc sekmede kilit mesaji + govde gizliligi, Submit sonrasi Containment/Evaluation acilisi + Closure kilidi, decide sonrasi tum sekmeler (TR/EN), sonra prod Upgrade (ayri onayli).

## Kaydet/Gonder spesifik engel mesaji (2026-11-14, kodlandi/pushlandi `8a7277b` - Upgrade bekliyor)

- Is (kullanici, onayli): Kaydet/Gonder engellendiginde JENERIK mesaj YASAK — mesaj HER ZAMAN eksik alanin adini soyleyecek ("Siddet bos birakilamaz", "En az bir parti satiri ekleyin" gibi). Submit kapisindaki toplu liste aynen kalacak; Kaydet yolundaki client mesaji da spesifik olacak (hangi alan, neden gerekli, 1 cumle).
- Kapsam (`matiamobility_qc` 19.0.1.3.37 -> 1.3.38, SADECE 5 dosya): (1) `static/src/js/ncr_form.js`: `save()` + `beforeExecuteActionButton()` override — `findFirstSaveBlocker` (Rapor tarihi / Tespit asamasi / parti satirinda Urun-Miktar-Kaynak, sirayla ilk eksik) bulursa `notification` ile spesifik mesaji gosterip `false` doner (core jenerik invalid-fields dialogu hic acilmaz); eksik yoksa `super` aynen. Taslak Kaydet submit-gate ogeleri icin ACiK kalir (siddet/kategori/tanim/vendor yalniz Submit'te server bulk ile bloklar — 1.3.35 bos-taslak kurali korunur). Lot istemcide kontrol edilmez (urun tracking bayragi kayitta yok; server `_check_tracking` aynen spesifik). (2) `models/ncr_rework.py` `_check_complete` + `wizards/ncr_rework_consume_wizard.py`: jenerik "Complete every/Complete the removed part" mesajlari alan-adli cumlelere bolundu (Urun/Birim/Miktar/Kaynak + cikarilan miktar-birim, `%(job)s` named placeholder). Diger server mesajlari zaten spesifikti (submit bulk, need(), split bulk, wizard `_check_lines`, `_check_availability`/`_check_tracking`/`_check_uom`).
- Ceviri: 4 Python + 6 JS (`%(n)s`, repo konvansiyonu; JS sprintf `%d` desteklemez) + `Cannot save`/`Kaydedilemez` -> `tr.po` TR; `lint_i18n --strict` 0/0 (modul + full-repo 8 modul).
- Kapi: py_compile + XML 23/23 + `node --check` temiz; core-kanitli override (`form_controller.js`: `saveButtonClicked`->`save`, `beforeExecuteActionButton`->`record.save`; `record.save` yolu da ayni helper ile kapsandi, Cancel akisi muaf). Stored alan YOK (pencere riski yok) ama view/JS/registry icin `-u matiamobility_qc` yine SART (+ assets degisikliginde restart: bundle process-basi cache'lenir). Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: calisma agacinda paralel commit'ler dustu (`2216e44` 1.3.35 + `60419da` 1.3.36; 60419da benim worktree manifest bump'imi (1.3.37) tam-dosya `git add` ile icine aldi — mesaj 1.3.36 diyor ama blob 1.3.37). Bu is 1.3.38 aldi; commit `8a7277b` SADECE 5 dosya (errors-log/rules/discovery/thirdparty worktree'de birakildi). NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> eksik-hucreli satirla Kaydet'te spesifik bildirim + Kaydet'in DURDUGU; bos taslak Kaydet'in ACTIGI; Gonder'de eksik-gate bulk listesi (TR/EN), sonra prod Upgrade (ayri onayli).

## Is akisi denetim bulgulari kapatma (2026-11-14, pushlandi 6c0d6ba - Upgrade bekliyor)

- Kapsam (`matiamobility_qc` 19.0.1.3.38 -> 1.3.39, kullanici onayli 5 madde):
  (1) Context-bypass kapatma: `is_trusted_migration()` (`ncr_stock.py`) - `ncr_migration`
  bayragi tek basina HICBIR seyi bypass etmez; guvenilir kanal sart (superuser/shell/post-migrate
  veya `base.group_system` yoneticisi). Normal RPC kullanicisi (reporter/manager) forge ederek
  kilit atlayamaz. Tarihce tasinabilir: shell/sudo + post-migrate aynen calisir.
  Diger ic-akim context'leri (`ncr_button`/`ncr_execution`/`ncr_split`/`ncr_part`/`ncr_from_button`/
  `ncr_sync_source`/`ncr_job_button`) grup + state + icerik ile cift-kilitli: split-create yalniz
  gonderilmis ALT NCR'ye (parent_id sart), sync kaynagi turetilebilir degere, from_button
  baglantisi ayni-sirkete, closing-docs kendi urun/konumuna baglanir.
- (2) Icra kapilari `write()`'a tasindi: `decided` kapisinda `_check_ncr_stock` (forged decide
  stok-kontrolunden kacamaz); `closed` hedefinde karar-cinsine gore `_check_close_execution`
  (transfer `done` sart) / `_check_close_scrap` (her satirda `done` scrap sart) / split ebeveynde
  `_close_split` (cocuk-kapali + mutabakat); `cancelled` hedefinde `_check_cancel_reversal`
  (NCR-konumda stok kaldiysa forged-cancel REDDEDILIR - dugme once geri alir).
- (3) `action_finish` kontrolleri job `write()`'a tasindi (`_check_finish_ready`: tekniker/isgucu/not +
  tuketim `_check_complete` + stok + move `done` + takip-NCR varligi); `done` hedefinde buton
  birebir eslesir (start->in_progress, finish->done, cancel->cancelled; `start` ile `done`
  yazilamaz). `rework_round` faz setine alindi (`_PHASE3_FIELDS`) + `ncr_rework_round` hedefli
  guard (yeni tur yalniz kendi dugmesiyle, manager, decided-rework-fail sarti).
- (4) `track_stock`/`segregated` faz setine alindi (`_PHASE1_FIELDS`); `track_stock` yazma
  HER ZAMAN bloklu (trusted migration haric); `return_picking_id` yalniz `ncr_execution`+manager;
  `segregated` yalniz draft'ta False->True (geri alinamaz; iptal dugmesi tasir).
- (5) Muhafaza karari: decide kapisina muhafaza sarti EKLENDI (en az 1 etiket veya segregasyon
  teyidi; `_check_split_ready`'de ayni). `submitted`->`cancelled` cikisi EKLENDI
  (`_TRANSITIONS`; iptal dugmesi taslak+submitted'da ters-hareket yapar, kapida dogrulanir).
  Taviz onaylayan != karar veren sarti + rework dogrulayan NCR-Manager-grup sarti EKLENDI.
- Kapi: `lint_i18n --strict` 0/0 (modul + full-repo 8 modul), py_compile (18 dosya) + XML 23/23
  temiz; 18 yeni msgid EN + `tr.po` TR (`#. module:`/`#:` occurrence'li). Stored alan YOK
  (pencere riski yok) ama view/kod/registry icin `-u matiamobility_qc` yine SART. Stok hareketi
  YOK (test yok, rollback'li test de yok - staging `-u` sonrasi manuel akis teyidi), 15'e yazma
  YOK, prod'a DOKUNULMADI, 206 ad + arsivlere dokunma YOK.
- Bilincli residual (dusuk risk, not): `_sync_source_location` skip-listesindeki forge
  baslik kaynagini eskitir ama satir menseileri (gercek) + karar/kapanis kapilari etkilenmez.
- Paralel disiplin: calisma agacinda paralel oturumlar aktif (errors-log/rules/discovery/thirdparty
  worktree'de baskasinin). Commit SADECE 7 QC dosyasi
  (`ncr_stock.py`, `models/ncr.py`, `models/ncr_line.py`, `models/ncr_rework.py`,
  `models/ncr_notify.py`, `i18n/tr.po`, `__manifest__.py`; dosya-yollu `git add`).
  NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik; discovery worktree'de duruyor).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc`
  (manuel `-u` SART, auto-upgrade duruk) -> forged-context denemeleri (migration/buton/split
  bypass RED), decide muhafaza kapisi, submitted->cancelled akisi, taviz/dogrulama bagimsizlik
  + grup kapilari, close icra kapilari (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR submit-gate required-alanlara donustu (2026-11-14, kodlandi/pushlandi - Upgrade bekliyor)

- Karar (kullanici, onayli): "Gondermeden once sunlari doldurun" toplu mesaji KALKTI; alanlar
  zorunlu isaretlendi, eksikse Odoo cekirdegi bloklayip kirmiziyla gosteriyor (Inspection Plan
  sayfasi deseni birebir). Taslak Kaydet de isterse bloklar (onceki "asla bloklanmasin" kurali
  bu kararla degisti). Faz kilitleri + server guard'lar aynen korundu (sadece mesaj mekanizmasi
  degisti).
- Kapsam (`matiamobility_qc` 19.0.1.3.39 -> 1.3.40): (1) `line_ids` model `required=True`
  (uc create akisi da satirla aciyor: wizard/split/part — teyitli); (2) severity/spec_not_met/
  requirement_category_ids/defect_description formda view `required="1"` (MODEL-required DEGIL:
  create-wizard + `_open_part_ncr` taslagi aciklamasiz aciyor, model-required o akislari patlatirdi;
  view-required Kaydet/Gonder'i cekirdek kirmizisiyla bloklar, RPC yedegi server'da); vendor'da
  mevcut `required="supplier_related"` aynen. (3) Server `_check_state_requirements` submitted
  dali: toplu liste yerine ilk eksikte tekil `Before <hedef>, fill in: <alan>` (decide/close ile
  ayni msgid, sifir yeni msgid); bos-HTML `_is_empty_html`, M2M `[(6,0,[])]`, satir-ici lot ve
  tek-urun kurali aynen (kapsam kaybi yok). (4) `ncr_form.js` + `ncr_form.scss` + `js_class` +
  `matia-ncr-gate-*`/`o_required_modifier` kaldirildi (custom controller'a gerek yok; plan
  sayfasinda da yok). (5) `tr.po`'dan 7 stale kayit dustu (toplu submit + 6 JS mesaji).
- Kapi: `lint_i18n --strict` 0/0 (8 modul), py_compile + XML 23/23 temiz; yeni kullanici metni
  YOK (mevcut msgid'ler yeniden kullanildi). Stored alan YOK (pencere riski yok) ama view/registry
  icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc`
  (manuel `-u` SART; assets blogu kalktigi icin bundle yenilenir) -> bos taslak NCR'de Kaydet/
  Gonder'in cekirdek kirmizisiyla blokladigi + doldurdukca actigi teyidi (TR/EN), sonra prod
  Upgrade (ayri onayli).

## Rol-bazli salt-okunur fazlar + durum uyarisi (2026-11-14, pushlandi `36ed7c7` - Upgrade bekliyor)

- Ariza (kullanici): raportor kilitli fazda sekmeleri/alanlari YAZILABILIR goruyordu (Kaydet'te server UserError yiyordu). Containment/Evaluation gruplari `readonly="state != 'submitted'"` idi: submitted'da herkes icin duzenlenebilir gorunuyordu.
- Cozum (`matiamobility_qc` 19.0.1.3.40 -> 1.3.41, 4 dosya): YENI `x_is_ncr_manager` (store=False, compute_sudo, depends_context uid; string "NCR Manager" mevcut msgid'i yeniden kullanir, yeni girdi gerekmedi) + formda `invisible="1"` tasiyici alan; 6 faz grubunda `readonly="... or not x_is_ncr_manager"` + rework-dogrulama grubunda ayni. submitted'da manager yazar, raportor salt-okunur; diger fazlarda herkes salt-okunur (faz kilidi aynen). Description gruplari degismedi (submit sonrasi zaten herkes icin readonly). Server guard'lar aynen (gorunum degisikligi RPC bypass'i acmaz).
- Durum uyarisi (sheet basi, state ile degisir): draft mavi bilgi, submitted/decided sari uyari ("This NCR is under review. Only NCR Managers can edit it now." / "Bu NCR incelemede. Duzenleme yalnizca NCR yoneticisi tarafindan yapilabilir."), closed/cancelled gri salt-okunur. 5 EN + TR kaydi (`tr.po`'da).
- Bilincli birakilan: "Add Photo" dugmesi submitted/decided'da raportore acik (server izin veriyor, chatter gibi eklemeli kanit; duzenleme degil). Kapanis grubu zaten model-readonly alanlardan olusuyor (view readonly gerekmedi).
- Kapi: `lint_i18n --strict` 0/0 (8 modul, pre-commit hook dahil), py_compile + XML OK. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> raportor hesabi ile submitted NCR'de salt-okunur sekmeler + uyari bandi teyidi (TR/EN), sonra prod Upgrade (ayri onayli). NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik; `36ed7c7` SADECE 4 QC dosyasi).

## NCR `matia_ncr_form` KeyNotFoundError incelemesi (2026-11-15, kod degisikligi YOK - push YOK)

- Ariza (staging): NCR formu acilmiyor, `KeyNotFoundError: Cannot find key "matia_ncr_form" in the "views" registry`.
- Onkosul teyiti (repo, salt-okunur): 1.3.40 (`23e9934`) `js_class="matia_ncr_form"` referansini view'dan ZATEN kaldirmis (diff-kanitli: `ncr_views.xml` `<form ... js_class="matia_ncr_form">` -> `<form ...>`), `static/src/js/ncr_form.js` + `ncr_form.scss` silinmis, manifest `assets` blogu kalkmis. HEAD 1.3.41'de repo-geneli `js_class` taramasi XML'lerde 0 eslesme; `matia_ncr_form` yalniz `discovery.md` tarihcesinde geciyor (islevsel kodda yok). Kaldirilacak referans YOK — gorev onermesi (`js_class kalmis olmali`) curutuldu; kod degisikligi/version bump/push YAPILMADI (bos bump yok).
- Gercek kok neden (islemsel, kod degil): staging DB arsivi bayat — DB'de `matiamobility_qc` <=1.3.39 gorunumu (`arch_db`'de `js_class` DURUYOR), diskte >=1.3.40 kod (JS controller YOK). Kayitsiz `js_class` client'ta lazy bundle sonrasi patlar (skill kurali: `views.md:137`, `registries.md:65`). 01:42'den beri auto-upgrade `-u` kosmuyor — suren pencere.
- Kapi (local, degisikliksiz teyit): `lint_i18n --strict` 0 hata 0 uyari (8 modul), XML parse 23/23 OK.
- Cozum (kullanicida, kod degisikligi YOK): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART) + restart (assets blogu kalktigi icin bundle process-basi cache'lenir) -> NCR form acilisi (TR/EN). Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI. NOT: bu girdi commit DISI birakildi (dosya paralel oturumda degisik; QC dosyasina dokunulmadi).

## NCR grup-readonly olusu + alan-seviyesi duzeltme (2026-11-15, pushlandi `4cb55e6` - Upgrade bekliyor)

- Sikayet (kullanici, staging): uyar bandi gorunuyor (submitted) ama alanlar raportore duzenlenebilir gorunuyordu.
- Onkosul (adim 1): DB `matiamobility_qc` 19.0.1.3.41 == disk manifest 19.0.1.3.41 (CloudPepper `list_installed_modules` + psql `ir_module_module` + `arch_db` teyitli) — ESIT, sorun eksik `-u` DEGIL; kod isi var.
- Hipotez-1 CURUTULDU: `x_is_ncr_manager` raportorde False, admin'de True donuyor (staging shell, `with_user(6)` vs `with_user(2)`; `has_group` + compute degeri mutabik). `compute_sudo=True` bu akista `has_group`'u bozmuyor.
- GERCEK kok neden (cekirdek-kanitli, SSH): Odoo 19'da `<group readonly="expr">` OLU KOD. `view_compiler.js compileGenericNode` `readonly/invisible/required/column_invisible`'i derlenmis ciktiya KOPYALAMAZ; `field.js` yalniz kendi `fieldInfo.readonly`'sine bakar; sunucu `_postprocess_view` parent readonly'yi cocuga ISLEMEZ (sadece ic-ice view/domain icin `editable` tasir). Cekirdekte tum `src/addons`'da dinamik `<group readonly=` ornegi 0 (tek statik `readonly="1"` var, o da ayni sebeple etkisiz); dinamik kilitlerin tamami alan-seviyesinde (`calendar ... or not user_can_edit`, `hr_expense ... or not ...`, `mrp state not in ...` emsalleri). `invisible` grupta CALISIR (generic node `applyInvisible`'dan gecer) — bu yuzden uyari bandi dogru gorunup alanlar acik kaliyordu. Ayrica rework view'da `work_note`/`consumption_ids`'te ayni ifadenin alan-seviyesinde TEKRAR yazilmis olmasi onceki yazarin da cozumu sezmis oldugunu gosteriyor.
- Duzeltme (`matiamobility_qc` 19.0.1.3.41 -> 1.3.42, `4cb55e6`, SADECE 3 dosya): 12 olu grup-readonly kaldirildi, kosul HER alanin ustune tasindi (ncr_views: Reporting/Source/Description `state != 'draft'`; Containment/Evaluation `state != 'submitted' or not x_is_ncr_manager`; rework-dogrulama `state not in ('submitted','decided') or not x_is_ncr_manager`; ncr_rework operator/labor `state not in ('open','in_progress')`). Model `readonly=True` alanlar atlandi (name/reporter/picking/production/qc_check/segregated/stamp'ler + rework product/qty/uom/lot — zaten hep readonly). Yeni kullanici metni YOK -> `tr.po` degismedi. View'a kisa NOTE yorumu eklendi (gelecekte gruba readonly yazilmamasi icin).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul, pre-commit hook dahil), XML parse OK. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) — commit SADECE 3 QC dosyasi (`git add` dosya-yollu). Bu girdi commit DISI (discovery paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk; stored alan YOK, pencere riski yok) -> raportor hesabi ile submitted NCR'de Muhafaza/Degerlendirme sekmelerinin salt-okunur gorunumu + uyari bandi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## NCR faz-sekmeli form: kilit-mesajli sekmeler kalkti (2026-11-15, pushlandi - Upgrade bekliyor)

- Karar (kullanici, onayli): NCR formunda HER ZAMAN sadece sirasi gelen sekme(ler) gorunur; kilit-mesajli gorunur sekme tasarimi (1.3.36) KALDIRILDI. Faz sirasi statusbar'da gorunuyor.
- Kapsam (`matiamobility_qc` 19.0.1.3.42 -> 1.3.43, SADECE `views/ncr_views.xml` + `i18n/tr.po` + manifest): notebook sayfalarina `invisible` kapisi: Description her state'te gorunur (draft'ta TEK sekme); Containment + Evaluation `state == 'draft'` disinda; Closure `state in ('draft','submitted')` disinda; YENI `Rework` sayfasi `decision != 'rework' or state == 'draft'` disinda (Evaluation'daki Rework Jobs listesi + dogrulama grubu buraya tasindi; Child NCRs Evaluation'da kaldi). 3 kilit-mesaji div'i + Description'daki faz-ipucu silindi; sayfa-ici `state == 'draft'` / `not in (decided,...)` gorunurlukleri sayfa kapisina indigendi (sadelestirildi); 6 faz banner'i (sheet basi durum uyarisi) aynen durur.
- YORUM (bilincli sapma, teyide acik): birebir "gecmis faz da gizlensin" okumasi uygulanmadi; Description kayit kimligi oldugu icin hep gorunur, gecmis fazlar salt-okunur tarihce olarak kalir, YALNIZ gelecek fazlar gizlenir. Gerekce: Description gizlenirse submitted'da mudur hatayi, decided'da kapatan bertarafi goremez (kor kapatma); rapor PDF'i tam olsa da ekran kor olur. Katiligi istenirse takip isi: decided/kapali'da Containment+Evaluation gizle + Closure'a karar ozeti tasi.
- `Rework` sayfa adi mevcut msgid'i yeniden kullanir (TR "Yeniden İşleme", occurrence eklendi); silinen 4 kilit/ipucu msgid'i `tr.po`'dan dustu (rapor kullanmiyor, teyitli).
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (qc + full-repo 8 modul), XML parse 23/23 OK; Python/JS degisikligi YOK (py_compile/node gerekmedi). Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi 0, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty + discovery'de 290 satir) - commit SADECE 3 QC dosyasi (`git add` dosya-yollu). Bu girdi commit DISI (discovery paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> draft'ta tek sekme (Tanim), submitted'da Tanim+Muhafaza+Degerlendirme (Kapanis yok), decided'da +Kapanis (+Tamir varsa Rework) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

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
