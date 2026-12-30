---
id: qc-ncr-full-audit
title: matiamobility_qc NCR sistemi salt-okunur tam denetim
kind: verification
status: done
---

## Objective
NCR sisteminin her buton/alan/stat aksiyonunu; JS gate -> wizard -> sunucu metodu -> write() kapıları; rol yetkisi (Reporter/Manager/Admin/Teknisyen/Depo), durum makinesi (draft->submitted->decided->closed, re-decide/split), stok+kapanış zinciri, ölü yüzeyler ve EN/TR çeviri açısından dosya:satır kanıtıyla denetle.

## Acceptance
- Envanter tablosu (çalışıyor/sorunlu)
- Bulgular önem sırasına göre: Konum dosya:satır, Senaryo (rol+durum+adım), Etki, KRİTİK/MAJOR/MİNÖR
- "Sorun yok" denilen her alan için 1 cümle kanıtlı gerekçe; testle pinli davranışlar işaretli
- Genel hüküm: olduğu gibi kullanılır mı, önce hangisi düzeltilmeli

## Execution
- Workspace: C:\work\20-projects\odoo\matiamobility (salt-okunur, değişiklik YOK)
- Base SHA: af76b19
- Agent: odoo-reviewer / opencode-go/muse-ember-1.1#max
- SessionID: ses_d688dc811ffeDaNKBfUD4txZgE (odoo-reviewer - muse-ember-1.1 - qc-ncr-full-audit)
- Next: child raporu -> parent spot-doğrulama -> nihai rapor

## Outcome (2026-12-21)
- Child 2 tur raporu + parent spot-doğrulama tamam. KRİTİK-1 (teknisyen ACL) ve KRİTİK-2 (Close belge kurtarma) kod+test kanıtıyla KAPANDI. Kalan tek MAJOR adayı: claim'li draft submit anında reporter devri (ncr.py:3908-3912, docstring'de bilinçli tasarım beyanı var — ürün kararı teyidi gerekli).
- Parent spot: ncr.py:1591-1599, 3521-3547, 3908-3912, 5807-5868, 2066-2081; ncr_rework.py:545-556; ACL csv:17-18,61; tr.po:755,794,1767. location_audit ölü yüzey DEĞİL (views/menu.xml:11 menü girişi).
- lint_i18n (parent koştu): 0 hata, 5 uyarı (test fixture msgid'leri).
- Doğrulanamadı kalanlar: _check_state_requirements L4149+ dal gövdesi, rework.line _execute gövdesi, is_trusted_migration gövdesi, canlı grup üyelikleri.
