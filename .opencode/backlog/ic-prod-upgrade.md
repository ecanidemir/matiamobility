---
id: ic-prod-upgrade
title: Prod matiamobility_intercompany 66e39f5 Upgrade (MUST-1+MUST-2)
kind: implementation
status: done
---

## Objective
Staging-yeşili kodu prod'a taşı: matiamobility_intercompany 1.1.0 (66e39f5, MUST-1+MUST-2). Python-only, stored alan YOK, pencere riski yok.

## Acceptance
- Taze prod yedeği (listede complete)
- Panel Update now + Apps Upgrade, exit 0, ERROR/Traceback 0, servis active
- Versiyon + davranış spotu (MUST-1 kısmi koruma notu; canlı 40-satır provası prod'da YAPILMAZ — staging kanıtı geçerli)
- NOTE-1: reçete staging'de crash'siz geçti, kod değişimi yok

## Scope
- Prod write BU BİLETLE onaylı olacak (henüz ONAY YOK). 15'e yazma YOK, iade otomasyonu YOK.

## DONE (2026-11-14, prod worker kanıtlı — KULLANICI ONAYLI)
- IC diff boş (HEAD 45b14ca, paralel QC IC'ye dokunmamış). Yedek 01a1da26 complete 13:04 UTC 122.7MB.
- Disk tipteydi (webhook pull 13:00:50); -u exit 0 (217 queries), servis active, 0 ERROR/Traceback/UndefinedColumn.
- installed 19.0.1.1.0 + v2 ayarları aynen. Canlı 40-satır provası prod'da yapılmadı (talimat).
- BAYRAK (kapsam dışı, QC lanesi): prod disk QC 1.3.26 vs DB 1.3.18 — NCR write/submit patlar, QC -u onaysız yapılmadı. Karar kullanıcıda.
