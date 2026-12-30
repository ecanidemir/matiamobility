---
id: qc-ncr-rework-readonly-audit
title: matiamobility_qc NCR ve rework salt-okunur iş-akış denetimi
kind: analysis
status: done
---

## Objective
NCR ve tamir (rework) akışlarının yalnızca akış-tıkanıklığı odağıyla
salt-okunur denetimi: çalışmayan buton/aksiyon, tıkanan akış, yanlış hesap,
kaybolan veri, sessiz başarısızlık, yanıltıcı ekran durumu.
Güvenlik odağı dışında. Kod değişikliği ve DB yazımı YOK.

## Base
- HEAD 25c3e4b88b2e956b268e6bc89d0a389a053ef650 (25c3e4b)
- Manifest 19.0.1.3.366
- Workspace: C:\work\20-projects\odoo\matiamobility (matiamobility_qc temiz; repo genelinde backlog/docs dirty — denetim HEAD kodu üzerinden)

## Execution (2026-12-21 tur-2, HEAD 25c3e4b / 19.0.1.3.366)
- agent: reviewer (x3, paralel, salt-okunur)
- A NCR formu: ses_d685b3279ffeAcOrwrIRlhnpwc — "reviewer - muse-ember-1.1 - qc-ncr-form-audit"
- B Tamir formu+wizard: ses_d685b326effe4o1wWNwpW3GbIK — "reviewer - muse-ember-1.1 - qc-rework-form-audit"
- C Durum/hesap/rol: ses_d685b326dffe5QgWzT4dI7uuGn — "reviewer - muse-ember-1.1 - qc-state-calc-role-audit"
- workspace lifecycle: none (ana checkout, salt-okunur)

## Execution (tur-1, HEAD 856f4e6 / 19.0.1.3.363)
- agent: odoo-reviewer
- sessionID: ses_d68773884ffeVHzH4cJ7ZtFxmj
- session title: odoo-reviewer - NCR/rework read-only audit
- workspace lifecycle: none (ana checkout, salt-okunur)

## Sonuç tur-2 (2026-12-21, HEAD 25c3e4b / 19.0.1.3.366)
- KRİTİK (koşullu): split child Back-to-Draft -> draft cancel edilirse parent sonsuza dek açık kalır (ncr.py:4666-4668 cancelled'ı closed saymıyor; uncancel yok). Zincir: child submitted doğar (ncr_split_wizard.py:555), back-to-draft'ta split istisnası yok (ncr.py:4829-4868), draft Cancel groups'suz (ncr_views.xml:64).
- A1 adayı ÇÜRÜTÜLDÜ: draft'ta damgalı satır düzeltme segregate_move_id'yi düşürür (ncr_line.py:644-690), resubmit yeniden türetir.
- B1 KRİTİK -> MAJOR: removed_lot yanlış ürün lotu (ncr_rework.py:2281) ama sunucuda lot-ürün eşleşme kontrolü yok (ncr_line.py:1028-1050, ncr_rework.py:2138-2164) -> finish patlamaz, yanlış lot verisi child NCR'ye yazılır.
- MAJOR: görünür-buton/sunucu reddi (claimed draft Submit ncr_views.xml:43,93; başkasına atanmış rework Finish/Pick), evidence silme yok, Clear Pick lot'lu üründe patlar, boş stok pick mesajı yalanı, auto satırlarda havuz toplama yok (geç/yanlış hata), consumed-parts Drawing yok, aynı-lot gate (koşullu).
- Önceki .363: B1/B2 düzeltildi; evidence silme + consumed Drawing + pick boş-stok mesajı sürüyor; location-audit ACL menü gate'iyle tutarlı (sorun yok); B7 cancel havuz iddiası kısmen hafifletilmiş (origin_returned_move + _check_ncr_stock), canlı senaryo doğrulanamadı.
- Doğrulanamadı kalanlar: create wizard depo toplam kontrolü, Print içeriği, NCR satır Drawing zinciri, transfer/scrap coverage karışımları, paralel sekme yarışı.
- Kod/DB değişikliği yapılmadı. Workspace lifecycle: none.

## Sonuç (2026-12-21, HEAD 856f4e6f)
- B1 MAJOR kesin: Submit reporter_id'yi koşulsuz submitter'a çeker (ncr.py:4814-4822; docstring 4780-4781 "empty reporter" diyor ama kod koşulsuz). Parent spot-doğruladı.
- B2 MAJOR kesin: Back to Draft yalnız base.group_system (ncr_views.xml:44 + ncr.py:4851); Manager kilitlenir.
- B7 MAJOR-potansiyel: Cancel havuz iddiası kontrolsüz (ncr.py:7670-7733 _make_internal_move); core _action_done davranışı staging senaryosu ile netleşmeli.
- B3/B5 çürütüldü (_compute_x_next_step ncr.py:1471-1608; write() kapıları 2825-3853). B4 MİNÖR'e indi.
- MİNÖRler: create satır-toplamı depo kontrolü (ncr_create_wizard.py:1045-1062), pick boş stok mesajı, evidence silme yok, consumed parts Drawing yok, location audit ACL Manager/Admin only, Quality menüsü group_ncr_user şartı (menu.xml:3-7).
- Kalan doğrulanamadı: plan_auto_consumption içi, scrap coverage kalanı, receipt-flow vendor_return ready_close dalı, manpower içi, rework write() state kontrolü.
- Kod/DB değişikliği yapılmadı. Workspace lifecycle: none.

## Acceptance
- Envanter tablosu (her buton/aksiyon: koşul, zincir, çalışıyor/sorunlu)
- Bulgular önem sırasında, dosya:satır + senaryo + etki + kanıt
- "Sorun bulunamadı" başlıkları için kanıt gerekçesi
- Genel hüküm
