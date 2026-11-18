---
id: qc-qc-mandatory-gate
title: QC bitmeden gelen irsaliye + MO uret/kapat onayi bloklansin
kind: implementation
status: done
---

## Objective
Plani olan urunde QC kontrolu bitmeden (Gecti/Sartli Gecti) gelen irsaliye onaylanamasin ve MO uretim/kapanis yapilamasin. Kontrol hic acilmamissa da bloklar (QC'ye yonlendirir). Mudur muafiyeti iz birakir.

## Acceptance (kullanici kilitli 18.11)
- Kapi noktalari: gelen irsaliye Onayla (button_validate) + MO Uret/Kapat (produce/close).
- Gecer hukum: Gecti + Sartli Gecti (Kaldi gecemez; taviz kaydi sart).
- Plani olup QC kaydi hic acilmamissa: blok + QC'ye yonlendiren somut mesaj.
- Mudur muafiyeti: manager gecer (chatter'da muafiyet izi + sebep).
- Kapsam disi: giden irsaliye (bu is degil), plansiz urun (kapi yok).
- Server-side + RPC bypass kapali; somut UserError (hangi urun/satir, ne eksik).
- Deadlock guvencesi: muafiyet + mesaj yonlendirmesi; kilit senaryolari matriste.
- Kapilar: fields_get/canli kaynak + lint strict 0/0 + py_compile + XML parse; review BLOKLAYICI YOK; push/staging -u ayri onayli. Staging `-u` + rollback'li veya manuel matris.
- Commit SADECE bu isin dosyalari.

## Execution
- base: (baslarken guncel main)
- OTOMATIK MOD (18.11): buton entegre oldu (1.3.135) -> kuyruk ACILDI; version 1.3.136
- worker: (baslatiliyor)
- reviewer: code-reviewer (BLOKLAYICI YOK 18.11; takip-isleri ayri: MO-not sirasi, miktar, execution-doc filtresi)
- 18.11 STAGING GECER (1.3.136, otomatik mod): push ab5fa53..a350134 (remote = a350134); disk 1.3.136; -u exit 0; DB installed, servis active
- CANLI DOGRULAMA: gate fonksiyonlari yuklu (picking+MO); aktif plan 0 -> WHTR/IN/26-00198'de kapi dormant-GECER (plansiz=kapisiz, tasarim geregi); True-dali plan importundan sonra test edilecek (kullanici biliyor: 0 plan)
- KALAN: takip-isleri biletleri + prod Upgrade (onay bekler)
