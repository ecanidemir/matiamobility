---
id: qc-repair-form-simplify
title: Tamir formu sadeleştirme — bölüm sırası, BOM referansı, silme ikonu
kind: implementation
status: done
module: matiamobility_qc
---

## Objective
Kullanıcı geri bildirimi (2026-12-19, görsel düzeldi): form daha sade/anlaşılır olsun;
çalışmayan/hata eğilimli yerler denetlensin; özellikle Consumed Parts doğrulanmalı;
satırlardaki silme (çöp kutusu) ikonu anlamsız.

## Denetim bulguları (parent, kod + canlı staging kayit 3)
1. Silme ikonu: consumption listesinde `create="0"` var, `delete` yok. Reporter ACL
   unlink=0 (ir.model.access.csv L22) -> ikona tıklamak yetki hatası yoluna çıkar;
   manager unlink=1 -> BOM'dan ön-doldurulmuş satır kalıcı silinir, UI'dan geri
   eklenemez (satırlar yalnız karar/wizard ile oluşur, model create() BOM zorunlu).
   Finish silinen satırı sessizce "tüketilmedi" sayar. -> `delete="0"` (repo emsali
   ncr_views.xml L426-471 readonly listeler).
2. `bom_qty` alanı var (compute, _compute_bom_qty) ama view'da yok: operatör BOM baz
   miktarını göremiyor (canlı: 15 satırda baz 1-8, Changed hepsi 0). -> readonly
   `bom_qty` kolonu. Etiket "BOM Quantity" tr.po'da mevcut (L5440), yeni metin yok.
3. Bölüm sırası karışık: Verification, iş bitmeden doldurulması gereken Consumed
   Parts'tan ÖNCE geliyor; üstüne "Bill of Materials" separator + çıplak bom_name
   alanı + "Consumed Parts" separator = tek liste için 3 başlık. -> Sıra:
   Instructions -> Work -> Consumed Parts (tek separator; bom_name etiketli satır
   altında) -> Verification -> Repaired Lot (sonuç bilgisi en sonda).
4. `removed_mode` miktarsız satırda da düzenlenebilir; oysa _check_complete (L1606-20)
   miktarsız satırda removed_mode doluysa Finish'i hatayla kesiyor. -> satırda
   `readonly="product_uom_qty == 0"` (miktar girilince açılır).
5. Çalıştığı doğrulananlar (değişiklik yok): Forecast butonu (metot L1153, test var),
   Drawing butonları, lot/source domain zinciri, _check_complete/_execute/Finish
   korumaları, JS yalnız NCR sekmesi satırlarına dokunuyor.
6. Kapsam dışı not: `labor_hours` alan adı "hours" ama etiketi "(min)" — stored alan
   rename riski nedeniyle dokunulmadı.

## Acceptance
- delete="0" consumption listesinde; bom_qty readonly kolonu var; removed_mode
  miktarsız satırda readonly.
- Bölüm sırası: Instructions, Work, Consumed Parts, Verification, Repaired Lot.
  "Bill of Materials" separator kalktı; bom_name satırı kaldı.
- Yeni kullanıcı metni yok -> tr.po değişmez; lint_i18n --strict 0.
- Manifest bump 19.0.1.3.267 -> 19.0.1.3.268 aynı committe.
- XML parse temiz; liste kolonları: product, bom_qty, Drawing, Forecast,
  source, lot, qty, available, uom, removed_mode.

## Execution
- worker: general, sessionID ses_d703dcb51ffegNW80Rc2wGaBR1
- workspace: main checkout, starting revision 1974f7c (HEAD o sırada 3d988a8'e ilerlemişti; hedef 2 dosya iki revizyon arasında birebir aynı, parent teyitli)
- parent kanıt: XML parse OK; worker: lint_i18n --strict 0/0, py_compile OK
- reviewer: code-reviewer, sessionID ses_d703d40fcffefjd7SpO2m3SQxI (pending)

## Next
Worker -> review -> commit (parent) -> push onayı kullanıcıda -> staging -u manuel
(kanıtlı desen #92) -> Ctrl+F5 görsel kontrol.

## Outcome (2026-12-19)
- Review: code-reviewer ses_d703d40fcffefjd7SpO2m3SQxI approve-with-notes, 0 bloklayıcı.
  Önerdiği removed_mode sertleştirmesi (`readonly="product_uom_qty == 0 and not removed_mode"`)
  uygulandı, reviewer follow-up ile confirm-ok dedi.
- Commit 6b5a51d `[IMP] matiamobility_qc: simplify repair job form sections and consumed parts`
  (pre-commit lint 0/0 + bump OK) -> push origin main (kullanıcı onaylı).
- Manifest 19.0.1.3.267 -> 19.0.1.3.268.
- Staging: disk pull (~30sn) -> `-u matiamobility_qc` ilk deneme serialization hatası
  (exit 255, concurrent update), tekrar exit=0 -> restart_instance -> doğrulama:
  latest_version 19.0.1.3.268; arch_db'de delete="0" + bom_qty var, "Bill of Materials"
  separator yok, Verification consumption_ids'den sonra.
- Kullanıcıda kalan: Ctrl+F5 görsel kontrol. Prod: Apps > Matia QC > Upgrade (manuel).
