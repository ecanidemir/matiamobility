---
issue: 1
id: ic-draft-po-edit-propagation
title: Wizard taslak PO + onaylı-PO değişikliğinin SO'ya yayılması
kind: research
status: done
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

## Kapanış (2026-12-14, orchestrator)
- Araştırma kabul; 11-15 kararı ic-so-auto-approve ile uygulanmıştı, ANCAK 2026-11-26 SO→PO yeniden tasarımı (discovery.md "Sirketler arasi transfer SO->PO'ya gecti, wizard silindi") bunu aştı: wizard silindi, karşı PO taslak + elle onay.
- Canlı teyit (staging + prod, salt-okunur): TR/US `sale_auto_validation=False` → güncel tasarımla tutarlı (manuel onay), drift değil.
- Açık aksiyon yok → done.
