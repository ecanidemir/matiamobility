---
description: matiamobility Odoo Hub geliştirme akışını adım adım uygula (planla → geliştir → doğrula → dokümante et → deploy → post-deploy doğrula)
agent: build
---

`.agents/workflows/dev_flow.md` dosyasını oku ve aşağıdaki akışı $ARGUMENTS kapsamında (boşsa mevcut görevin kapsamında) sırayla uygula:

1. **Planlama** — `plans/` altına plan yaz, **önce `.agents/memory/HOT.md` + `search_memories` recall yap + `docs/discovery.md`'yi oku**, etkilenen `matiamobility_*` modüllerini belirle, muhasebe etkisi varsa diğer modele teyit sor, EE-only modül kullanımını ele.
2. **Geliştirme** — değişiklikleri ilgili modül içinde yap (models/, wizards/, views/, data/, security/), `__init__.py` import'larını ve `__manifest__.py` data sırasını (security → views → data) güncelle, yeni Python paketi gerekiyorsa `external_dependencies` ekle. Odoo 15 (`tree`, `attrs`) ve Odoo 20 (`ir.access.csv`) kalıpları YASAK — önce `odoo19-core` sayfasını oku + ilgili skill'i yükle. **Geçit:** her model import'undan önce staging `fields_get` çıktısı plana eklenir; fields_get'siz merge YOK (`review_checklist.md`). **Çift dil (EN+TR) geçidi:** ekranda görünen her metin kaynakta İngilizce + modülün `i18n/tr.po` dosyasında Türkçe; yeni modülde `i18n/tr.po` da açılır.
3. **Doğrulama** — modül `tests/` varsa koş (reçete: `odoo19-core` `modules/testing.md`, N>0 şartı); `odoo_19` MCP ile salt-okunur teyit et (`aggregate_records` `__count` Fault verir, dağılım için `search_records` kullan), `stored=True` computed field'lar için `modified()` tetikle.
4. **Dokümantasyon** — kalıcı bulguyu `docs/discovery.md` sonuna ekle (overwrite YOK).
5. **Deploy** - `git push origin main` sonrasi CloudPepper webhook'lari staging ve prod'a OTOMATIK pull yapar; panelde "Update now" isteme/hatirlatma. Staging'de "Auto upgrade module(s) on update" ACIK: manifest `version` bump'i olan modul otomatik upgrade edilir. Prod'da auto-upgrade KAPALI: modul upgrade'i manuel (Apps -> Upgrade) oldugunu kullaniciya hatirlat.
6. **Post-deploy doğrulama** — canlıda salt-okunur teyit et (`odoo_19` ile okuma).
7. **Hafıza flush (push öncesi)** — düzeltilen hatalar `/log-error` ile kayda girdi mi, `scripts/lint_error_log.ps1` temiz mi, 3. tekrar HOT'a terfi etti mi, **`python scripts/lint_i18n.py` 0 hata mı**?

Her adımda `.agents/rules.md` ve `AGENTS.md` kurallarına uy. Yıkıcı işlemlerden (service restart, canlı write) önce onay al.
