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
| B | App kurulumu: stock, mrp, l10n_tr | BEKLİYOR | UI'dan kullanıcı kuracak | - |
| C | Şirket: TR unvan + dil/para teyidi | BEKLİYOR | TRY + Türkiye OK; unvan "My Company" duruyor | - |
| D | Depo/lokasyon iskelet doğrulama | BEKLİYOR | stock kurulumundan sonra: warehouse + location sayım | - |
| E | Kullanıcılar (8 kişi, F2 öncesi plan) | BEKLİYOR | kapsam dışı olabilir — karara göre | - |
| F | F1 exit raporu | BEKLİYOR | smoke yeşil + bu dosya güncel + discovery'ye işlendi | - |

## Kararlar (kullanıcıdan gelen)

- (yok — ilk karalar rehber oturumda buraya işlenecek)

## Açık sorular / engeller

- (yok)

## Doğrulama logu (her "yaptım" sonrası)

| Tarih | Adım | Kontrol (MCP/SSH) | Sonuç |
|---|---|---|---|
| - | - | - | - |
