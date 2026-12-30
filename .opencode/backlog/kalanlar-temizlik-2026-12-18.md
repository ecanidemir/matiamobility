---
id: kalanlar-temizlik-2026-12-18
title: Isaretli kalanlar - matiamobility (16,17,18,19,20)
kind: implementation
status: done
---

## Objective
Kullanici onayli liste (2026-12-18) matia kismi:
16 orchestrator.md havuzu learnings talimatiyla (GPT yasak / muse-ember-1.1)
guncelle, 17 .cc-safety-net doldur veya kaldir, 18 skills-lock<->disk uyumu,
19 pyrightconfig include'a matiamobility_sale, 20 bump kurali her kod
degisikligine genislet.

## Acceptance
- 16: `.opencode/orchestrator.md` havuzlari learnings.md'deki guncel
  talimatla uyumlu (alt agentlar opencode-go/muse-ember-1.1).
- 17: `.cc-safety-net/` karari - bos/off overrides kaldirilir veya gercek
  kurallar yazilir; gerekce commit mesajinda.
- 18: skills-lock.json diskle uyumlu: diskteki modul-gelistirme local kayit
  olarak eklenir; lock'ta olup diskte olmayan 4 skill (ai-vibe-slides,
  dtg-base, payment-integration, writing-skills) icin ya kurulum ya stale
  kayit temizligi + gerekce.
- 19: pyrightconfig.json include'a matiamobility_sale eklenir.
- 20: `.agents/rules.md` bump paragrafi her kod/asset degisikliginde bump'a
  genisletilir; `scripts/check_manifest_bump.py` kapsami da ayni genislikte
  (modul altinda .py/.xml/.js/.css/.scss/.csv).
- Akis: `.agents/workflows/dev_flow.md` bolum 5 (qc-* dali -> wait_ci yesili
  -> --ff-only merge -> main push -> main CI izleme).

## Execution
- Worker B (general) / ses_d76399253ffejWSvtxqWT6Q3YZ: qc-kalanlar dali
  (suruyor; dev_flow akisi: qc push -> wait_ci -> ff merge -> main).
- Teslim (koordinator kaniti): maddeler 16/18/19/20 `c1447a9` ile main'de;
  madde 17 kasitli off-override oldugu dogrulandi, klasor HEAD icerigiyle
  aynen korundu (silme geri alindi). Review BLOCKER'lari (worktree manifest
  okuma + fail-open git) fix-forward `861f55c`+`6aafca3` ile kapatildi;
  takip incelemesi BLOCKER yok. CI: dal 50526525421 + main 50526946640
  success (koordinator API ile teyit etti). Yerel dallar silindi; remote
  qc-kalanlar/qc-bump-kapi-fix dallari safety-net blokesi nedeniyle kullanici
  eliyle silinmeli. Acik takip: dev_flow.md metin hizalamasi (dosya kirliydi),
  pre-commit hook python-yoksa exit-0 davranisi. Bu status flipi commit'siz
  birakildi (paylasimli checkout, paralel oturumun 60f6cc2 commit'i ustunde).
