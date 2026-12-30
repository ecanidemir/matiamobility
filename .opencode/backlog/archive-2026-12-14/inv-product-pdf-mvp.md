---
id: inv-product-pdf-mvp
title: Ürün kartında tek PDF açma butonu + klasörden toplu yükleme
kind: implementation
status: done
---

## Objective
Her ürün için referans koduyla aynı isimli güncel PDF Odoo server'da; ürün formundaki buton günceli açar. PC klasöründen `KOD.pdf` toplu içe aktarma.

## Acceptance (hepsi staging'de canlı teyitli)
- Buton: 1 eşleşen PDF → doğrudan yeni sekmede açar; eşleşme yoksa gizli (görünürlük = isim eşleşmesi).
- Tekli: Documents Upload (`<default_code>.pdf`); chatter eki de Documents kaydına dönüşür (çekirdek).
- Toplu: `scripts/import_product_pdfs.py` (dry-run varsayılan, `--write`, `--prod`, resume log, checksum-skip, `uploaded/` triyajı, 10MB cap).
- Çift dil EN+TR (`lint_i18n --strict` 0/0). Stored alan YOK (bump'sız view-only'ler manuel -u ile).

## Execution
- Modül: `matiamobility_inventory` (base reddedildi — gerekçe ticket geçmişinde).
- worker: general ses_e07dd2d14ffeDoGJbfNkYTZPr0 — branch `inv-product-pdf-mvp` → 69e5caf (MVP) → ea392bf (review B1/B2/O1-O4) → rebase a0eea96/3fda1d1 → merge+push main.
- reviewer: code-reviewer ses_e07d48cb1ffek43TFJF30RHMS3 — 4 BLOCKING buldu, düzeltmeler onaylandı.
- Yerleşim: buton button-box → Quantity On Hand altına (4ffb040, reviewer APPROVED).
- İsim kuralı: eşleşen varsa çoklu içinde bile doğrudan açar (b9c2103; no-code deliği 3937583 ile kapandı, reviewer APPROVED).
- Klasör triyajı: `--write` başarıları `uploaded/`'a taşır (4975cf9, reviewer APPROVED).
- Final origin main: `de9186e`..`4975cf9` aralığı (sibling merge'lerle birlikte).
- LIVE ACCEPTANCE (user, staging 2026-11-20): buton görünür + doğrudan açar → MVP DONE.
- DECISION (evaluated, rejected): in-Odoo ZIP-upload ekranı — reddedildi (HTTP/timeout+bellek, async yok, ZIP-slip, kod yükü). Dış script kalıcı yol.
- EXE PROMPT FLOW (USER request, DONE 2026-11-20): tek dosya, ini YOK (builder + template silindi); açılışta S/P → klasör (varsayılan exe dizini, sürükle-bırak uyumlu) → kullanıcı → getpass şifre (bellekte, dosyaya/loga yazılmaz); non-TTY fail-closed; URL/DB presetleri koda gömülü (gizli değil); reviewer APPROVED; pushed d6bf22b..b419c95 (origin main, script-only); kullanıcı kendi PC'sinde `pyinstaller` ile derler. ORCHESTRATOR DERLEDİ (şifresiz akış, build için kimlik gerekmez): `scratch/pdf-import-exe/import_product_pdfs.exe` (8.0MB) — çift tıkla, 4 soruya cevap ver, yükler.
- EXE GUI (USER request, DONE 2026-11-20): tkinter pencere (klasör Gözat + Staging/Prod + kullanıcı/şifre + kuru prova + Çalıştır + günlük); thread-safe, şifre bellek-only; reviewer APPROVED; pushed 69fa3bb..8de0fdc. EXE ORCHESTRATOR DERLEDİ: `scratch/pdf-import-exe/import_product_pdfs_gui.exe` (10.6MB). Eski konsol exe kilitli olduğu için yeni adla verildi.

## Open (USER)
- Bulk `--write` gerçek klasörle (Milling/Freze, 83 dosya: dry-run 79 eşleşme + 4 urun-yok görüldü) → Odoo teyidi.
- Prod: Apps Upgrade + prod `--write` (ayrı onay).

## Housekeeping
- WORKSPACE LIFECYCLE (DONE 2026-11-20): `bulk-run`, `exe-build`, `exe-build-gui` removed verified; `inv-product-pdf-(mvp|versioning|prompt|hide-upload|exe-baked)` + `inv-product-pdf-gui` released (branches merged to origin/main, dirs gone, prune clean). `planning-19` is sibling-owned — untouched.
- Kalan kullanıcı adımları: History teyiti → toplu `--write` (Milling/Freze) → Prod Upgrade + prod `--write` (ayrı onay).
