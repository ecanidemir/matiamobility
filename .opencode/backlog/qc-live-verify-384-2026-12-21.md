---
id: qc-live-verify-384-2026-12-21
title: matiamobility_qc KRİTİK-1/MAJOR-2 düzeltmelerinin canlı doğrulaması (staging, AUDIT)
kind: verification
status: done
---

## Objective
Staging (test-matia, qc 19.0.1.3.386 kurulu; 385/386 test-only bump, düzeltme commit'i 67de31a = 384) üzerinde T1 lot-pin, T2 kısmi validate/backorder top-up, T3 tamir sonrası 3 çocuk split, T4 toplam overuse senaryolarını AUDIT- verisiyle uçtan uca koşmak. Kod değişikliği YOK.

## Acceptance
- Her senaryo: adımlar + gözlenen sonuç + kayıt numaraları + stok öncesi/sonrası
- Sorun varsa dosya:satır + tekrar adımı; yoksa kanıtlı "geçti"
- AUDIT kayıtları kapatılır, temiz bırakılır (mümkünse silinir)

## Execution
- Parent-direct XML-RPC (scratch/qc_verify*.py deseni). Gerekçe: senaryolar tek staging DB'de sıralı/bağımlı; alt-ajan arızası geçmişi (learnings 2026-12-11/14).
- Bağlantı: https://test-matia.cloudpepper.site DB test-matia, MATIAMOBILITY_ODOO_* (uid 2). Env'deki MATIA_ODOO_STAGING_URL eski alias (404).
- Next: T1 koşusu

## Outcome (2026-12-21, parent-direct)
- Staging sürümü 19.0.1.3.386 (385/386 test-only bump; düzeltme kodu 384 = commit 67de31a ile birebir).
- T1 GEÇTİ: NCR WHTR/NCR/26-00038 (302), transfer INT/26-00031 — NCR konumunda AB tohumu varken rezerve yalnız AUDIT-AA(4); validate sonrası AA stoğu 10'a döndü, AB değişmedi; PDF lot AA doğru.
- T2 GEÇTİ: NCR WHTR/NCR/26-00041 (305), INT/26-00034 kısmi 3/6 + backorder INT/26-00035 (3); Close#1 backorder'ı relinkledi, yeni top-up YOK (2 picking, toplam talep 6); backorder validate + Close#2 closed, stok 10=başlangıç.
- T3 GEÇTİ: NCR WHTR/NCR/26-00042 (306) tamir (job 23) -> split 3 çocuk (-1 return_stock, -2 scrap, -3 rework->return_stock); çocuk lotları AUDIT-T3-LOTA, rework çocuğu LOTB üretti; parent son çocuk kapanışında otomatik kapandı. Parent PDF çocukları listeliyor (Yürütme sütunu kapalı çocukta bilinçli boş, ncr.py:1150); çocuk PDF'leri INT/scrap belgelerini gösteriyor.
- T4 GEÇTİ: NCR WHTR/NCR/26-00045 (311), aynı BOM satırına pick 1.5 + auto 1.5 (toplam 3 > BOM 2) -> finish overuse wizard açtı (job in_progress, stok değişmedi), onay sonrası job done, bileşen stoğu 20->17. MINÖR UX: wizard mesajı satır bazlı "entered 1.5, BOM 2" x2 yazıyor, toplamı (3>2) göstermiyor (ncr_rework.py:1240-1243).
- Temizlik: AUDIT NCR 302-311 (ve çocuklar) closed; AUDIT ürünleri (1170-1176) pasif, gerçek konumlarda artık stok 0 (silme, kapalı NCR tutarlılığı nedeniyle engelli — sistem yalnız draft/cancelled sildirmeye izin veriyor).
- Not: Ara denemeler 303/304 de aynı akışla kapanıp stokları başlangıca döndü (backorder'sız tam validate yolu).
