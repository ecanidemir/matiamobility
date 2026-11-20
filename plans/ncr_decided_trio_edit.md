# NCR: Şiddet / Tedarikçi Bağlantılı / Tedarikçi her açık durumda düzenlenebilir

Tarih: 2026-11-21 · Modül: `matiamobility_qc` · Durum: uygulanıyor

## Neden

Kullanıcı (admin, staging) `WHTR/NCR/26-00080` testinde: NCR `decided` (split) durumdayken
`supplier_related = no` ve `vendor_id` boştu; bu iki alan karar sonrası kilitli olduğu için
düzeltemedi. Bölme sihirbazında "Tedarikçiye İade" miktarı girince sunucu doğru şekilde
"Tedarikçi seçilmedi" dedi, ama tedarikçiyi NCR üzerinde de seçemediği için akış sıkıştı.

Karar (kullanıcı): admin/manager için bu alanlar **her açık durumda** düzenlenebilir olmalı;
admin zaten `_is_ncr_manager_or_admin()` ile manager sayılıyor (`x_is_ncr_manager` = True).

## Kapsam

1. `models/ncr.py` — faz kilidi: `decided` durumunda da NCR Manager/sysadmin
   `{"severity", "supplier_related", "vendor_id"}` üçlüsünü yazabilir (dar muafiyet;
   `submitted` davranışı aynen korunur, raportör kuralı değişmez, `closed`/`cancelled`
   tam kilitli kalır). Tutarlılık kapıları (`_check_supplier_vendor`) aynen çalışır.
2. `views/ncr_views.xml` — üç alanın `readonly` koşulu: kapalı/iptal dışındaki tüm durumlarda
   manager/admin düzenleyebilir (`state in ('closed','cancelled')` veya raportör ise readonly).
3. `wizards/ncr_split_wizard_views.xml` — Tedarikçi alanı, iade dağıtımı varken
   (`x_has_vendor_return`) zorunlu görünür; sunucu guard'ı (mevcut) son sözü söyler.

## Kabul kriterleri

- `decided` NCR'de manager/admin `severity`, `supplier_related`, `vendor_id` yazabilir; raportör yazamaz.
- `closed`/`cancelled` NCR'de aynı üçlü hâlâ yazılamaz (değişmezlik korunur).
- `supplier_related = yes` + `vendor_id` boş bırakılamaz (mevcut tutarlılık kapısı).
- Bölme sihirbazında iade miktarı varken Tedarikçi boşsa doğrulama daha erken ve anlaşılır olur.

## Testler

- `test_manager_can_fix_severity_and_supplier_after_decision`
- `test_reporter_cannot_fix_supplier_after_submit` (mevcut davranışın korunması)

## Kapılar

`py_compile`, XML parse, `python scripts/lint_i18n.py --strict` (yeni metin yoksa `tr.po`
değişmez), `python scripts/check_manifest_bump.py` (sadece Python/view → bump zorunlu değil,
ama staging `-u` için bump verilecek), CI `odoo19-tests/test`.
