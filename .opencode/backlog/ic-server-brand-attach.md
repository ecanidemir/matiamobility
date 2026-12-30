---
id: ic-server-brand-attach
title: Staging server-brand (remove_odoo_enterprise + disable_odoo_online) attach
kind: delivery
status: done
---

## Objective
Attach OCA/server-brand 19.0 to STAGING only (test-matia) with dirs filter and install remove_odoo_enterprise + disable_odoo_online. Prod untouched.

## Acceptance
- Staging managed modules has server-brand 19.0 with dirs=[remove_odoo_enterprise, disable_odoo_online, mail_debranding, portal_debranding, website_debranding, sale_portal_debranding]
- list_installed_modules staging shows remove_odoo_enterprise + disable_odoo_online with versions
- Settings enterprise items gone; user menu odoo.com links gone (staging)
- docs/thirdparty.md pin row added; prod untouched

## Scope
- test-matia only. No local code edits by worker (report only).

## Execution
- worker: general (server-brand staging attach) → LAUNCH FAILED (tool_choice infra hatası, 2026-12-15; learnings §40-41'deki bilinen arıza) → parent-direct moda geçildi
- parent-direct (2026-12-15): staging UUID 01a1ac89-… (test-matia), server-brand 19.0 SHA fe0b0f4f; attach OK (module 01a27b88-…, dirs 6 modül, install_addons=[remove_odoo_enterprise, disable_odoo_online]); webhook+auto_upgrade=true; INSTALL TEYİTLİ (list_installed_modules: 116→118, iki modül state=installed)
- KÖK NEDEN (purchase-workflow farkı, audit log kanıtlı): 2026-11-26 staging'e 5. modül bağlanmış → 2026-12-08 `staging_refresh_from_production` staging-only bağı silmiş (o tarihte prod'da yoktu) → 2026-12-10 prod'a bağlanmış. Yani staging = 8 Aralık prod fotoğrafı + sonrası. thirdparty.md satırı düzeltildi (prod kurulu / staging yok).
- PROD TAŞIMA TAMAMLANDI (2026-12-15, kullanıcı onayı "taşı"): server-brand prod'a attach (module 01a27b96-…); INSTALL TEYİTLİ (97→99 modül); bayraklar webhook=false/auto_upgrade=false (prod normu).
- STATUS: done (staging + prod kurulu; görsel onay kullanıcıda)
- PARITY RESTORE (2026-12-15, kullanıcı onayı "yap"): purchase-workflow staging'e re-bind (module 01a27b94-…, 19.0 HEAD `b69992cc`, install_addons aynı, auto_requirements=false); `purchase_stock_price_unit_sync` 19.0.1.0.0 INSTALLED (118→119). Flags: iki OCA kaynağında da webhook=false (OCA normu: manuel pull) + auto_upgrade=true (staging normu); server-brand webhook true→false çekildi (gerekçe: upstream push'un habersiz staging'e düşmemesi).
- workspace: C:\work\20-projects\odoo\matiamobility
- base SHA: d49bc99a06d248f3a046d59b1442a7161b4fb5bd
- next: worker report → verify → thirdparty.md pin + user confirm for debranding installs
