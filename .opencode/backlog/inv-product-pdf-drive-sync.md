---
id: inv-product-pdf-drive-sync
title: "[DRAFT] Drive klasöründen canlı PDF kullanımı spike"
kind: research
status: done
---

## Objective
[Spekülatif / committed kapsam DIŞI] Google Drive canlı bağlantıyla ürün PDF'lerinin Odoo'dan "otomatik kullanılması" isteğinin maliyet/riskini netleştir.

## Acceptance
- Seçenek karşılaştırması (Drive API periyodik çekme / yerel klasör+cron / klasör-kaynak + manuel içe aktarma).
- Canlı senkron onaylanmadan implementasyona geçilmez.

## Notes
- V1 önerisi değişmedi: Drive klasörü kaynak, içe aktarma scripti Odoo'ya kopyalar; canlı link önerilmez.

## Araştırma sonucu (2026-12-14, salt-okunur)
Mevcut mekanizma: ürün PDF'i `product.document` (product.template) binary satırı, ad `<default_code>.pdf`; aynı adlı yeni sürüm eskisini `active=False` arşivler (sürüm geçmişi); yükleme/değiştirme/silme Settings yöneticisi kapılı; açılış `ir.attachment` URL'i ile. Toplu içe aktarma hazır: `scripts/import_product_pdfs.py` (yerel klasör KOD.pdf -> product.document, çakışmada STEM-1, log/sha1 ile yeniden başlatılabilir).

Seçenek karşılaştırması:
- **A) Drive API periyodik çekme (cron):** Artı: Drive tek doğruluk kaynağı, otomatik. Eksi: servis hesabı/OAuth secret yönetimi, `google-api-python-client` harici bağımlılığı (manifest `external_dependencies` + sunucu pip'i), sunucudan dış ağ, Changes API ile artımlı senkron, kota/limit ve yarıda kalan işin idempotency'si, cron ile admin formunun aynı sürüm zincirine eşzamanlı yazma riski, audit izinde cron kullanıcısı. Maliyet: yüksek. Risk: orta-yüksek.
- **B) Yerel klasör + cron:** Artı: harici API/secret yok, mevcut importer döngüsü aynen, logdaki sha1 ile idempotent; Drive masaüstü senkronu klasörü zaten sağlıyorsa etki aynı. Eksi: sunucuda klasör mount'u (NFS/SMB) ve izin, mount düşerse sessiz atlama riski. Maliyet: düşük-orta. Risk: düşük.
- **C) Klasör-kaynak + manuel içe aktarma (mevcut V1):** Artı: sıfır runtime bağımlılığı, operatör kontrollü ve denetlenebilir, script hazır. Eksi: gecikme/operatör işi. Maliyet: düşük. Risk: düşük.
- **Canlı link (her açılışta Drive'dan):** ÖNERİLMEZ - sürüm geçmişi/arşiv devre dışı, çevrimdışı/kesinti anında PDF açılmaz, Drive erişimi Odoo'ya bağımlı olur.

Öneri: B (Drive masaüstü senkronu klasörü sağlıyorsa), aksi halde C. A yalnız canlı senkron gerçekten istenirse ve secret/pip altyapısı onaylanırsa. Uygulama YAPILMADI - bilet kuralı gereği canlı senkron onayı olmadan implementasyona geçilmez; spekülatif kapsam dışı kalır.
