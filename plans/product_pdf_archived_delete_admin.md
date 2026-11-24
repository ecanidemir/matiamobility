# Archived PDF delete — admin only (matiamobility_inventory)

- **Amaç:** `product.document` arşivli (active=False) ürün PDF'lerini yalnız admin (`base.group_system`) silebilsin. Şu an `_check_pdf_history_readonly` herkesi (admin dahil) blokluyor.
- **Kapsam:** SADECE `models/product_document.py` + `i18n/tr.po` + `tests/test_product_pdf.py` + manifest bump. View değişikliği YOK (history liste/form aynen `create=0/delete=0` kalır; silme RPC/standart Documents üzerinden admin ile yapılır).
- **Etkilenen modül:** `matiamobility_inventory` 19.0.1.2.12 -> 19.0.1.2.13.
- **Davranış:**
  - `unlink`: `_check_product_pdf_admin()` kalır, `_check_pdf_history_readonly()` kalkar. Admin aktif+arşivli ürün PDF'ini silebilir; non-admin her durumda `AccessError` alır.
  - `write`: `_check_pdf_history_readonly()` aynen kalır (admin bile arşivli satırı değiştiremez / `active=True` ile geri alamaz).
  - Mesaj güncellendi: arşiv satırı write denemesinde "cannot be changed or restored ... Only Settings administrators can delete archived versions."
- **Kapsam-dışı (bilerek):** ürün-dışı `product.document` satırları (zaten admin şartı yok, aynen geçer); restore-in-place (V1'de yok, istek de yok); UI butonu (istenmedi).
- **Doğrulama (şüpheli API yok):** yeni alan/API yok; kullanılan alanlar (`active`, `res_model`, `res_id`, `type`, `name`, `mimetype`) mevcut kodda zaten var ve canlı `fields_get` ile doğrulanmıştı. Yeni test: admin-arşiv-silme geçer, admin-arşiv-write bloklanır (`UserError`), non-admin-arşiv-silme bloklanır (`AccessError`).
- **Kabul:** `python scripts/lint_i18n.py --strict` 0/0, `python scripts/check_manifest_bump.py` temiz, `py_compile` OK. Stok hareketi YOK, 15'e yazma YOK, prod'a dokunulmadı.
