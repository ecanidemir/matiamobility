# AGENTS.md - matiamobility Odoo 19 Hub

> **Bu proje Odoo 19 CE (Community) kullanır.**
> Odoo 15 kalıplarını KULLANMA: `tree` view YOK (`list`), `attrs/states` YOK
> (`invisible/readonly/required` python-expr), Owl1 YOK (Owl2), JSON-2 transport vardır.
> Odoo 20 kalıplarını KULLANMA: `ir.access.csv` YOK (19'da `ir.model.access.csv` +
> `ir.rule`), `models.Constraint` şimdilik opsiyonel (`_sql_constraints` 19'da çalışır),
> Font Awesome 19'da durur ama yeni kodda Material isimleri tercih edilir (20-hazır).
> Şüpheli her API/alan adını `fields_get` veya küçük `search_read` ile doğrula.

## Purpose

Yeni temiz Odoo 19 CE kurulumu (`matia.cloudpepper.site`, CloudPepper, Debian 13).
Kaynak sistem (Odoo 15): `C:\work\20-projects\odoo\matia` (arşiv + export, salt-okunur sayılır).
Göç planı: `../matia/plans/odoo19_migration.md`

**Kapsam DIŞI (şimdilik):** muhasebe + e-belge (Sovos dışarıda kalır, Nilvera faz-2),
Projetgrup/OCA/3rd-party modüller (temiz kalır, ihtiyaçla `matiamobility_*` yazılır).

## Critical Workflow

- **Infra-as-code:** tüm temel ayar `matiamobility_base` modülünde, `noupdate="0"`.
  UI'dan infra değişikliği yapılmaz; değişiklik XML + version bump + Upgrade ile gelir.
  Detay: göç planı §5b.
- **Deploy (argerobotik modeli):** `git push origin main` → CloudPepper panel **Update now**
  → Apps'te Upgrade. Auto-toggle'lar OFF.
- **Memory ritüeli:** hata ayıklamadan önce `search_memories` + `.agents/memory/HOT.md`;
  her düzeltilen hatayı `log_error` ile kaydet (secret asla).
- **Discovery:** her seans `docs/discovery.md` oku; kalıcı bulguyu sona ekle.
- **Yıkıcı işlem öncesi onay:** veri silme, toplu update, canlı write.

## Repository Structure (hedef)

- **`matiamobility_base/`**: ortak altyapı (şirket/depo/lokasyon iskeleti, server actions,
  automations, cron, access). Henüz yazılmadı.
- **`matiamobility_archive/`**: salt-okunur 15 arşivi (F4/F5).
- **`scripts/migrate_from_15/`**: 15'ten okuyup 19'a yazan import scriptleri.
- **`plans/`**, **`docs/`**: planlar ve kalıcı notlar. **`scratch/`**: geçici denemeler.

## Environment

- Server: 199.247.4.124, `root` + `~/.ssh/matiamobility_cloudpepper` (repo `.ssh/` kopyası).
- Site yollari: `matiamobility/README.md` (source/logs/conf/venv).
- Odoo 19 CE — XML-RPC + JSON-2 transport.
- **Credentials:** `.env` (git-ignored), şablon `.env.example`. Secret asla loglanmaz, koda gömülmez.
