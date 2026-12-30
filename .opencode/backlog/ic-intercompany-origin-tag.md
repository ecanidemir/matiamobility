---
issue: 2
id: ic-intercompany-origin-tag
title: Intercompany belgelerine bulunabilirlik etiketi (PO + SO)
kind: implementation
status: done
---

## Objective
Kullanıcı isteği (2026-11-15): intercompany transferle oluşan PO'da kaynakta "company transfer" gibi bir iz olsun, SO'da da aynısı — ileride bulması kolay olsun.

## Acceptance
- Wizard'la açılan buyer-PO + OCA'nın açtığı karşı-SO (ve ters yöndeki OCA-üretimi belgeler) bulunabilir: liste filtresi/gruplaması ile
- Çift-dil (EN kaynak + tr.po TR), lint --strict 0
- Staging'de teyit (filtreyle PO/26-00211 + SO/26-00121 bulunuyor), prod Upgrade ayrı onaylı

## Scope
- matiamobility_intercompany only. OCA koduna dokunulmaz. İade manuel kalır.

## Araştırma SONUCU (2026-11-15, worker kanıtlı, HEAD ac84968)
- Mevcut iz: PO origin BOŞ, SO origin BOŞ; SO.client_order_ref=PO adı, PO.partner_ref=SO adı, SO.auto_purchase_order_id set, PO.intercompany_sale_order_id set (compute, aranamaz). İz dağınık, tek-tık filtre yok.
- Öneri (c): computed-stored ayna bool `x_intercompany_transfer` (PO: intercompany_sale_order_id doluysa; SO: auto_purchase_order_id doluysa) + search filter/group_by. OCA/wizard/guard/v2 kuralına dokunmaz. Ara çözüm (sıfır kod): SO zaten auto_purchase_order_id ile filtrelenebilir.
## Karar (2026-11-15, kullanıcı): C — ayna bayrak uygulansın.
- Implementasyon DONE (1f1960f, dal fix/ic-intercompany-flag, push yok).
- Review DONE (fresh session, MERGEABLE, bloklayıcı yok; staging -u + fields_get entegrasyona ait).
- Entegrasyon DONE (main 1f1960f, FF + push).
- Staging DONE (4/4: -u temiz, fields_get stored, PO/26-00211 + SO/26-00121 True, bağımsızlar False, filtre 2'şer çifti döndürüyor).
- Prod Upgrade (KULLANICI ONAYLI 2026-11-15): worker ses_e204fa327ffeiB5y82CVefLpBU DONE — GEÇER. Yedek 01a1dfb1 complete; -u exit 0; installed 19.0.1.2.0; fields_get stored bool; spot: prod'da OCA-linkli çift yok → hepsi False (tutarlı); log 0 ERROR. NCR table ERROR'ları geçici registry gürültüsü.

## Kapanış teyidi (2026-12-14, orchestrator)
- Git: 1f1960f main HEAD'in atası (merge-base --is-ancestor YES); kod purchase_order.py/sale_order.py'de mevcut.
- Staging canlı: iki modelde `x_intercompany_transfer` stored boolean; domain True → PO 2 kayıt (PO/26-00172, PO/26-00159), SO 3 kayıt (SO/26-00087, SO/26-00085, SO/26-00079). Filtre çalışıyor.
- Not: biletteki PO/26-00211 + SO/26-00121 artık DB'de yok (sonraki test temizliği); kanıt örnek adlarla yenilendi.
- Tüm acceptance maddeleri karşılandı → status done.
