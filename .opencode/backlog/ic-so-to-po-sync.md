---
issue: 4
id: ic-so-to-po-sync
title: SO değişikliğinin PO'ya yayılması (ters yön sync)
kind: research
status: in-progress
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
