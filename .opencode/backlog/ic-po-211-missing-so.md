---
id: ic-po-211-missing-so
title: PO/26-00211 karşı SO görünmüyor (staging)
kind: investigation
status: done
---

## Sonuç (2026-11-15, kullanıcı teyitli)
- Karşı SO mevcutmuş; kullanıcı kendi otomatik filtresi (tekliflerim) yüzünden görememiş. Arıza yok, işlem yok.

## Objective
Kullanıcı raporu (2026-11-15, staging): PO/26-00211 intercompany transferle oluşturuldu ama diğer firmadaki satış emri görünmüyor. Kök nedeni bul, veriyle kanıtla.

## Acceptance
- PO/26-00211 kimliği: şirket, state, tarih, satırlar, origin, chatter/aktivite
- Karşı SO var mı (auto_purchase_order_id / origin eşleşmesiyle arama, iki şirkette de)? Varsa state/neden görünmüyor (şirket filtresi, state, erişim)? Yoksa neden açılmadı (so_from_po, para birimi/liste, OCA log)?
- Hüküm: veri sorunu / yapılandırma / kod + somut sonraki adım

## Scope
- Salt-okunur öncelik (search_read/psql select). Write YOK (onaysız). test-matia only, prod'a DOKUNMA, 15'e yazma YOK.

## Execution
- worker: general (staging investigate)
- sessionID: ses_e2067d33effeh7uQaLTEVie264 (general - ic po-211 missing so, running)
- workspace: main checkout (read-only)
- base SHA: launch anında HEAD
