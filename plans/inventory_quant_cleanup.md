# Plan: Bos Quant Satiri Temizleme (inventory 1.0.3, yonetici-only)

## Sorun

Lotsuz sifir quant satirlari UI'dan silinemiyor: `ir.model.access.csv:21`
`stock.quant` icin unlink'i kimseye vermiyor (sadece superuser); web Actions
menusu de bu yuzden Delete cizmiyor. Yoneticinin bagimsiz temizlik yapmasi
gerekiyor (kullanici talebi).

## Cozum (matiamobility_inventory 19.0.1.0.2 -> 1.0.3)

- `models/stock_quant.py` (yeni): `action_cleanup_empty_lines` (@api.model).
  Yalniz SECILI satirlar (`active_ids`): dar domain (takipli + lotsuz +
  paketsiz + sahipsiz + miktar 0/NULL + rezerve 0 + internal/transit).
  Kapsam-disi veya `inventory_quantity_set` olan secili satir atlanir,
  raporda sayilir. Silme `sudo().unlink()`, bildirim doner.
  Tum metinler `_()` + `tr.po`.
- `data/stock_quant_cleanup.xml` (yeni): server action `Clear Empty Lines`,
  binding `stock.quant` list, `group_ids` yalniz `stock.group_stock_manager`,
  tek-satir code (cron deseni). `noupdate="0"`.
- Manifest: version bump + data listesi. `tr.po`: 7 kayit (1 action + 6 code).

## Dogrulama

- Local: py_compile + XML parse + `lint_i18n.py` 0/0 (normal + `--strict`).
- Staging (panel Update now -> inventory 1.0.3 Upgrade): Actions'ta
  `Clear Empty Lines` sadece yoneticide gorunur; bos listede uyari bildirimi;
  lotsuz-sifir uretip silme teyidi; sayimi bekleyen satir atlanir.
- Not: 2932 zaten backend'den silindi (kullaniciya raporlandi); staging'de
  dogrulama icin gerekirse yeni lotsuz satir uretilip temizlenir.
- Prod: staging GECER olmadan Upgrade YOK (stored alan yok).
