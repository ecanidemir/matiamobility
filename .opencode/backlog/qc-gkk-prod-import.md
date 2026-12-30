---
id: qc-gkk-prod-import
title: GKK formlarını prod'a aktarma (kanonik kriterlerle)
kind: implementation
status: done
---

## Objective
Staging'de doğrulanan 142 GKK planı aktarımını prod'a (matia.cloudpepper.site)
kullanıcı onayıyla uygulamak.

## Evidence (2026-12-22)
- Ön kontrol: prod modül 19.0.1.3.404, plan=0, kütüphane=23 kanonik kayıt.
- `scratch/gkk_reimport_staging.py <prod URL> <prod DB>` (parametrik hâle
  getirildi): imported=142, skipped=11, errors=0, criterion-linked=507.
- Prod doğrulaması: aktif plan 142, satır 517, gkk dokümanı 142,
  fotoğraflı ürün 141 (T1TRRN01 görselsiz istisna aynı).
- Eşlenemeyen 10 satır ürüne özel kriterler (staging ile aynı liste).
- Not: script artık URL/DB argümanlı; staging/prod aynı/akıllı idempotent.
