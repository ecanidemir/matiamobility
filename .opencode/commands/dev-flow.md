---
description: matiamobility Odoo Hub geliştirme akışını adım adım uygula (planla → geliştir → doğrula → dokümante et → deploy → post-deploy doğrula)
agent: build
---

`.agents/workflows/dev_flow.md` dosyasını oku ve aşağıdaki akışı $ARGUMENTS kapsamında (boşsa mevcut görevin kapsamında) sırayla uygula:

1. **Planlama** — `plans/` altına plan yaz, **önce `.agents/memory/HOT.md` + `search_memories` recall yap + `docs/discovery.md`'yi oku**, etkilenen `matiamobility_*` modüllerini belirle, muhasebe etkisi varsa diğer modele teyit sor, EE-only modül kullanımını ele.
2. **Geliştirme** — değişiklikleri ilgili modül içinde yap (models/, wizards/, views/, data/, security/), `__init__.py` import'larını ve `__manifest__.py` data sırasını (security → views → data) güncelle, yeni Python paketi gerekiyorsa `external_dependencies` ekle. Odoo 15 (`tree`, `attrs`) ve Odoo 20 (`ir.access.csv`) kalıpları YASAK — önce ilgili skill'i yükle.
3. **Doğrulama** — otomatik test yok; `odoo_19` MCP ile salt-okunur teyit et (`aggregate_records` `__count` Fault verir, dağılım için `search_records` kullan), `stored=True` computed field'lar için `modified()` tetikle.
4. **Dokümantasyon** — kalıcı bulguyu `docs/discovery.md` sonuna ekle (overwrite YOK).
5. **Deploy** — `git push origin main` sonrası CloudPepper panelinde manuel "Update now" gerektiğini kullanıcıya hatırlat (otomatik upgrade KAPALI).
6. **Post-deploy doğrulama** — canlıda salt-okunur teyit et (`odoo_19` ile okuma).
7. **Hafıza flush (push öncesi)** — düzeltilen hatalar `/log-error` ile kayda girdi mi, `scripts/lint_error_log.ps1` temiz mi, 3. tekrar HOT'a terfi etti mi?

Her adımda `.agents/rules.md` ve `AGENTS.md` kurallarına uy. Yıkıcı işlemlerden (service restart, canlı write) önce onay al.
