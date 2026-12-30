---
id: qc-ncr-notify-statuses
title: NCR bildirim kurallarına tüm ara durumlar + awaiting_decision maili
kind: implementation
status: done
module: matiamobility_qc
---

## Objective
WHUS/NCR/26-00030'da tamir bitip kayıt "Awaiting Decision" olunca kimseye mail/to-do gitmiyordu (kök neden: `_mirror_rework_verification` bildirim çağırmıyor; notify stage'leri yalnız submit/decide/close/rework_assign). Kullanıcı: bu duruma bildirim eklenmesini VE var olan her durum/ara durumun Notification Rules sayfasına (prod action-574, `matiamobility.ncr.notify.rule`) satır olarak eklenmesini istiyor; mail'i oradan kendisi aktif edecek.

## Acceptance
- Her execution_status değeri (14) + cancelled için notify rule satırı sayfada görünür (isim EN, tr.po TR).
- awaiting_decision geçişinde kurala göre mail/to-do üretilir; decider/manager bilgilendirilir.
- submit/decide/close/rework_assign mevcut davranışında çift mail yok, gerileme yok.
- Yeni stage'ler varsayılanı: send_email kapalı (kullanıcı sayfadan açacak); awaiting_decision hariç (kullanıcı onayı burada: mail aktif varsayılan).
- Tests + lint_i18n --strict 0 hata; manifest bump; bağımsız review.

## Execution
- explore: ses_d417a3bceffeH9vGLJHJht3jQf DONE. Bulgular: 14 execution_status (ready_to_close + in_execution ölü/ulaşılamaz); bildirim eksik geçişleri: cancel, back_to_draft, re-decide, rework finish (mirror), picking transferred/returned, scrap scrapped, children_closed.
- worktree: C:\Users\enes\.local\share\opencode\worktree\9311e7\qc-ncr-notify-statuses, branch ticket/qc-ncr-notify-statuses @77a3679 (origin/main), qc 19.0.1.3.524 → .525.

## Tasarım kararları (orchestrator, 2026-12-29)
- Yeni stage'ler: 14 execution_status (label "Execution: …") + cancel + back_to_draft = 16 satır data/ncr_notify_rules.xml'e (noupdate=1).
- Kural modeline `to_decider` Boolean eklenir; `_notify_stage`'de decider_id dalı.
- Varsayılanlar: hepsi active, send_email=False; YALNIZ awaiting_decision send_email=True + to_managers/to_decider/to_reporter=True. Diğerlerinde explore tablosundaki alıcı bayrakları.
- Kanca: `_notify_exec_change(old,new)` helper + NcrNotify.write() snapshot/compare; rework create/write snapshot; picking/scrap hook snapshot (stock_picking _notify_decision_transfer/_notify_receipt_return, stock_scrap do_scrap sonrası compute). Trusted migration sessiz; context `ncr_exec_notify_suppress` ile decide/redecide/close tx içinde write-seviyesi atlanır, final durum metot sonunda tek seferde helper ile ateşlenir (decide maili ile çift yok: awaiting_* varsayılan mail kapalı).
- action_redecide sonuna `_notify_stage("decide")`; action_cancel sonuna `cancel`; action_back_to_draft sonuna `back_to_draft`; autoclose öncesi parent children_closed ise `children_closed` stage'i.
- _notify_texts yeni stage'leri kapsar (KeyError yok).

- implementasyon: general ses_d4178c043ffemLam2LODZYx8EF 2 tur + taze general ses_d417775b6ffejNdZpnIsQOcjRS 1 tur keşif-only durdu (kod değişikliği yok) — desen memory #98, worker-launch-failed. **Parent-takeover** (2026-12-29): uygulama parent'ta worktree'de; review bağımsız reviewer'a.
- parent-takeover uygulama DONE: commit 28dfc65 (10 dosya, +1044/-28), hook yeşil (lint_i18n 0 hata/5 eski uyarı, check_manifest_bump OK). Ek: grouped tek mail (mail.message direct-create; message_post notify=False 19'da geçersiz parametre — core 19.0 kaynağıyla doğrulandı) + Description computed alanı/sütunları (kullanıcı isteği).
- review: odoo-reviewer ses_d4172d63dffeoVnLiWv37rlQ2q DONE. 1 engelleyici (to_decider deploy penceresi UndefinedColumn) + opsiyoneller. Düzeltmeler amend ile 642b6a4'e (.526): savepoint'li to_decider okuma, manuel split-close'ta children_closed, test güçlendirme (decider assert, redecide determinizm). Kabul edilen riskler: rework_assign suppress teorik çift mail (bugün operator'sız), snapshot fallback sessiz (güvenli yön), picking/scrap canlı testi staging manuel kontrolde.
- takip incelemesi DONE (engelleyici kalmadı, target f03f941). Push onayı alındı → main'e pushlandı.
- CI .527 (52389682594) yeni testlerde 3 hata buldu: _notify_link_html karışık-model union (rework/scrap maili hiç gitmiyordu) + recipient_ids eksik → FIX .528 8f296ee, reviewer onayladı.
- CI .528/.529: tek kalan hata awaiting_decision decider assert'i. Kök neden (.530 DECIDERDBG + staging probu): CI decider'ı süper kullanıcı uid1, DB'de active=False → filtered("active") düşürüyor. Kod doğru, test düzeltildi.
- Kullanıcı kararı (tasarım): event satırları + otomatik TR/US şirket filtresi + Send Email kolonu kalkar (aktif=mail). Uygulandı: commit 993d508 (.531) → amend 656f0d3 (.532, send_email help güncellendi) pushlandı; prod .524/4 kural doğrulandı (satırlar .532 upgrade'inde inaktif oluşacak; staging satırları önceden oluştuğu için aktif kalır — yalnız test ortamı).
- Kullanıcı kararı 2 (hatırlatma): durumu değişmeyen NCR'a tekrar mail — günlük cron, ilk reminder_days günde bir, sonra her reminder_days günde tekrar; süre kural satırında "Remind Every (days)" kolonu (default 3, olay bazında değişir). Uygulandı: commit c296f91 (.533, lokal) — reviewer'da; last_reminder_date alanı + _cron_status_reminders + ir.cron kaydı + test.

## Next
DONE (2026-12-29): main'e pushlandı — son commit 4d287be (.541). CI .541: notify testlerinin tamamı yeşil (genel run failure önceden var olan supplier_xml/badge-refresh baseline). Staging .541 installed + cron aktif; staging'de 15 yeni satır inaktif hizalandı. Prod .524: kullanıcı Apps upgrade yapınca satırlar inaktif (awaiting_decision aktif) oluşacak. Worktree: git metadata kaldırıldı, branch ticket/qc-ncr-notify-statuses origin/main tipinde (4d287be) korundu; dizin kalıntısı (%LOCALAPPDATA%\opencode\worktree\9311e7\qc-ncr-notify-statuses) silme politikası nedeniyle kaldı — manuel silinebilir, içerik main ile aynı.
- FOLLOW-UP (.572, ce43aab): staging'de yalnız 5 olay görünüyordu — 15 yeni satır active=False ile gizliydi ve Active alanı sayfada yoktu. mail_enabled alanı eklendi: satırlar görünür kalır, mail anahtarı Mail Enabled kolonu (yeni 15 kapalı, awaiting_decision + eski 4 açık). CI .572 notify testleri yeşil; staging .572 + 15 satır active=True/mail_enabled=False hizalandı (20 görünür doğrulandı). Prod hâlâ kullanıcı upgrade'ini bekliyor (satırlar doğru varsayılanlarla oluşacak). Worktree qc-ncr-notify-enabled: git metadata kaldırıldı, branch korundu; dizin kalıntısı silme izni nedeniyle kaldı (elle silinebilir).
