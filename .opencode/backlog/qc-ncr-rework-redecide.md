---
id: qc-ncr-rework-redecide
title: Tamir sonrasi ayni NCR'da yeniden karar
kind: implementation
status: done
---

## Objective
Tamir (rework) karari sonrasi ayni NCR'da yeniden karar verilebilsin: hurda, stoga iade, tedarikciye iade veya tekrar tamir. Harcanan malzeme + iscilik gecmis olarak kalir; yeni karar kalan parcaya uygulanir.

## Acceptance (kullanici kilitli 18.11)
- Ayni NCR'da yeniden karar (kapat + takip NCR YOK): NCR decided kalir, karar degisir; karar damgasi + chatter izi tutulur, faz kilitleri korunur.
- Donulebilen kararlar: hurda + stoga iade + tedarikciye iade + tekrar tamir (tum kararlar).
- Gecmis kalir: tuketilen parcalar + iscilik + bitmis isler tarihce; yeni karar yalniz kalan miktara uygulanir, tuketim geri alinmaz. Malzemeli tamirde karar degisimi BLOKLANMAZ.
- Server guard'lar + RPC bypass kapali; decided->decided gecisi yalniz manager + acik-dogrulama sarti (tasarim worker'da netlesir: tum isler done/cancelled + verdict girilmis olmali).
- Cift-dil (EN + tr.po); close/icra kapilari yeni karara gore calisir (hurda/stok/iade/tamir).
- Kapilar: fields_get/canli kaynak + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli. Stok testi rollback'li veya staging manuel teyitli.
- Commit SADECE bu isin dosyalari. OVERLAP NOTU: mo-scope + rework-bom ile manifest + tr.po cakisir; version siralamasi entegrasyonda (bu is 1.3.122 varsayar, rebase'de siradaki numaraya alinir). models/ncr.py karar blogu bu isin; ncr_rework.py tuketim alani rework-bom isinin — capraz dosyaya dokunma YOK.

## Execution
- base: b386a1b (matiamobility_qc 19.0.1.3.121)
- worker: general, sessionID ses_e1160bc34ffenD0yQPeHnUS8PT (18.11 ERROR) -> FRESH ses_e111a961fffen3DthCkmlPTbFp (18.11, worktree matiamobility-wt-redecide origin/main 94c3074'e alinacak, version 1.3.124)
- worktree: C:/work/20-projects/odoo/matiamobility-wt-redecide (origin/main 94c3074 resetli)
- commit: 181da12 (push YOK), 8 dosya +931/-1, version 1.3.124; ncr_rework.py tuketim alanina dokunulmadi
- worker kapilari: lint 0/0 (8 modul+hook), py_compile + XML 23/23 temiz, stale 0 silme, fields_get'li
- reviewer: code-reviewer, sessionID ses_e1103c04fffebhEs3G6cGTIgDD (RED 18.11: BLOKLAYICI = rework->rework kendini blokluyor (round-temizligi karar-write'tan once); 3/4 hedef saglam; POLISH 5 madde ertelendi)
- DUZELTME iade (ayni oturum, 18.11): sira degisimi (kontrol -> karar-write -> round-temizle -> is-ac); amend 1.3.124; POLISH'lere dokunma YOK
- reviewer 2. tur TEMIZ (18.11): bloklayici kapandi, 3 hedef etkilenmemis, push engeli yok
- SYNC round-1 TAMAM (94ac354 + e8a12b2, kapilar yesil); duplicate-stop: ses_e10d70241 repoya dokunmadan durdu (teyitli)
- SYNC round-2 TAMAM (450be06 + 249f896, 1.3.129, kapilar yesil)
- 18.11 STAGING GECER (1.3.129, onayli): push c590222..249f896 done (remote = 249f896); disk 1.3.129; -u exit 0 (benign WARNING); DB installed, servis active
- SIRADAKI (kullanicida): 4-hedef manuel matris (ozellikle rework->rework: tur+1, yeni isler, Close) + prod Upgrade ayri onayli
- 18.11 STAGING MATRIS GECER (otomatik mod, rollback'li prob, iz YOK): A rework->rework (round 1->2, verdict temizlendi, R2 is acti) + B scrap (taslak hurda draft) + C vendor_return (vendor + SUP yes) + D return_stock (kaydedildi); eksik-girdi guard'lari da spesifik mesajla calisti
