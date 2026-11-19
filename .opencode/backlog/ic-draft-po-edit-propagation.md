---
issue: 1
id: ic-draft-po-edit-propagation
title: Wizard taslak PO + onaylı-PO değişikliğinin SO'ya yayılması
kind: research
status: in-progress
---

## Objective
Kullanıcı isteği (2026-11-15): wizard PO'yu onaylı değil taslak açsın (miktar/fiyat/ürün değişebilir); onaylı PO değişince bağlı SO da güncellensin. OCA 19.0'un yayma kuralları + wizard değişim kapsamını çıkar. Kod değişimi YOK.

## Acceptance
- OCA purchase_sale_inter_company'da PO-değişikliği→SO-yayma yolları ve koşulları (draft-SO'ya yayılır mı, onaylı-SO kilit mesajı hangi koşulda)
- Wizard'ın bugünkü confirm adımı ve taslağa çekmenin etki listesi (chatter/owner/currency/v2 kuralı)
- Tasarım: taslak-PO akışı + onaylı-PO edit yayılımı (varsa OCA davranışıyla, yoksa custom kapsamı) + SO-onaylıyken editte beklenen davranış
- Önceki qty-hata soruşturmasıyla (ic-po-qty-company-error) ilişki notu

## Scope
- Repo-only + salt-okunur. Write/kod değişimi YOK. prod/15'e DOKUNMA.

## Araştırma SONUCU (2026-11-15, worker kanıtlı, HEAD e2c7fc1)
- Wizard taslağa çekme küçük iş (confirm satırı + chatter/view metni); OCA hook'u draft'ta susar, onayda SO bir kez final değerlerle açılır.
- OCA yayma: SADECE miktar→miktar, SADECE SO onaylıyken. Taslak-SO'da miktar bile yayılmaz (kilit mesajı = senin hatan); fiyat/ürün HİÇBİR state'te PO→SO yayılmaz (tek otomatik yol ters: SO onayı→PO fiyat).
## Karar (2026-11-15, kullanıcı): PO onaylı açılmaya devam + SO da ONAYLI açılsın (sync direkt çalışsın). Wizard taslak fikri KAPANDI (uygulanmayacak).
- next: SO otomatik-onay yapılandırması → ic-so-auto-approve
