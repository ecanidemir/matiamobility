---
id: qc-repair-form-group-button-shift
title: Tamir formu kayması — grup içindeki Drawing butonu alanları yarım satır kaydırıyor
kind: implementation
status: done
module: matiamobility_qc
---

## Objective
Repair Job formunda (`matiamobility_qc/views/ncr_rework_views.xml`, `view_ncr_rework_form`)
sağ gruptaki `<button name="action_open_product_pdf">` grup içinde tek hücre kaplıyor;
label+field çiftleri yarım satır kayıyor (Quantity etiketi değer hücresinde, 3.00 etiketsiz
sol üstte, Unit/Lot/Technician/Labor etiket-değerleri kaymış — kullanıcı ekran görüntüsü
WHUS/NCR/26-00029-R1, 2026-12-19).

## Acceptance
- Drawing butonu grup dışına taşındı (emsal: `views/qc_views.xml:46-49` div içi buton,
  `matiamobility_inventory/views/product_template_views.xml:9-25` grup-dışı buton).
- `has_product_pdf` gizli alanı da grup dışına alındı (görünmez alan + buton grup hücresi kaplamaz).
- Buton PDF yokken gizli (`invisible="not has_product_pdf"` aynen), varken görünür ve çalışır.
- Sağ grup: Product / Quantity / Unit / Lot-Serial / Technician / Labor Duration etiket-değer
  hizası doğru; buton varken de yokken de kayma yok.
- Liste ve Consumed Parts satırlarındaki Drawing butonları (list içinde, doğru) DEĞİŞMEZ.
- Manifest bump: matiamobility_qc 19.0.1.3.266 -> 19.0.1.3.267 (aynı commit).
- Yeni kullanıcı metni YOK -> tr.po beklenen değişmez; `python scripts/lint_i18n.py --strict` 0 hata.
- XML parse + ilgili py_compile temiz.

## Execution
- worker: general, sessionID ses_d704cb907ffe8zd3w45rjLNuMp (repair form grup-buton kayması düzeltmesi)
- reviewer: code-reviewer, sessionID ses_d704c154cffeXCGo0CkuzmyLNq (bağımsız review, pending)
- kanıt (parent, 2026-12-19): XML parse OK; py_compile manifest OK;
  `lint_i18n.py --strict` 0 hata/0 uyarı (9 modül); grep: form Drawing butonu L59,
  `</group>` L56 sonrası; liste butonları L12/L90/L97 yerinde.
- workspace: main checkout C:\work\20-projects\odoo\matiamobility (sıralı tek iş; mevcut
  kirli backlog/docs değişiklikleri korunur, yalnız view + manifest editlenir)
- starting revision: 60f6cc2

## Outcome (2026-12-19)
- Review: code-reviewer ses_d704c154cffeXCGo0CkuzmyLNq — approve-with-notes, 0 bloklayıcı.
  (Reviewer shell yetkisi reddedildi; parse/lint kanıtı parent koşusuna dayanıyor.)
- Commit 1974f7c `[FIX] matiamobility_qc: move Drawing button out of repair form group`
  (pre-commit: lint_i18n 0/0 + bump OK) -> push origin main (kullanıcı onaylı).
- Manifest 19.0.1.3.266 -> 19.0.1.3.267.

## Next
- Staging: bump'li qc otomatik upgrade olur; PDF'li + PDF'siz üründe tamir formu görsel kontrolü kullanıcıda.
- Prod: Apps > Matia QC > Upgrade (manuel).

## Staging uygulama notu (2026-12-19, kullanıcı "hala değişmedi" bildirimi sonrası)
- Teyit: staging `ir.module.module` 19.0.1.3.266'da kalmış, DB view eskiydi;
  disk kodu 267 idi (webhook pull yapmış, `-u` yapmamış — bkz. hafıza #92 deseni).
- Uygulama: SSH ile `runuser -u odoo ... -u matiamobility_qc --stop-after-init --no-http`
  exit=0, ardından cloudpepper `restart_instance`.
- Doğrulama: staging latest_version=19.0.1.3.267; DB arch_db'de buton grup dışında.
- Kullanıcıda kalan: sayfada Ctrl+F5 ile görsel kontrol.
