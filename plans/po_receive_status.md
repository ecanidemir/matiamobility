# PO Receive Status — kisa sutun + filtre (plan)

## Amac
PO listesinde cekirdek `purchase.order.receipt_status` (stored: pending/partial/full) kisa etiketlerle gorunsun ve filtre/gruplama calissin. Yeni stored alan YOK (cift hesaplama yok).

## Kapsam
- `matiamobility_purchase`: `models/purchase_order.py` (selection label override), `views/purchase_order_views.xml` (liste optional show + search filtre/group), `i18n/tr.po`, `tests/test_po_receipt_status.py`, `__manifest__.py` bump 19.0.1.9.1 -> 19.0.1.9.2 (main'deki RES 9.1 sonrasi rebase).

## Kapsam disi
- Hesaplama degisikligi YOK (cekirdek `_compute_receipt_status`: qty_received vs product_qty aynen).
- Form gorunumu degismiyor (sadece liste).

## Kabul
- Liste: Receive Status badgeli, varsayilan gorunur.
- Search: Pending / Partial / Received filtreleri + Group By Receive Status.
- EN: Receive Status / Pending / Partial / Received. TR: Teslim Durumu / Bekliyor / Kismi / Alindi.
- `lint_i18n --strict` 0, `check_manifest_bump` temiz.

## Takip: RFQ listesi (2026-11-24, duzeltme: hedef 1366)

- RFQ ekrani KPI kartli dashboard gorunumunu render eder (`purchase.purchase_order_kpis_tree`, 1366) — ayni sutun/filtre oraya eklendi (`view_purchase_rfq_list_receipt_status` + `view_purchase_rfq_search_receipt_status`, bump 9.5). Taslaklarda hucre bos gorunur (cekirdek purchase-disi hesaplamaz).

## Dogrulama (canli fields_get kaniti)
- `purchase.order.receipt_status`: store=True, selection pending/partial/full, string "Receipt Status" (staging MCP 2026-11-24).
- `purchase_stock.purchase_order_view_tree_inherit`: `receipt_status` optional=hide badge (staging arch_db 1416).
- `purchase.purchase_order_view_search` (id 1362): receipt filtresi YOK -> eklenecek.
