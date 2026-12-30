---
id: sale-so-price-apply
title: SO fiyatlarını ürün satış fiyatına ve fiyat listesine aktar butonu
kind: implementation
status: done
---

## Objective
Sale order formuna buton ekle: onay penceresinde gösterilen tüm ürün satırlarının SO fiyatlarını (a) ürünün satış fiyatına (`product.template.list_price`, SO para biriminden hedef para birimine kur ile çevirerek) ve (b) SO'nun fiyat listesine ürün bazlı sabit fiyat kuralı olarak (`product.pricelist.item`, compute_price=fixed) aktar.

## Kullanıcı kararları (2026-12-18)
- Hedef: ikisi de (satış fiyatı + fiyat listesi kuralı)
- Kapsam: tüm ürün satırları (yalnız kuralı olmayanlar değil)
- Para birimi: kur ile çevir (satış fiyatı için); pricelist kuralı SO pricelist para biriminde olduğu gibi yazılır
- Görünürlük: draft + confirmed SO; onay penceresi ile

## Acceptance
- Buton draft ve sale durumundaki SO formunda görünür; diğer durumlarda görünmez.
- Onay penceresi aktarılacak ürünleri (ürün, SO fiyatı, hesaplanan satış fiyatı) listeler; kullanıcı onaylarsa yazma gerçekleşir, vazgeçerse hiçbir şey değişmez.
- Onay sonrası: her ürün şablonunun `list_price` değeri kur çevrimi uygulanarak güncellenir; SO pricelist'inde ürüne ait (tarihsiz/aktif) sabit fiyat kuralı yoksa oluşturulur, varsa `fixed_price` güncellenir. Aynı ürün SO'da birden çok satırda farklı fiyatlarla varsa çakışma kullanıcıya bildirilir (sessizce son satır kazanmaz).
- Pricelist yoksa (SO pricelist_id boş) veya satırda ürün yoksa (downpayment/section/note) o satır atlanır; pricelist yokluğu yazmayı bloklamaz, satış fiyatı yine aktarılır ve sonuç mesajında belirtilir.
- Çok varyantlı şablonlarda varyant fiyat farkı satış fiyatına yansıtılırken dikkat edilir: tek varyant dışı davranış testle sabitlenir ve onay penceresinde belirtilir (bkz. tasarım notu).
- EN kaynak metin + `i18n/tr.po` TR karşılıkları eksiksiz; `python scripts/lint_i18n.py --strict` 0 hata.
- TransactionCase testleri: satış fiyatı çevrimi, pricelist kuralı oluştur/güncelle, çakışan satır, pricelist'siz SO, indirimli satır (etkili fiyat) durumlarını kapsar; CI test job'ında koşar.

## fields_get kanıtı (staging test-matia, 2026-12-18)
- sale.order: state, pricelist_id, currency_id, order_line, date_order, company_id — mevcut
- sale.order.line: product_id, price_unit, discount, product_uom_qty, product_uom_id, is_downpayment, display_type, product_template_id — mevcut
- product.template: list_price (Float, Sales Price, stored=True), currency_id (compute, readonly), product_variant_ids/count — mevcut
- product.product: list_price store=False (compute) — yazılacak alan template.list_price
- product.pricelist.item: pricelist_id, applied_on, product_tmpl_id, product_id, categ_id, compute_price, fixed_price, base, min_quantity, date_start/end — mevcut
- Staging pricelistleri: id=4 "Price List" USD (company_id boş), id=3 "Pricelist TRY", id=1 USD/Matia US, id=2 TRY/TR şirketi

## Execution
- Workspace: ../wt-so-price-apply (branch qc-so-price-apply, taban ff38771) — active
- Worker: general / opencode-go/muse-ember-1.1 / ses_d76bc4e93ffe49567r7tHvon6t (kullanıcı talimatı: her zaman Ember, GPT yok; önceki GPT worker ses_d76bd9031 iptal edildi, artefakt yok)
- Not: start-orchestrator-loop API hatası verdi (session lookup path); loop kurulamadı, iş bloklanmadı.
- Implementer teslimi: commit `aa682c948f4942795a2e9d009f1eaf89b1fab7c0` (15 dosya, taban ff38771); yerel kanıt: py_compile 8 .py ok, XML parse ok, lint_i18n --strict 0 hata/0 uyarı (9 modül); Odoo testleri yerelde koşulmadı (CI koşacak).
- Reviewer: code-reviewer / muse-ember-1.1 / ses_d76b9a7bcffemEy9YZUgfFKwK0 — incelenen revizyon aa682c9. Sonuç: bloklayıcı YOK; 4 önemli + 4 küçük bulgu.
- Bulgu disposition: 8 bulgunun tamamı düzeltilecek (1 pricelist para birimi görünümü, 2 apply'da taze hesap+uyuşmazlık reddi, 3 eksik test dalları, 4 test kurulumu sağlamlığı, 5 etiketli çakışma mesajı, 6 boş apply reddi, 7 çoklu pricelist kuralı, 8 wizard ACL unlink=0). Simplification önerisi (çift çakışma mantığı refactor) davranış riski nedeniyle bu turda atlandı.
- Corrective review (d447197): 8 bulgunun 7'si KAPANDI; bulgu 4 kur guard'ı ile kısmen kapandı (şirket para birimi mutate'i kaldı — CI `--without-demo` taze DB'de journal item olmadığından düşük risk, kabul edildi). Yeni bulgular: Y1 bloklayıcı (dozen xmlid `uom.product_uom_dozen` olmalı), Y2 `_format_amount` 0-ondalık, Y3 pricelistsiz çakışma mesajı + downpayment test sadakati, Y4 boş-apply testi yok. Y1-Y4 düzeltilecek.
- Kapanış review (031df2d): Y1-Y4 KAPANDI, yeni kusur yok. Reviewer hükmü: bloklayıcı yok, CI'a hazır. Son commit `031df2dddbba88f94f87188a87802f5be8249f70`.
- DURDURULDU (2026-12-18, kullanıcı talebi): worker oturumu interrupt edildi, durum cancelled. Worktree temiz, HEAD hâlâ ff38771 — kod/commit/plan üretildiğine dair kanıt yok, yarım iş bırakılmadı.
- MODEL TALİMATI (2026-12-18, kullanıcı): GPT modelleri KULLANILMAYACAK; her zaman Muse Ember (`opencode-go/muse-ember-1.1`) ile devam edilir. Implementer ve reviewer bu modelle başlatılır; orchestrator.md'deki diğer modeller bu bilette devre dışı.

## Delivery kanıtı
- Dal CI: run 50303179339 (qc-so-price-apply @ 031df2d) — success.
- Main merge: fast-forward ff38771 → 031df2d, push origin main; main CI run 50303909361 — test ✓ planning ✓ lint-report ✓ (3/3 success). 13 TransactionCase testi test job'ında koştu ve geçti.
- Review özeti: ilk review 4 önemli+4 küçük; corrective sonrası 1 bloklayıcı (dozen xmlid) + 3 küçük; kapanış review'da hepsi KAPANDI, bloklayıcı yok.
- Kabul edilen kalıntı: test setUpClass şirket para birimi mutate'i (CI --without-demo taze DB'de düşük risk).

## Workspace durumu
- `../wt-so-price-apply`: RETAINED — temiz status'e rağmen `git worktree remove` Permission denied (bilinen orphan deseni; implementer+reviewer oturumları ana checkout'a taşındı, move doğrulandı). Dal `qc-so-price-apply` @ 031df2d local+remote korundu (worktree kalkmadan dal silinmez). Sonraki oturumda remove + `git branch -d` + `git push origin --delete` tekrar denenmeli.
- Orchestrator loop: start/stop API hatası (session lookup path) — loop hiç kurulmadı, durdurulacak bir şey yok.
- Fix worktree `../wt-sale-manifest-fix`: remove Permission denied ile kaldı (orphan deseni, içerik main'de 99cd07b). Dal `qc-sale-manifest-fix` local+remote korundu; sonraki oturumda temizlik tekrar denenmeli.
- `../wt-sale-tmpl-col` da aynı desenle retained (içerik main'de 720c5bf); dal `qc-sale-tmpl-col-fix` korundu.
- Hata kaydı: `log_error` ile errors-log.md'ye işlendi (manifest-docstring literal_eval).

## Ek kayıt — manifest docstring hatası (prod'da görünmüyordu)
- Kök neden: `__manifest__.py` başındaki docstring, Odoo'nun `ast.literal_eval` (eval modu) parse'ını bozuyor; `Manifest._from_path` sessizce atlıyordu → modül update_list'te hiç oluşmadı, CI'da da kurulamayıp testler boşuna yeşil kaldı (ilk main CI hükmü bu yüzden geçersizdi).
- Fix dalı `qc-sale-manifest-fix`: docstring kaldırıldı + version 19.0.1.0.1 (8f113a7); varyant testi alan düzeltmeleri (258d4b5, b0ace74, 3f61e28, 1ad9c9d, 7be2f4b); üretim düzeltmesi: varyant farkı `lst_price - list_price` (dc82e74 — 19'da `list_price` template'e delege, fark hep 0'dı). Kullanıcının `fa7ce20` (200 satır view) commit'i dala merge edildi (99cd07b).
- CI: dal koşuları 50310595359 + 50311408321 success (13 test gerçekten koştu); main koşusu 50312209006 success, logda `matiamobility_sale: 15 tests` görüldü.
- Staging: kod iki diske de pull edildi doğrulandı; RPC update_list + CLI `-i` ile kuruldu, restart sonrası `state=installed, latest_version=19.0.1.0.1`, wizard modeli canlı (fields_get ile doğrulandı).
- Prod: kullanıcı adımı bekliyor — Apps > Update Apps List (Modül Listesini Güncelle) → `matiamobility_sale` Install.

## Next step (kullanıcı)
Prod'da Modül Listesini Güncelle + `matiamobility_sale` Install; ilk gerçek SO'da önizleme/onay akışının görsel kontrolü önerilir.

## Wizard sadeleştirme (2026-12-18, kullanıcı geri bildirimi)
Ekran görüntüsünde boş sütunlar (Order Line, Product Template, Template Currency, Pricelist Currency, Conflict) ve mevcut fiyatlar eksik. İstenen liste (yalnız bunlar):
- Product
- Mevcut Pricelist fiyatı (kural yoksa veya SO pricelist'i yoksa "N/A")
- Yeni Pricelist fiyatı (yazılacak fixed fiyat; pricelist yoksa "N/A")
- Mevcut Satış Fiyatı (template.list_price, şablon para birimi — TR şablonda TRY, US şablonda USD)
- Yeni Satış Fiyatı (target_price, şablon para birimi)
Kapsam: yalnız wizard görünümü + gerekli görüntü alanları; apply/stale/conflict mantığı aynı (mevcut pricelist fiyatı stale karşılaştırmasına dahil edilecek), header'da Order Currency kaldırılabilir.
Workspace: ../wt-sale-wizard-cols (branch qc-sale-wizard-cols, taban 99cd07b).

## Wizard sadeleştirme teslimi
- Commitler: 20fe134 (5 sütun + N/A + current değerler) + 1db24f9 (mevcut pricelist fiyatı satır miktarı/UoM ile çözülüyor). Review: bloklayıcı yok, tek küçük quantity bulgusu düzeltildi.
- CI: dal koşusu 50319771780 success; main merge ff 99cd07b→1db24f9, main koşusu 50320666957 success.
- Staging: CLI `-u matiamobility_sale` + restart; doğrulama: `latest_version=19.0.1.0.2`, wizard line alanları (current_pricelist_display/new_pricelist_display/current_sales_price) canlı fields_get ile görüldü.
- Workspace: `wt-sale-wizard-cols` remove Permission denied (orphan deseni) → retained; dal `qc-sale-wizard-cols` local+remote korundu, içerik main'de.
- Prod: kod güncel; kullanıcı Apps > Modül Listesini Güncelle + Install adımı bekliyor (yeni görünüm kurulu modülde Upgrade ile gelir, ilk kurulumda da aynı sürüm).
- Ek düzeltme (template currency boş sütunu): `tmpl_currency_id` görünümde `invisible` yerine `column_invisible` (720c5bf, version 19.0.1.0.3). Dal CI 50322450709 + main CI 50323103630 yeşil; staging `-u` + restart sonrası DB'de `latest_version=19.0.1.0.3` ve view arch'da `column_invisible` doğrulandı.
