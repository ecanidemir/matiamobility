---
id: qc-live-audit-2026-12-21
title: matiamobility_qc NCR+tamir canlı senaryo denetimi (staging)
kind: verification
status: done
---

## Objective
Staging (test-matia.cloudpepper.site) üzerinde S1-S7 senaryolarını gerçekten çalıştırmak; kod değiştirmeden akış tıkanıklığı/yanlış sonuç/tutarsız çıktı bulgularını dosya:satır kanıtıyla raporlamak.

## Acceptance
- Her senaryo: adımlar + gözlenen sonuç + kayıt no + stok durumu
- Bulgular önem sıralı (KRİTİK/MAJOR/MİNÖR, yalnız akış etkisi)
- Form ↔ PDF farkları bölüm bölüm
- Genel hüküm

## Execution
- Kod haritası: explore ses_d68155c0affeASjaew4F0zWxhX (2026-12-21 başladı)
- Canlı koşu: parent-direct XML-RPC (scripts/smoke_lib.py deseni, MATIA_ODOO_STAGING_* env) + odoo_staging MCP keşif
- Kod değişikliği YOK; sadece test verisi (AUDIT önekli ürün/lot/NCR)

## Durum
- [x] Kod zinciri haritası (explore ses_d68155c0affeASjaew4F0zWxhX, iki tur)
- [x] S1..S6 canlı koşu (parent-direct XML-RPC, scratch/qc_live_audit.py)
- [x] S7 PDF karşılaştırma (8 PDF, scratch/qc_pdfs/)
- [x] Rol + çift tıklama kontrolleri (scratch/qc_audit_roles.py)
- [x] Rapor (scratch/qc_audit_report.md)

## Hüküm özeti (2026-12-21)
- KRİTİK: lot-pin yok → yanlış lot stoğa döner + top-up döngüsü kilidi (S3, NCR 289/290).
- MAJOR: kısmi validate sonrası backorder üstüne top-up mükerrerliği (S1/S5).
- Geçenler: scrap kısmi akışı, tamir wizard'ları (tek satır), vendor return tasarımı,
  picking/MO/QC girişleri, rol ACL mesajları, çift tıklama korumaları.
- Kalan AUDIT kayıtları staging'de (kasıtlı test verisi): NCR 276-301 aralığı,
  ölü picking INT/26-00024 (360), AUDIT Plan-1, AUDIT kullanıcıları pasifleştirildi (15,16,17).
- Kod değişikliği yapılmadı; backlog/memory commit edilmedi.
