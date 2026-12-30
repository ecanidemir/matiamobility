---
id: planning-tracking-design
title: Plan-gercek takibi tasarim arastirmasi (MO relink + kapsama + revizyon)
kind: research
status: done
---

## Objective
Kullanıcının 3 sorusuna kod-kanıtlı cevap + karar önerisi: (1) bitmiş MO'lar yeni MO'yu gerçekten engelliyor mu, ne ölçüde; (2) plan çalıştıktan sonra MO/PO değişirse (değişiklik, birleşme, bitme, iptal, manuel belge, MO→PO dönüşümü) planın güncel durumu izlenebiliyor mu, ne eksik, ne kadar zor; (3) ne yapalım — dar düzeltme mi, kapsama/takip sertleştirme mi, tam plan-gerçek mutabakatı mı, hiç girmeyelim mi.

## Acceptance
- Her soruya dosya/satır kanıtlı cevap + somut örnek.
- Seçenekler: maliyet/risk/fayda ile (dar / orta / tam mutabakat / girmeyelim).
- Kod değişikliği YOK. Çıktı karar görüşmesi.

## Execution
- Worker: general (ses_dbe88b307ffeSfNg3u1stL3vcJ, salt-okunur arastirma)
- Starting revision: a8985a0 (salt-okunur, kod değişikliği yok)
