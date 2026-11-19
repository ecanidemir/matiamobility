# docs/odoo19/INDEX — matiamobility overlay (proje-özel)

Ortak çekirdek: `odoo19-core` reference (`C:/work/40-resources/odoo19-core/INDEX.md`).
Odoo sorusunda ÖNCE çekirdek sayfayı oku, sonra buradaki proje kapılarını uygula.

## Proje modülleri

- `matiamobility_base` (infra-as-code, `noupdate="0"`), `matiamobility_qc`,
  `matiamobility_inventory`, `matiamobility_purchase`.
- `matiamobility_planning` main'de, prod'da kurulu ve kullanımda (eski
  `planning-19` izolasyon notu GEÇERSİZ — modül merge edildi).

## Kapılar (ZORUNLU)

1. **fields_get'siz merge YOK:** her model import'undan önce staging `fields_get`
   çıktısı plana eklenir (`review_checklist.md` canlı-şema bölümü).
2. **Wiring:** `static/src` her dosya manifestte mi, t-name↔tag, model↔ACL↔sequence.
3. **Smoke içerik iddiası:** sayı değil değer (spot + 400/404 negatifleri).
4. **MCP:** iki instance (prod `matia` + staging `test-matia`, tek server). `ODOO_MCP_ENABLE_WRITES=1` kalıcı açık ama her
   yazma ayrı onaylı. Worktree scriptleri staging env kullanır; MCP prod'a bağlı
   iken MCP ile doğrulama YAPMA. Log/conf/stats/backup/modül için ham SSH değil `cloudpepper` kullan.

## Hafıza

- Hata: `log_error` (dosya + Mem0) → 3. tekrarda HOT → kalıcıysa çekirdeğe öner
  (çekirdeğe yazma: bu repo değil, core repo + CHANGELOG).
- Kalıcı bulgu: `docs/discovery.md` sonuna (overwrite YOK).
