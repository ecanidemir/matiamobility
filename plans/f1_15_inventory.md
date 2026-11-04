# F1 — Odoo 15 salt-okunur envanter runbook (matiamobility_base iskeleti için)

> KOŞUL: Bu sorgular **matia oturumunda** koşar (`odoo_matia` MCP, 15 canlı).
> Hepsi salt-okunur (`search_records` / `get_model_fields`). Write YOK.
> Sonuçları bu oturuma yapıştır → `matiamobility_base` XML iskeletine dönüşür.

## 0. Alan doğrulama (önce bunu koş — 15↔19 alan farklarını yakalar)

Her model için `get_model_fields` çağır, aşağıdaki alanların varlığını teyit et:

- `res.company` → `id, name, parent_id, currency_id, partner_id`
- `res.users` → `id, login, active, company_id, company_ids, groups_id`
- `stock.warehouse` → `id, name, code, company_id, lot_stock_id`
- `stock.location` → `id, name, complete_name, usage, location_id, warehouse_id, company_id, active, scrap_location_id, return_location_id`
- `stock.picking.type` → `id, name, code, sequence_code, warehouse_id, company_id, active`
- `stock.route` → `id, name, active` (+ company alanları: `company_id` ve/veya `company_ids` — hangisi varsa)
- `stock.rule` → `id, name, route_id, action, location_src_id, location_dest_id, picking_type_id, company_id`

Eksik/hatalı alan varsa sorguyu düzelt, devam et.

## 1. Şirketler (beklenti: 2 — root + bağımsız)

```
search_records model=res.company, limit=5
fields=[id, name, parent_id, currency_id]
```

## 2. Kullanıcılar (beklenti: 8 aktif; allowed_company_ids deseni)

```
search_records model=res.users, domain=[[active,=,true]], limit=20
fields=[id, login, company_id, company_ids]
```

## 3. Depolar (beklenti: WHTR + WHUS)

```
search_records model=stock.warehouse, limit=10
fields=[id, name, code, company_id, lot_stock_id]
```

## 4. Lokasyonlar (beklenti: 168; Stock/NCR/Spare/Subcontracting ayrımı)

```
search_records model=stock.location, limit=200, order=complete_name
fields=[id, complete_name, usage, location_id, warehouse_id, company_id, active]
```

Sonra gözle grupla: warehouse başına usage dağılımı + NCR/Spare iade lokasyonları.
Not: negatif quant'lı lokasyonlar F0 konusu — burada sadece iskelet.

## 5. Operasyon tipleri (depo başına gelen/giden/iade)

```
search_records model=stock.picking.type, limit=30, order=warehouse_id,id
fields=[id, name, code, sequence_code, warehouse_id, company_id, active]
```

## 6. Rotalar (özellikle route 9 + subcontract akışı)

```
search_records model=stock.route, limit=50
fields=[id, name, active]
```

Ardından `stock.rule` (route 9'un id'si X ise):

```
search_records model=stock.rule, domain=[[route_id,=,X]], limit=30
fields=[id, name, action, location_src_id, location_dest_id, picking_type_id, company_id]
```

## 7. Beklenen özet (göç planı §1 ile çapraz kontrol)

| # | Beklenti |
|---|---|
| company | 2 |
| res.users aktif | 8 |
| warehouse | 2 (WHTR/WHUS) |
| stock.location | 168 |
| operation type | depo başına set |
| route 9 | subcontractor resupply kuralları |

Sayı tutmazsa `docs/discovery.md`'ye not düş (kapanış öncesi fark = F0/F2 kapsamına girer).
