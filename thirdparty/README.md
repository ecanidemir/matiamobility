# thirdparty — pinli üçüncü parti modüller

Politika (AGENTS.md): ihtiyaçta ÖNCE OCA/kaynak taraması yapılır (boş dal,
lisans, depends kontrolü). Uygun bulunan pinli kopya buraya alınır; kaynak
yoksa ihtiyaç `matiamobility_*` yazılır. Projetgrup kapsam dışı.

| Canlı konum (repo kökü, depth-1) | Kaynak | Pin | Lisans |
|---|---|---|---|
| `web_responsive/` | https://github.com/OCA/web, dal `19.0`, alt yol `web_responsive/` | commit `80f85e9bc62858b36f1c18471afba48960305a72` (2026-11-05) | LGPL-3 |
| `muk_web_appsbar/` | Odoo Apps Store (ücretsiz, hesap bağlı indirme) | bekleniyor — zip kullanıcıdan gelecek | LGPL-3 |

Kurallar:
- KRİTİK (2026-11-05 dersi): Odoo `addons_path` girdisinde depth-1 `__manifest__.py`
  yoksa girdiyi sessizce atlar (logda `invalid addons directory ... skipped`).
  Bu yüzden canlı addon repo KÖKÜNDE durur; `thirdparty/` altı Odoo tarafından
  görülmez. Bu klasör yalnızca pin tablosu + prosedür içindir.
- `git submodule` YASAK (CloudPepper `git archive` ile indirir, submodule içi
  boş gelir). Güncelleme = aynı kaynaktan yeniden kopya + pin satırını güncelle.
- Bağımlılık denetimi: `web_responsive` yalnızca `web`, `web_tour`, `mail`
  ister (üçü de çekirdekte var). Yeni modül eklenirse `__manifest__.py`
  `depends` buraya da yazılır.
- Kurulum sırası: önce staging (`test-matia`) → görsel onay → prod.
