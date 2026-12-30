---
issue: 24
id: qc-ncr-suggestion-choice
title: Oneri secim + detay modeli (preset kaldirma)
kind: implementation
status: done
---

## Objective
Preset-metin doldurma kalksin; ustte gercek secim (oneri turu), altta serbest detay metni; secim degisimi metne dokunmasin. Ayni desen adverse tarafina da uygulansin.

## Acceptance
- 2 onchange + metin yazan helper silinir; secim gercek secim olarak kalir (teknik adlar degismez).
- Detay: placeholder + rol aciklayan help; zorunluluk yok (adverse detay decide-gate aynen).
- Rapor secim + detay ikisini basar (corrective + adverse).
- Custom secenegi kalkar (DB'de kayitli deger varsa raporda belirtilir, veri yazilmaz).
- Cift dil EN+TR; kapi: lint --strict 0/0, py_compile, XML parse; manifest 19.0.1.3.69.
- Plan alanlari / faz kilitleri / karar alanlarina dokunulmaz; prod yazma yok.

## Execution
- worker: general (suggestion choice implement)
- sessionID: ses_e20a77af3ffe9I93HJakP9iJZk
- base SHA: f91802bc205b855b7d8d1847bfbe657e118c0876
- commit: b3a8bf0 (pushed f91802b..b3a8bf0, fast-forward, no force; gates re-run pre-push: lint 0/0, py OK, XML OK)
- reviewer: odoo-reviewer, sessionID ses_e20a14be4ffeBUu6086uBmo5GF — BLOKLAYICI YOK, polish P1 (rapor :86 kosulu) opsiyonel mini is
- next: staging panel Update now + `odoo-bin -d test-matia -u matiamobility_qc` + restart + TR/EN teyit (kullanicida); sonra done; prod Upgrade ayri onayli; polish P1 istenirse 1.3.70 mini is
- workspace: main checkout (tek yazar)
- next: bitince bagimsiz review (ayri oturum), sonra staging -u + TR/EN teyit

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
