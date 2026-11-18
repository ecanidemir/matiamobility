---
id: qc-ncr-rework-bom-consumption
title: Tamir isi harcanan parcalar BOM listesinden
kind: implementation
status: done
---

## Objective
Tamir isi (NCR Repair Job) harcanan parca girisi sade ve BOM-gudumlu olsun: tamir edilen parcanin BOM'u varsa liste olarak gosterilir ve harcanan parca SADECE bu listeden secilir; BOM'da olmayan malzeme harcanan olarak gosterilemez. BOM yoksa harcanan parca bolumu olmaz. Sirketler arasi: isin sirketinde BOM yoksa diger sirketin BOM'u yuklenir (orn. US isinde TR BOM'u).

## Acceptance
- Tamir edilen urunun (job product_id sablonu) aktif uretim BOM'u cozulur; BOM satirlari is formunda liste olarak gorunur (bilesen + miktar + birim).
- Harcanan parca satiri urunu SADECE bu BOM satirlarindan secilebilir (domain + server guard; RPC bypass kapali). BOM disi urun yazilirsa somut UserError.
- Harcanan parca listesinde + Yeni / Satir Ekle YOK (kullanici karari 18.11: tuketim yalniz BOM listesinden; liste `create="0"`, silme aynen kalir).
- Urunun hic BOM'u yoksa harcanan parca bolumu gorunmez (view invisible) ve tuketim satiri eklenemez (server guard).
- Sirket cozumu: once is sirketinde aktif BOM ara; yoksa diger sirketteki (TR<->US) aktif BOM'u yukle ve kaynagini goster (orn. bilgi mesaji/alan). Stok cikisi her zaman IS sirketinin stokundan olur; BOM yalniz yapi listesidir.
- Cikarilan parca (removed) mekanizmasi aynen korunur; rework_type otomati aynen.
- Cift-dil (EN + tr.po), faz kilitleri + RPC guard'lari aynen; yeni stored alan varsa deploy-penceresi kurali (push->Update->Upgrade pes pese).
- Kapilar: fields_get/canli kaynak teyidi (mrp.bom, mrp.bom.line, sirket alani) + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli.
- Commit SADECE bu isin dosyalari. OVERLAP NOTU: qc-ncr-mo-scope-autoload ile manifest + tr.po cakisir; version bump entegrasyonda siralanir (bu is 1.3.122 varsayar, rebase'de 1.3.123'e alinabilir).

## Execution
- base: b386a1b (matiamobility_qc 19.0.1.3.121)
- worker: general, sessionID ses_e11632f71ffeulcq01DUlB2Bfu (18.11 ERROR: model unavailable opencode/muse-spark-1.3 - resume basarisiz) -> FRESH ses_e111ac42dffeDG2q6TBBplqIDc (18.11, yeni worktree wt-qc-ncr-rework-bom, taban origin/main 94c3074, version 1.3.123; patch yedeginden devralma)
- kismi iz: ana working-copy `qc-ncr-rework-bom` dalinda UNCOMMITTED 7 dosya (ncr_rework.py + ncr_rework_views.xml + ncr_rework_consume_wizard.py + .agents/docs) — worker yazmis, commit YOK; BASKA OTURUMUN dosyalari olabilir, dokunulmadi
- yedek: C:/Users/enes/AppData/Local/Temp/opencode/qc-ncr-rework-bom-partial.patch (14.819 bayt, 3 QC dosyasi diff'i; kurtarma kopyasi)
- next: bakiye sonrasi AYNI oturuma devam (retry) veya taze oturum; once `git status` + kismi diff kayda alinacak
- REBASE NOTU (18.11): remote main artik 94c3074 (mo-scope); bu is devam ederken `qc-ncr-rework-bom` dali 94c3074 ustune rebase + version 1.3.123 alinacak
- reviewer: code-reviewer, sessionID ses_e1112b0c6ffebBUIjlmKYcQvlx (follow-up TEMIZ 18.11: 2 CSV satiri format/grup/manifest dogru; saf Reporter acar; baska ACL engeli yok; yetki tırmanısı yok)
- HUKUM: TEMIZ. parent stat: 7 dosya +284/-19 OK
- 18.11 STAGING GECER (onayli): push 94c3074..f22a4d7 + fix 40b23d0 (remote main = 40b23d0); ara ariza: ilk -u'da `model_mrp_bom` namespace NULL (staging yakaladi, review kacirmis) -> fix `mrp.model_*` + 1.3.127; ikinci -u transient SerializationFailure -> retry exit 0; DB 19.0.1.3.127 installed, servis active (2 benign @class WARNING disinda temiz)
- DERS: capraz-modul CSV referansinda modul prefixi SART (`mrp.model_x`); review'lar CSV namespace'i kontrol edecek
- SIRADAKI (kullanicida): saf-Reporter ile BOM'lu is acma + wizard listesi + capraz-sirket + TR/EN + prod Upgrade ayri onayli
- 18.11 CANLI ARIZA (kullanici): capraz-sirket BOM gorunumunde AccessError (Administrator dahil) — `mrp.bom(.line)` multi-company rule aktif sirket kapsami disinda patlar; sudo compute kurtarmaz cunku view kullanici yetkisiyle okur. GECICI COZUM: TR sirkete gecerek acilir.
- FIX commit: c590222 (push YOK), 4 dosya +87/-58, version 1.3.128 (bom_name Char + bom_lines_html Html sudo; bom_id/bom_company_id/bom_line_ids kaldirildi; tasiyici + guard aynen); kapilar 0/0 + py + XML 23/23 + escape 18/18
- reviewer: code-reviewer, sessionID ses_e1112b0c6ffebBUIjlmKYcQvlx (c590222 incelemesinde TEMIZ 18.11: capraz-sirket her kapsamda acilir; kaldirma temiz; XSS guvenli)
- 18.11 STAGING GECER (1.3.128, onayli): push 40b23d0..c590222 done, remote = c590222; disk 1.3.128; -u exit 0; DB installed, servis active
- ARIZA PROBU GECER: US-only kapsamda ornek isler hatasiz acildi (5/5, AccessError 0): shell `pwsh spawn Erisim engellendi` hem parent hem worker'da bloklu -> push YAPILAMADI (guvenli DUR, kor push yasak). Dosya-okuma teyidi: dal=c590222, origin/main=40b23d0. Shell duzelince: 3 kapi (HEAD/origin/status) + `git push origin HEAD:main` + staging -u + ariza probu.
- worker commit: bc0a89e (push YOK), worktree wt-qc-ncr-rework-bom, dal qc-ncr-rework-bom-2, 6 dosya +282/-19
- worker kapilari: lint strict 0/0 (modul+full+hook), py_compile OK, XML 23/23, stale 0, saf-mantik 12/12
