---
id: ic-po-qty-company-error
title: PO satır adet artırımında company inconsistency (staging)
kind: investigation
status: done
---

## Hüküm (2026-11-15, worker kanıtlı)
- Asıl bloklayıcı: OCA draft-SO kısıtı (kasıtlı) — SO/26-00121 draft iken onaylı-PO artırımı desteklenmez. Transit hatası TR-current bağlam artefaktı (bug değil).
- Çözüm: önce SO satıcıda onaylansın → OUT oluşsun; sonra PO artırımı yalnız-US filtreyle yapılsın.

## Objective
Kullanıcı raporu (2026-11-15, staging): PO/26-00211 satırı N1LBRN20'de adet artırınca company inconsistency hatası: "Inter-warehouse transit>Stock US şirketine aitken Kaynak Konum (Inter-warehouse transit) başka şirkete ait". Kök nedeni veriyle kanıtla.

## Acceptance
- PO/26-00211 + satır kimliği (şirket, state, UoM, fiyat, mevcut miktar)
- İlgili receipt/delivery move'ları + location/location_dest + her birinin company_id'si
- Hangi write hangi move'u hangi lokasyonla kuruyor (purchase_stock _create_or_update_picking vs intercompany sync) + neden şirketler çaprazlanıyor (transit lokasyon şirketleri, with_company/sudo etkisi)
- Hüküm: veri/şirket-yapı sorunu mu, modül bug'ı mı + somut sonraki adım (write gerekiyorsa ÖNCE onay)

## Scope
- Salt-okunur (search_read/psql select). Write/reproduce-write YOK (onaysız). test-matia only, prod'a DOKUNMA, 15'e yazma YOK.

## Execution
- worker: general (staging investigate)
- sessionID: ses_e2065ec4fffen1SCoaLhsfWgsV (general - ic po qty company error, running)
- workspace: main checkout (read-only)
