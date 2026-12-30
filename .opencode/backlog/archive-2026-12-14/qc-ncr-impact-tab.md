---
id: qc-ncr-impact-tab
title: Impact ayri sekme + Yes/No bayraklar + Risk tasima + Close kapi
kind: implementation
status: done
---

## Execution
- worker: general (Impact sekmesi + Yes/No + Risk)
- sessionID: ses_df7156ebaffeYXOHFwJS8lrvVI
- base SHA: cfd57b5
- delivery commits: 9789194 + 02dc75a (rapor `== 'yes'` + JS ipucu) + 284041d (stale metinler) + 12f3f3e (test bypass teşhisi) + 0cd6e7b (mesaj sırası)
- reviewer: odoo-reviewer, sessionID ses_df62bf941ffe7R7X9NOQnkYB7g — 1 BLOKLAYICI (stale intro) kapandı; polish 3/4/6 defer
- CI: 45247367907 KIRMIZI (6) -> 45248511277 KIRMIZI (1) -> 45249137623 YEŞİL -> main fast-forward cfd57b5..0cd6e7b, push edildi; dal silindi
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.

## Objective
Decide 2. sekme olur; Impact & Notifications Decide icinden cikarilip 3. sekme olur (sonrasi Repair 4., Close 5.). Tum checkbox bayraklar Yes/No secimine doner (ilk acilista bos; Yes de No da karardir); karar islemlerinden sonra bu sekme tamamlanmadan NCR kapanamaz. `Risk Assessment` Decide'den kaldirilip bu sekmenin standart zorunlu alani olur.

## Scope
- `matiamobility_qc/views/ncr_views.xml` (sekme sirasi + Impact sayfasi duzeni; Segregate sayfasi bu iste DEGISTIRILMEZ - ayri is)
- `matiamobility_qc/models/ncr.py` (bayrak alanlari Boolean -> Yes/No Selection + migration, faz kilitleri, `_check_state_requirements` close kapi: Impact tamamlanmadan Close BLOK)
- Wizard degisikligi YOK (Decide popup bu sekmenin alanlarini sormaz).
- `i18n/tr.po` (yeni secenekler EN+TR, `#. module:` + `#:` occurrence), `__manifest__.py` (bump: schema degisikligi var).

## Acceptance
- Sekme sirasi: 1. Report, 2. Decide, 3. Impact & Notifications, 4. Repair, 5. Close (Segregate gizleme ayri iste).
- Kapsanan bayraklar (worker `fields_get` ile kesinlestirir, en az): Delivered Product Affected, Advisory Notice Required, Customer Notification Required, Vendor/External Party Notified, CAPA adayi. Tumu bos-baslar, Yes/No secimi zorunlu; bagli detay alanlari (Delivery Impact, Advisory Ref/No-Reason, Customer Notify Date, supplier notify date/channel/note, CAPA Ref) mevcut kosullarla aynen istenir.
- Risk Assessment Impact sekmesinde zorunlu alan; Close onu bosken bloklar; Decide aninda istenmez.
- Karar kaydedilmis ama Impact eksik NCR'de Close bloklanir (net mesaj, TR/EN); Impact tamamsa eski akis aynen kapanir.
- Boolean->Selection migration: mevcut True/False degerleri yes/no'ya tasinir, NULL'lar bos kalir (Close kapi eski kayitlarda da gecerli olur).
- `lint_i18n --strict` 0/0, py_compile + XML parse OK, `check_manifest_bump` temiz, yeni testler CI'da yesil.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Dependencies
- qc-ncr-decide-popup SONRASI kosar (risk alani model tasimasi bu iste; wizard temizligi onceki iste). SIRALI, paralel YOK.
- qc-ncr-segregate-hide bu isten SONRA (sekme numaralari bu isle netlesir).
