---
issue: 4
id: ic-so-to-po-sync
title: SO değişikliğinin PO'ya yayılması (ters yön sync)
kind: research
status: done
---

## Objective
Kullanıcı sorusu (2026-11-16): PO→SO yayılım sorunsuz; SO'da yapılanlar PO'ya geçebilir mi? Mevcut ters-yön davranış + döngü riski + tasarım önerisi. Kod değişimi YOK.

## Acceptance
- OCA'nın bugünkü SO→PO yolları (confirm-fiyat-writeback + varsa diğerleri, kod satırlı)
- Bizim fiyat-sync ile etkileşim + çift-yönlü döngü riski (PO write→SO write→PO write zinciri nerede kırılır)
- Öneri: hangi alanlar hangi yönde akmalı + loop koruması tasarımı + kapsam/maliyet

## Scope
- Repo-only + salt-okunur. Write/kod YOK. prod/15'e DOKUNMA.

## Karar (2026-11-16, kullanıcı): ÇİFT-YÖN OTOMASYON YOK. Kullanıcı iki belgeyi inceleyerek eşitliği manuel sağlar. Bunun yerine: SO değişince PO'yu hatırlatan UYARI eklenecek → ic-so-edit-reminder.

## Kapanış (2026-12-14, orchestrator)
- 11-16 kararı uygulandı (ic-so-edit-reminder done).
- Sonrasında 2026-11-26'da yön yeniden tasarlandı: birincil akış SO→PO (karşı PO taslak + elle onay, IN blok sert); OCA 19 `purchase_sale_inter_company` yalnız PO→SO bildiği için SO→PO `matiamobility_intercompany` içinde yazıldı (discovery.md, satır 1054-1096). Fiyat SO→PO takibi de kodlandı.
- Kanıt: `matiamobility_intercompany` 19.0.1.3.5 her iki instance'ta installed (staging+prod, 2026-12-14). Çift-yön döngü riski SKIP-flag'li PO yazımıyla kapatılmış. Açık araştırma sorusu kalmadı → done.
