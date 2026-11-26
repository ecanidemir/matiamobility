# pp-04 OCA bind teklifi — UYGULANMADI (orchestrator onayı bekler)

Tarih: 2026-11-26 | Bilet: pp-04-fatura-duzeltme-akis

## Teklif (5. OCA modülü)

- Kaynak: https://github.com/OCA/purchase-workflow, dal `19.0`,
  `dirs=['purchase_stock_price_unit_sync']`
- Pin (2026-11-26 `__manifest__.py` ham okuma): sürüm `19.0.1.0.0`,
  lisans `AGPL-3`, `depends: ['purchase_stock']` (çekirdekte kurulu).
- Olgunluk: Beta (README rozeti). Davranış: PO satır yazımında DONE
  hareketin `price_unit` değerini eşitler; fatura→PO köprüsü bu biletin
  `action_apply_bill_price` metodudur (OCA yalnız receipt senkronlar).
- Lisans uyumu: AGPL-3 ↔ modül AGPL-3 (mevcut 4 bind ile aynı sınıf).

## Prosedür (`docs/thirdparty.md` aynen)

1. CloudPepper `attach_git_addons` (public repo; App-erişim sorunu yok —
   önceki blokaj private `matiamobility` reposunaydi).
2. `dirs` filtresi: yalnız `purchase_stock_price_unit_sync`.
3. Önce staging (`test-matia`) kur → görsel onay → prod.
4. `docs/thirdparty.md` pin tablosuna yeni satır (aşağıda).

## `thirdparty.md` diff önerisi (yeni satır)

| OCA modülü (instance'a 5. modül bağlı, `purchase-workflow`) | https://github.com/OCA/purchase-workflow, dal `19.0`, `dirs=['purchase_stock_price_unit_sync']` | dal takibi + manuel pull; sürüm: 19.0.1.0.0 (2026-11-26) | AGPL-3 |

## Neden uygulanmadı

Instance config değişikliği staging pull'u etkiler (bilet talimatı:
bu turda SADECE plan + kod tarafı; uygulama orchestrator onayı ister).
