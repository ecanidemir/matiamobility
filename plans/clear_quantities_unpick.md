# Clear Quantities also unpicks (matiamobility_inventory)

## Amac
`Miktarlari Sifirla` (`action_clear_done_quantities`) yalniz `quantity` sifirliyordu,
`picked` (`Toplandi`) tikini birakiyordu. Staging `WHTR/RES/26-00385` kaniti:
23/23 acik satir `quantity=0` + `picked=true` + 0 `move_line` iken buton no-op
gorunuyor ve cekirdek `show_check_availability` (`all(m.picked)`) yuzunden
`Uygunluk Kontrolu` gizli kaliyor. Buton picked'i de temizlemeli.

## Kapsam
- `matiamobility_inventory/models/stock_picking.py`: acik satirlarda
  `quantity=0` + `picked=False` (inverse satir tiklerini de temizler).
  `done`/`cancel` satirlara dokunulmaz, rezervasyona dokunulmaz.
- `matiamobility_inventory/tests/test_clear_quantities.py`: yeni test.
- Schema/view/metinsel degisiklik YOK -> manifest bump YOK, `tr.po` degisikligi YOK.

## Dogrulama (canli)
- `stock.move.picked`: store=True, readonly=False (`fields_get`).
- Cekirdek `_compute_show_check_availability`:
  `state not in (confirmed,waiting,assigned)` -> False;
  `all(m.picked or qty==done)` -> False (`stock_picking.py:985`).
- Cekirdek view: `action_assign invisible="not show_check_availability"`
  (`stock_picking_views.xml:118`).
- Cekirdek `picked` field: `optional="hide"`, TR karsiligi `Toplandi`
  (`stock_picking_views.xml:309`, `stock/i18n/tr.po`).

## Kabul
- `Miktarlari Sifirla` sonrasi acik satirlar `quantity=0` + `picked=False`.
- `done`/`cancel` satirlar degismez.
- `lint_i18n --strict` 0, `check_manifest_bump` temiz, yeni test yesil.
