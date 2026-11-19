---
id: ic-oca-attach
title: Staging OCA purchase_sale_inter_company missing
kind: research
status: done
---

## Objective
Diagnose why staging App install says purchase_sale_inter_company missing, restore installability staging-only.

## Acceptance
- Staging diskte OCA multi-company durumu (extra-addons/matia* + addons_path), CloudPepper managed modules (multi-company attach), ir.module.module'de purchase_sale_inter_company var/yok
- Root cause: disk mi / attach mi / refresh mi (01:03 staging_refresh_from_production şüphesi)
- Fix staging-only: re-attach veya pull+restart, sonra matiamobility_intercompany installable teyidi (kurulumun kendisi ayrı onaylı)
- Prod'a dokunulmaz

## Scope
- test-matia only. matiamobility_intercompany kod değişimi yok. İade manuel kalır.

## Execution
- worker: general (OCA diagnose)
- sessionID: ses_e25f9dde6ffesSCj243dKIlHEI (general - ic oca attach diagnose, DONE 2026-11-14)
- SONUÇ: staging'de 3 modül installed (account_invoice_inter_company 19.0.1.0.6, purchase_sale_inter_company 19.0.1.0.2, matiamobility_intercompany 19.0.1.1.0); servis active, log ERROR/Traceback 0; prod'a dokunulmadı; şirket ayarlarına dokunulmadı.
- verify-oturumundan hazır bulgu (ses_e25fab0d1ffeuVhi10kYhTIGco, 2026-11-14): staging+prod diskte multi-company 0, staging DB'de OCA ikilisi kayıtsız + res_company OCA kolonları yok, managed staging'de multi-company yok. Fix verify'de YAPILMADI.
- 3 modül (staging sırası): 1) purchase_sale_inter_company (OCA multi-company@19.0, bilinen 19.0.1.0.1) 2) account_invoice_inter_company (aynı repo, bilinen 19.0.1.0.6) 3) matiamobility_intercompany (repo 19.0.1.1.0). Kullanıcı 2026-11-14 sordu, cevabı verildi.
- workspace: main checkout (read-only + SSH/CloudPepper diagnose)
- base SHA: 09e06a0
- next: fix sonrası ic-verify-staging resume
