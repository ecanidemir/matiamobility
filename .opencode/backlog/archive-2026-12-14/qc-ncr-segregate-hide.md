---
id: qc-ncr-segregate-hide
title: Segregate sekmesini gizle (mantik aynen durur)
kind: implementation
status: done
---

## Execution
- worker: general (Segregate sekmesini gizleme)
- sessionID: ses_df61bc5deffe3BDu5tl8sMe9NY
- base SHA: 0cd6e7b
- delivery commits: 3d12f99 + 24ee574 (invisible konvansiyonu)
- ara: BLOKLU raporu (containment yalniz gizli sekmede) -> kullanıcı teyidi (stoksuz NCR yok) ile devam
- reviewer: odoo-reviewer, sessionID ses_df6126907ffeDJUlIXdCrgHtmF — BLOKLAYICI YOK
- kabul edilmiş risk: stoksuz NCR açılırsa Decide'da kalıcı kilit; kurtarma RPC/sayfayı geri açma (discovery'de kalıcı not)
- CI: 45251943382 YEŞİL -> main fast-forward 0cd6e7b..24ee574, push edildi; dal silindi
- next: staging otomatik -u sonrası kullanıcı teyidi; sonra prod Apps Upgrade (ayrı onaylı). Kod: DONE.

## Objective
"2. Segregate" sayfasi formdan gizleniyor; model alanlari, otomatik ayirma mantigi (`_segregate_stock`, Submit'te ayirma), `segregated` bayragi ve karar/kapanis kapilari aynen calismaya devam ediyor. Kullanici karari: "sadece sekme gizlensin".

## Scope
- SADECE `matiamobility_qc/views/ncr_views.xml` (Segregate `page` gizlenir/kaldirilir; sekme numaralari impact isindeki siraya uyar) + `__manifest__.py` (view icin bump) + kesif girdisi.
- Model/python degisikligi YOK (gerekirse sifir).

## Acceptance
- Formda Segregate sayfasi gorunmuyor; diger sekmeler 1. Report, 2. Decide, 3. Impact & Notifications, 4. Repair, 5. Close sirali.
- Kritik teyit (raporda kanitli): containment etiketleri/notu erisilebilir kaliyor (eger yalniz gizlenen sekmede idiyse worker ERKEN rapor edip Report sekmesine tasima onerir ve ONAY bekler - kafasina gore tasima YOK); Submit'te otomatik ayirma + decide/close segregation kontrolleri eskisi gibi calisiyor.
- Yeni kullanici metni beklenmiyor (`tr.po` degisikligi gerekmez; gerekirse EN+TR eklenir).
- `lint_i18n --strict` 0/0, XML parse OK, `check_manifest_bump` temiz.
- Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.

## Dependencies
- EN SON kosar (qc-ncr-impact-tab sonrasi; sekme numaralari netlesmis olur). Tek satirlik view isi; onceki islerin uzerine rebase.
