---
id: ic-so-edit-reminder
title: SO değişince PO hatırlatması (chatter uyarısı, non-blocking)
kind: implementation
status: done
---

## Prod DONE (GEÇER, KULLANICI ONAYLI)
- Yedek 01a1e0e8 complete; -u exit 0; installed 19.0.1.2.2; log 0 ERROR. Hatırlatma kodu prod'da kurulu.

## Objective
Kullanıcı isteği (2026-11-16): SO satırı değişince (miktar/fiyat/ürün/yeni satır) kullanıcıyı uyaran, PO'nun orantılı güncellenmesi gerektiğini hatırlatan non-blocking chatter notu. Otomasyon YOK, bloklama YOK.

## Acceptance
- auto_purchase_line_id'li SO satırında qty/price/product değişimi veya yeni satır → SO chatter'ına PO linkli hatırlatma mesajı (tek mesaj, spam yok)
- PO→SO yönüne dokunulmaz (zaten otomatik). Çift-dil (EN + tr.po). lint strict 0
- Staging teyidi; prod Upgrade ayrı onaylı

## Scope
- matiamobility_intercompany only (sale.order.line write override, chatter-only). State/guard/değer değişimi YOK. Stored alan YOK.

## Execution
- worker: general (reminder implement)
- sessionID: ses_e1f38206cffeaP0srr7DIb70yg (general - ic reminder implement, DONE + blocking fix: 21/21 stub, lint 0/0, push yok)
- reviewer: ses_e1f329291ffej3exeOHxBXPKTA (code-reviewer - ic reminder review, DONE: MERGEABLE, staging -u + manuel akış şart)
- Entegrasyon DONE (main 4add32d, push yeşil).
- Staging DONE (3/3: PO editinde sessizlik+yayılım, SO editinde tek mesaj+oto-yazı yok, yeni satırda hatırlatma; cleanup temiz).
- Prod Upgrade (KULLANICI ONAYLI): worker atanacak
