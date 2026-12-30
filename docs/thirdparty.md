# thirdparty — pinli üçüncü parti modüller (canlı kod repoda DURMAZ)

Politika (AGENTS.md): ihtiyaçta ÖNCE OCA/kaynak taraması yapılır (boş dal,
lisans, depends kontrolü). OCA/public kaynak varsa instance'a direkt modül
olarak bağlanır (`attach_git_addons` + `dirs` filtresi). Public kaynak yoksa
(örn. Store zip) ayrı thirdparty repo açılır. Kaynak yoksa ihtiyaç
`matiamobility_*` yazılır. Projetgrup kapsam dışı.

| Canlı konum | Kaynak | Pin | Lisans |
|---|---|---|---|
| OCA modülü (instance'a 2. modül bağlı) | https://github.com/OCA/web, dal `19.0`, `dirs=['web_responsive']` | dal takibi + manuel pull (`update_module_branch`); kopya HEAD: `80f85e9` (2026-11-05) | LGPL-3 |
| OCA modülü (instance'a 3. modül bağlı, `multi-company`) | https://github.com/OCA/multi-company, dal `19.0`, `dirs=['purchase_sale_inter_company','account_invoice_inter_company']` | dal takibi + manuel pull; kurulu sürümler: `purchase_sale_inter_company` 19.0.1.0.1, `account_invoice_inter_company` 19.0.1.0.6 (2026-11-10) | AGPL-3 |
| OCA modülü (prod + staging bağlı, `purchase-workflow`) | https://github.com/OCA/purchase-workflow, dal `19.0`, `dirs=['purchase_stock_price_unit_sync']` | dal takibi + manuel pull (`update_module_branch`); kurulu: `purchase_stock_price_unit_sync` 19.0.1.0.0 (prod 2026-12-10, staging 2026-12-15 re-bind; staging HEAD `b69992cc`); NOT: 2026-12-08 prod-refresh staging-only bağı silmişti | AGPL-3 |
| OCA modülü (instance'a 4. modül bağlı, `server-auth`) | https://github.com/OCA/server-auth, dal `19.0`, `dirs=['impersonate_login']` | dal takibi + manuel pull; kurulu sürüm (staging): `impersonate_login` 19.0.1.0.1 (2026-11-14) | AGPL-3 |
| OCA modülü (prod + staging bağlı, `server-brand`) | https://github.com/OCA/server-brand, dal `19.0`, `dirs=['remove_odoo_enterprise','disable_odoo_online','mail_debranding','portal_debranding','website_debranding','sale_portal_debranding']` | dal takibi + manuel pull; kurulu (staging): `remove_odoo_enterprise` 19.0.1.0.1, `disable_odoo_online` 19.0.1.0.0 (2026-12-15); prod: 2026-12-15 attach (module 01a27b96-…), INSTALL TEYİTLİ (`remove_odoo_enterprise` 19.0.1.0.1, `disable_odoo_online` 19.0.1.0.0; 97→99 modül); bayraklar prod'da webhook=false/auto_upgrade=false (prod normu) | AGPL-3 |
| `muk_web_appsbar/` (eklenecek) | Odoo Apps Store (ücretsiz, hesap bağlı indirme) | bekleniyor — zip kullanıcıdan gelecek | LGPL-3 |

Kurallar:
- KRİTİK (2026-11-05 dersi): Odoo `addons_path` girdisinde depth-1 `__manifest__.py`
  yoksa girdiyi sessizce atlar (logda `invalid addons directory ... skipped`).
  Canlı 3rd-party kod bu repoda durmaz: OCA varsa direkt modül (`dirs`), yoksa
  ayrı repo. Bu dosya yalnızca pin tablosu + prosedür içindir.
- `git submodule` YASAK (CloudPepper `git archive` ile indirir, submodule içi
  boş gelir).
- Bağımlılık denetimi: `web_responsive` yalnızca `web`, `web_tour`, `mail`
  ister (üçü de çekirdekte var). Yeni modül eklenirse `__manifest__.py`
  `depends` buraya da yazılır.
- Kurulum sırası: önce staging (`test-matia`) → görsel onay → prod.
