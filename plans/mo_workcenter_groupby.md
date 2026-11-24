# MO Work Center Group By

## Amac
Uretim Emirleri (MO) listesinde Work Center'a gore Group By. BOM'lar tek operasyonlu (kullanicin teyidi), MO basina tek workcenter varsayimi gecerli.

## Olcu (canli, staging)
- `mrp.production.workorder_ids`: One2many -> `mrp.workorder`, store, searchable.
- `mrp.workorder.workcenter_id`: Many2one -> `mrp.workcenter`, required, store, searchable. `sequence` integer store.
- `mrp.production.workcenter_id`: Many2one -> `mrp.workcenter` ama store=False, searchable=False (core filtrede `filter_domain=[('workorder_ids.workcenter_id', 'ilike', self)]` ile arama yapar, Group By yapamaz).
- Core search `mrp.view_mrp_production_filter`: `<group>` icinde Product/Status/Material Availability/Date group_by'lar var, Work Center group_by YOK.
- Core list `mrp.mrp_production_tree_view` (type=list): `bom_id` kolonu var, workcenter kolonu YOK.
- Sonuc: stored hesap alani sart. Isim cakismamasi icin `matia_workcenter_id` (core `workcenter_id` store=False ile cakismaz).

## Kapsam (SADECE matiamobility_manufacturing)
- `models/mrp_production.py`: YENI stored `matia_workcenter_id` (compute ilk workorder'in workcenter'i, `sequence,id` sirali; bos MO -> False).
- `views/mrp_production_views.xml`: liste kolon (`bom_id` sonrasi, `optional="show"`) + search `groupby_matia_workcenter` filtresi (`status` sonrasi).
- `i18n/tr.po`: alan + help + view occurrence (EN kaynak, TR karsilik).
- `__manifest__.py`: 19.0.1.2.71 -> 19.0.1.2.72 (stored alan -> bump sart).
- `tests/test_mo_workcenter.py`: compute (bos/tekli/sirali) + `_read_group` gruplanabilirlik.

## Kapsam disi
- Multi-operasyon dagilimi (her center'da tekrar gosterme) istenmedi.
- Work Orders ekrani degismiyor; MO formuna kolon eklenmiyor.
- Rapor/pivot degisikligi yok.

## Kabul
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, py_compile + XML parse temiz.
- CI yesili -> staging otomatik `-u` sonrasi MO listesinde Work Center kolonu + Group By > Work Center calisir, tek operasyonlu MO dogru grupta.
