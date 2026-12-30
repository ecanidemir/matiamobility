---
issue: 3
id: ic-prod-prep
title: Intercompany prod install readiness (staging-only prep)
kind: analysis
status: done
---

## Objective
Prod kurulum için staging referanslı, uygulamaya hazır adım planı çıkar; bu oturumda prod write YOK.

## Acceptance
- Staging referans state (modül versiyonları, şirket ayarları, karsi-baglam listeler, Tedarikçi Para Birimi BOS) tablo halinde
- Prod ön-koşul kontrol listesi (OCA multi-company attach durumu, eksik modüller, şirket ayar farkları) salt-okunur teyitli
- Adım adım prod runbook (Update now + OCA attach + Install + Upgrade + verify), rollback notlarıyla; uygulaması ayrı onaylı

## Scope
- Salt-okunur analiz. Prod write, panel Update now, OCA attach YOK.
- İade manuel kalır (kilitli karar).

## Execution
- worker: general x2 + researcher x1 tumu tool_choice altyapi hatasiyla dustu (errors-log 2026-12-11) -> PARENT-DIRECT analiz (salt-okunur, 2026-12-11)

## Staging referans state (2026-12-11, odoo_staging salt-okunur teyitli)
- matiamobility_intercompany 19.0.1.3.5 installed (= repo manifest aynen)
- OCA: account_invoice_inter_company 19.0.1.0.6 + purchase_sale_inter_company 19.0.1.0.2, ikisi de installed
- Sirketler: TR (id 1) + US (id 2); so_from_po=True ikisinde; sale_auto_validation=True ikisinde

## Prod ön-koşul kontrol listesi (2026-12-11, odoo_19 salt-okunur teyitli)
- OCA ikilisi installed, staging ile AYNI versiyon (0.6 + 0.2) — attach tamam
- matiamobility_intercompany 19.0.1.3.5 installed — staging ile AYNI
- Sirket ayarlari staging ile BIREBIR esit (so_from_po True/True, sale_auto_validation True/True)
- ACIK NOKTA (karar, blok degil): sale_auto_validation=True; 15.11 v2 notunda False yaziyordu. ic-so-auto-approve (done) bilincli True yapmis olabilir — teyidi kullanicida.
- KARAR (2026-12-11, kullanici): taslak dogacak (False). STAGING UYGULANDI (2026-12-11, odoo_staging write teyitli: TR+US ikisinde False; so_from_po aynen True). PROD BEKLIYOR: prod write ayri onay sarti (kural). Staging'de bir transfer gozlemlenip sonra prod'a aynisi istenecek.
- PROD UYGULANDI (2026-12-11, kullanici onayli): odoo_19 write teyitli, TR+US ikisinde False (verify ok). Staging+prod esit.

## Runbook (prod zaten kurulu + esit oldugu icin: kurulum DEGIL, parity + smoke)
1. CloudPepper backup listesinde taze yedek gor (yoksa al) — rollback: yedek + modul onceki surume dusurme
2. `ir.module.module` 3 modul versiyonu staging ile karsilastir (yukaridaki tablo)
3. Staging'de wizard smoke (W1): taslak SO -> PO olusumu + satir senkronu; iz birakmaz (test kayitlari silinir)
4. Esitlik bozulmussa: staging'e `git push main` (webhook auto-pull) + panel Update now + `-u matiamobility_intercompany` + restart; prod'da ayni `-u` MANUEL (auto-upgrade KAPALI)
5. Prod `-u` sonrasi: servis active + log ERROR 0 + spot check (ayar tablosu)
- Kilitli: iade otomasyonu YOK; prod write bu runbook disinda yasak.

## DONE (2026-12-11): analiz tamam, runbook hazir; smoke/uygulama ayri onayli.
- next: kullanici (a) sale_auto_validation=True teyidi, (b) smoke runbook onayi verince ayri ticket ile uygulanir
