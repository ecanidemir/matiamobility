# F1 Rehberli Kurulum — Durum Dosyası

> Bu dosyayı REHBER oturum yönetir. Her adımda güncelle. Kullanıcı eliyle değiştirme
> (sorular/cevaplar sohbette, kararlar burada).
> Şema: her adım = durum + kanıt + tarih. Eski satırları SİLME, üzerine yaz.

## Sabitler (değişmez)

- Site: `https://matia.cloudpepper.site` | DB: `matia.cloudpepper.site` | Odoo 19.0 CE
- Admin login: `admin` (parola `.env` + Kullanıcı-env'de, sohbete YAZILMAZ)
- Transport: `xmlrpc` (JSON-2 + parola test edilmedi, şimdilik dokunma)
- Repo: `ecanidemir/matiamobility` (main) → instance'a bağlı, webhook ON, auto-upgrade OFF

## Fazlar ve durum

| # | Faz | Durum | Kanıt / Not | Tarih |
|---|---|---|---|---|
| A | Durum tespiti (smoke) | TAMAM | company=1 (My Company, TRY), warehouse=0, location=0, modül=14 base, user=admin | 2026-11-05 |
| B | App kurulumu: stock, mrp, l10n_tr | TAMAM | stock+mrp+l10n_tr kurulu; Nilvera'lar bilerek kurulu DEĞİL (faz-2) | 2026-11-05 |
| B2 | App kurulumu: sales (+l10n_us planı) | TAMAM | sale_management + purchase kurulu (kullanıcı), US planı yüklü | 2026-11-05 |
| C | Şirket: TR unvan + dil/para teyidi | TAMAM | 2 bağımsız şirket (TR=TRY, US=USD), tr_TR aktif | 2026-11-05 |
| D | Depo/lokasyon iskelet doğrulama | TAMAM | 2 depo (IST/WHTR-TR, SLC/WHUS-US) + 10 lokasyon | 2026-11-05 |
| E | Kullanıcılar (8 kişi, F2 öncesi plan) | ERTELENDİ (F2) | kullanıcı kararı 2026-11-05: kullanıcılar en son açılacak | 2026-11-05 |
| F | F1 exit raporu | TAMAM | son smoke yeşil (2 şirket, WHTR/WHUS, 10 kat, 76 modül, admin, tr_TR); kullanıcı onayladı | 2026-11-05 |

## Kararlar (kullanıcıdan gelen)

- 2026-11-05: multi-company olacak (15'teki gibi: 2 şirket, TR/US + WHTR/WHUS). Sıra C→B olarak değişti: önce şirket iskeleti, sonra stock/mrp kurulumu.
- 2026-11-05: 15'ten okundu (salt-okunur) — TR: `Matia Robotics Mekatronik Sistemler Ar-Ge Müh. Yaz. San. ve Tic. A.Ş.` (TRY/TR), US: `Matia Robotics (US) Inc.` (USD/US). Depolar: WHTR=`IST` (TR), WHUS=`SLC` (US). 8 aktif kullanıcı (login'ler @matiamobility.com).
- 2026-11-05: Critical eşiği kullanıcı kararı: birim fiyat >100-200 TL (veya >4 hafta tedarik / tek kaynak / güvenlik-kritik / izlenebilirlik). Sonuç: Critical kümesi genişler, FIFO katman takibi artar — kullanıcı tercihi doğruluk yönünde.
- 2026-11-05: Daimi kural (kullanıcı): kategori + maliyet + muhasebe kaydını etkileyen her karar ÖNCE diğer modele sorulup teyit alınarak netleşir. Doğruluk kritik.

## Açık sorular / engeller

- F1-artığı: mail TAMAM (catchall Google teyidi ertelendi); kategoriler KURULDU (9 kayıt, MCP ile; US perpetual + TR çeviriler açık iş); satış/contacts/purchase kurulu. NCR lokasyonu D'de netleşecek.

## Doğrulama logu (her "yaptım" sonrası)

| Tarih | Adım | Kontrol (MCP/SSH) | Sonuç |
|---|---|---|---|
| 2026-11-05 | Adım 1-düzeltme (M harfi) | MCP res.company search_read | TUTTU: ad tam unvan, TRY+Türkiye OK |
| 2026-11-05 | Adım 2 (US şirket) | MCP res.company search_read | TUTTU: 2 kayıt, ikisi de bağımsız (parent yok), US=USD/United States |
| 2026-11-05 | Adım 3 (Türkçe dil) | MCP res.lang search_read | TUTTU: tr_TR aktif |
| 2026-11-05 | Adım 4 (Inventory kur) | MCP: stock modülü + warehouse/location sayım | TUTTU: stock kurulu, 1 depo (WH/TR) + 5 lokasyon, modül 14→40 |
| 2026-11-05 | Adım 5 (Manufacturing kur) | MCP ir.module.module state | TUTTU: mrp installed |
| 2026-11-05 | Adım 6 (l10n_tr kur) | MCP ir.module.module l10n_tr% | TUTTU: l10n_tr installed, Nilvera'lar uninstalled (doğru) |
| 2026-11-05 | Adım 7 (US depo) | MCP stock.warehouse search_read | TUTTU: 2 depo (WH/TR + SLC-WHUS/US); TR deposu hâlâ default adlı (Adım 8'e kaldı) |
| 2026-11-05 | Adım 8 (TR depo IST/WHTR) | MCP stock.warehouse + stock.location search_read | TUTTU: IST/WHTR-TR + SLC/WHUS-US, 10 lokasyon |
| 2026-11-05 | Adım 9 (Faz E kararı) | kullanıcı beyanı | TUTTU: kullanıcılar en son → Faz E F2'ye ertelendi |
| 2026-11-05 | Adım 10 (l10n_us) | MCP ir.module.module | TUTTU: zaten kurulu (kullanıcı), ama US'ta hesap+dergi YOK → plan yükleme adımına geçildi |
| 2026-11-05 | Adım 11 (US plan yükleme) | MCP account.account + account.journal | TUTTU: US'ta plan + 7 dergi (Satış/Alış/Banka/Masraf/Kur farkı/Stok değerleme) |
| 2026-11-05 | Adım 12 (yedek planı) | MCP list_backup_schedules | TUTTU: 3 plan (daily/7, weekly/28, monthly/120) — kullanıcı onaylı |
| 2026-11-05 | Adım 13 (Sales) + Purchase | MCP ir.module.module | TUTTU: sale_management + purchase kurulu (kullanıcı inisiyatifi) |
| 2026-11-05 | Adım 20 (9 kategori MCP ile) | preview→validate→execute (ODOO_MCP_ENABLE_WRITES geçici açıldı, sonra kapatıldı) | TUTTU: All(4) + 8 alt (FG/Semi/RawCrit/RawCom/Spare AVCO; Expenses/Deliveries/Services standart; hepsi periodic+FIFO) |
| 2026-11-05 | US interim hesap (MCP) | validate→execute account.account | TUTTU: 119000 Stock Interim (Delivered) id 385 (kod zorunlu çıktı, codeless US plana 119000 verildi) |
| 2026-11-05 | TR hesap eşleşme + Shop/PPV (MCP) | 8 kategori write + 2 create | TUTTU: TR değerleme/gider/gelir tablodaki gibi; Shop Supplies id 13; 519000 PPV id 386. NOT: 19'da kategori girdi/çıktı alanı yok (validate yakaladı); interim kodu US planda kodsuz saklandı (zararsız) |
| 2026-11-05 | S9 teyidi (diğer model) + düzeltme | MCP write | TUTTU: kat1-3 OK; Expenses gelir 600→602000 yazıldı. 622/623 zaten yok (19'da alan yok). 741 yansıtma kapanış prosedürüne not |
| 2026-11-05 | S10 teyidi + 3 US hesap (MCP) | S10 DÜZELT'ler uygulandı | TUTTU: Service Income 387, Freight Income 388, Manufacturing Supplies 389 açıldı. US eşleşme UI oturumu bekliyor |
| 2026-11-05 | Adım 25 (varsayılan kat. silme) | MCP kategori sayım | TUTTU: kullanıcı sildi (arşiv yoktu); 10 kayıt kaldı (All+9), 0 ürün, ağaç sağlam |
| 2026-11-05 | Kalıcı yazma izni (kullanıcı) | opencode.json ODOO_MCP_ENABLE_WRITES=1 | Kullanıcı isteği: her zaman açık. Kural korunuyor: her yazma öncesi yine ayrı onay alınır |
| 2026-11-05 | TR+US detay denetim (kullanıcı) | switch-oku-dön + yazmalar | BULGU: US maliyetler standard kalmıştı + Shop periyodik → 6 write ile düzeltildi, doğrulandı. TR RawCom standarttı → onaylı tabloya çekildi (AVCO). Her iki şirket tabloyla birebir |
| 2026-11-05 | US eşleşme MCP ile (şirket-değiştirme) | admin US→yaz→TR geri, 11 write + doğrula | TUTTU: 10 kat US değer/gider/gelir/PPV + Production loc WIP; TR sağlam (FG=152). Yazma bayrağı kapatıldı |
| 2026-11-05 | Adım 14 (Contacts) | MCP ir.module.module | TUTTU: contacts installed |
| 2026-11-05 | Adım 15-17 (mail giden+gelen) | MCP ir.mail_server + fetchmail.server | TUTTU: odoogmail (587/starttls_strict, test OK) + gmail_in (imap 993, state=done); FROM filtresi 15-paritesi için boşaltıldı |
