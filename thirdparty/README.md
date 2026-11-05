# thirdparty — pinli üçüncü parti modüller

Infra-as-code istisnası: tema/görünüm için onaylı üçüncü parti kod bu dizinde
pinli durur. Her alt dizin bağımsız Odoo addon'udur (kendi `__manifest__.py`).

| Dizin | Kaynak | Pin | Lisans |
|---|---|---|---|
| `web_responsive` | https://github.com/OCA/web, dal `19.0`, alt yol `web_responsive/` | commit `80f85e9bc62858b36f1c18471afba48960305a72` (2026-11-05) | LGPL-3 |
| `muk_web_appsbar` | Odoo Apps Store (ücretsiz, hesap bağlı indirme) | bekleniyor — zip kullanıcıdan gelecek | LGPL-3 |

Kurallar:
- `git submodule` YASAK (CloudPepper `git archive` ile indirir, submodule içi
  boş gelir). Güncelleme = aynı kaynaktan yeniden kopya + pin satırını güncelle.
- Bağımlılık denetimi: `web_responsive` yalnızca `web`, `web_tour`, `mail`
  ister (üçü de çekirdekte var). Yeni modül eklenirse `__manifest__.py`
  `depends` buraya da yazılır.
- Kurulum sırası: önce staging (`test-matia`) → görsel onay → prod.
