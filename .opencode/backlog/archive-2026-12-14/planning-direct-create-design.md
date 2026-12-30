---
id: planning-direct-create-design
title: Dogrudan plana gore belge acma tasarimi (relink/coverage kaldirma)
kind: research
status: done
---

## Objective
Kullanıcı önerisi: net rakamlar zaten güncel duruma göre hesaplandığı için MO/PO'lar doğrudan plana göre açılsın; mevcut belge arama/bağlama (MO relink + RFQ coverage havuzu) kaldırılsın mı? Tarih filtresi bu resimde gerekli mi? Kod-kanıtlı etki analizi + karar önerisi.

## Acceptance
- MO tarafı ve PO tarafı AYRI değerlendirilecek (farklı mekanikler).
- Kaldırılırsa ne kırılır (manuel belge, revize döngüsü, çift satır, testler) dosya/satır kanıtlı.
- Tarih filtresinin gerekli/gereksiz hükmü gerekçeli.
- Kod değişikliği YOK. Çıktı karar görüşmesi.

## Execution
- Worker: general (ses_dbe74dda1ffemjvK3at4Yluzec, salt-okunur analiz)
- Starting revision: a8985a0 (salt-okunur, kod değişikliği yok)
