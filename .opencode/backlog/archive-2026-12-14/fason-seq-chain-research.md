---
id: fason-seq-chain-research
title: Fason zincir sira kurali arastirmasi (XX->YY->ZZ)
kind: research
status: done
priority: 1
scope: matiamobility_purchase (stock.picking + purchase.order RES zinciri)
---

## Objective
Kullanıcının yoğun kullandığı fason akışında sıralama kuralını kod-kanıtlı netleştir: PO YY'nin RES'i (hamı fasoncuya gönderme) PO XX teslimatından önce yapılmamalı; PO ZZ'nin RES'i PO YY teslimatından önce yapılmamalı. Karar: sıkı blok + otomatik zincir + tüm fasonlar + miktarsal kontrol + **stoktaki mevcut ürün engellenmez**.

## Bağlantı (kod-kanıtlı, mevcut)
- `PO -> IN`: `purchase.order.line.move_ids` (receipt hamleleri, fason satırda `is_subcontract`).
- `RES -> PO`: `stock.picking.origin = PO adı` (birleşmiş `PO,MO` originler dahil), `picking_type.code = internal` + `internal -> internal` + `internal -> subcontract` konum kullanımı (`purchase_order._get_x_subcontract_missing`, `res_oversupply_wizard._resolve_order`).
- `RES -> SBC`: `stock.move.production_group_id` -> `mrp.production.production_group_id` (`stock_move._compute_matia_subcontract_docs`, `mos_by_group`).
- `SBC -> IN`: `mrp.production.origin = IN picking adı`, `IN picking.origin = PO adı` (`mrp_production._find_previous_vendor`, `res_oversupply_wizard._resolve_order`: group -> MO -> IN adı -> IN origin -> PO).
- Yani zincir: `PO YY --origin--> RES_YY --production_group--> SBC_YY --origin--> IN_YY --origin--> PO YY`. Öncül (`PO XX` hamı veya `PO YY` tornalısı) bu zincire isimle değil **stok ile** bağlanır: `IN_XX` hamı Stock'a sokar, `RES_YY` aynı Stock'tan alır.

## Kural (revize, kullanıcı onaylı düzeltme)
PO-isim eşleştirme KIRILGAN (birleşmiş origin, aynı bileşeni alan çok PO). Bunun yerine çift kapı + stok:
- **Kapı A - IN tarafı:** fason `IN_YY` doğrulanamaz eğer kümülatif `RES_YY done net` < `IN_YY` için gerekli ham (`BOM x IN miktarı`, UoM çevrimli, iade netli). Ham gönderilmeden mamul alınamaz.
- **Kapı B - RES tarafı:** `RES_YY` doğrulanamaz eğer kaynak konumdaki serbest stok (elde - rezerve, `child_of` kapsam, bu fişin kendi rezervi hariç) gönderilmek istenenden azsa. `IN_XX` gelmeden `RES_YY` zaten stoktan düşemez; öncül PO takibi gerekmez, mevcut stok doğal olarak izinli kalır.
- İki kapı birlikte zinciri kendiliğinden dizer: `IN_XX -> stok -> RES_YY -> IN_YY -> stok -> RES_ZZ -> IN_ZZ`. Oversupply-büyüme (10->12) Kapı B'ye takılır: stokta 10 ham varken 12 gönderip YY'yi büyütmek bloklanır.

## Acceptance
- Her soruya dosya/satır kanıtlı cevap (mevcut `stock_picking.button_validate`, `_collect_oversupply`, `_resolve_order/_resolve_line`, `_get_x_subcontract_missing`, `production_group_id` zinciri üzerinden).
- Öneri: öncül tedarik nasıl bulunur (normal ürün için normal PO receipt zinciri, fason ara ürün için o ürünü alan fason PO'nun `qty_received`i mi, stok mu?), net miktar formülü (done RES - iade - bekleyen + bu RES, vs öncül `qty_received` - iade), kanca noktaları (`button_validate` + `action_send_subcontract_missing`), oversupply-wizard ve allowance (mm) ile etkileşim.
- Maliyet/risk/fayda ile seçenekler (dar blok / stok-bazlı blok / PO-bazlı blok / girmeyelim).
- Kod değişikliği YOK. Çıktı: uygulanabilir tasarım + test planı.
- Ek senaryo soruları (kontrol turu 2026-12-09, hepsi cevaplanacak):
  1. Fasoncu kendi malzemesini kullanıyorsa (resupply rotası yok / `subcontracting_to_resupply` kapalı / SBC ham hamlesi yok) IN kapısı nasıl muaf tutulur? Yanlış blok olmamalı.
  2. Allowance (mm kesim payı): fiziksel stok kontrolünden muaf mı değil mi? (Öneri: stok kontrolü aynen, sadece PO/MO büyütme muaf.)
  3. `Eksikleri Gönder` taslak oluşturmayı mı engellemeli yoksa sadece Doğrula anını mı? (Öneri: taslağa izin ver, blok sadece validate'de — planlama ölmesin.)
  4. Kapı sırası: stok kapısı oversupply-wizard'dan önce mi sonra mı, `skip_oversupply_check` context ile etkileşim ne?
  5. Serbest stok formülü: `elde - rezerve + kendi rezervi`, `child_of` kapsam, NCR/karantina lokasyon hariç mi, `is_storable`/hizmet muafiyeti, şirket kapsamı, backorder origin zinciri.
  6. Paylaşımlı ham (aynı ham iki YY hattında): rezervasyon çekişmesi nasıl okunur, mesajda bekleyen giriş (açık PO satırları, tarihleriyle) bilgi olarak gösterilsin mi (icra değil, ipucu)?

## Investigation budget
Staging salt-okunur + kod okuma, 30-45 dk. Yeni kod yazma yok.

## Execution
- Worker: explore (read-only research), new session, background.
- SessionID: ses_da5dc8ea0ffeN5L0hvHoVoK3MN (explore - fason-seq-chain-research).
- Attempt 1 FAILED (tool_choice error on explore worker, 2026-12-09): invalid_request_error only "auto" supported for tool_choice. Retrying with general worker, same assignment.
- Attempt 2 FAILED identically (general worker, 2026-12-09, same tool_choice infra error). No further blind retries: same framework error on two different agents = infra issue, not task issue.
- Fallback: coordinator executed the READ-ONLY research inline (no code/DB writes) in worktree wt-fason-seq-research @ 02a5831. Findings below.

## Findings (coordinator inline research @ 02a5831, worktree kanıtlı)

### V1 - asıl delik IN tarafında, RES tarafı zaten kapalı
- `matiamobility_inventory/models/stock_move.py:129-136` `_action_done` her validate'te `_check_matiamobility_no_negative_stock` koşar (138-286): kaynak `usage=internal` hamlelerde talep `move.quantity` (yapılan miktar) vs `child_of` kapsamda `sum(quant.quantity)` (on-hand). Grup anahtarı `(product, location)` (194-197). `is_inventory` (173-174), `is_storable=False` (175-176), fasoncu lokasyonları (160-182 `subcontracting_location_id` + `property_stock_subcontractor`) muaf.
- Sonuç: **Kapı B (RES stok kontrolü) DONE-anında zaten var.** Stokta 10 ham varken 12 RES Doğrula -> `demand 12 > onhand 10` -> `ValidationError` (231-245 mesajı). Oversupply-wizard 10->12 büyütse bile `action_confirm` sonunda `skip_oversupply_check` ile `button_validate` -> `_action_done` aynı engele takılır. Yani 10 iken 12 gönderme bugün de bloklanır (jenerik negatif-stok mesajıyla).
- **Gerçek delik Kapı A:** fason `IN` girişi (gelen irsaliye) ham gönderilmeden doğrulanabiliyor. Tüketim fasoncu lokasyonunda olur ve o lokasyonlar negatif-bloktan MUAF (yukarıdaki 160-182) -> sessiz eksi stok, sıra denetimsiz. Core `mrp_subcontracting` IN'i RES'e bağlamaz (repo içi `odoo-reference/models/mrp_subcontracting.md:22` `_get_subcontract_move` sadece hamle eşler, miktar kapısı yok).
- Hüküm: **Faz-1 = yalnızca Kapı A yeni kod; Kapı B = mevcut blok aynen (yeni pick-seviyesi blok YOK).** Rezervasyon-duyarlı erken uyarı (free = elde - rezerve + kendi rezervi, desen: `matiamobility_manufacturing/models/mrp_production.py:122-195`) Faz-2 ipucu işidir, blok değil.

### V2 - Kapı A tasarım (uygulanabilir)
- Kanca: `matiamobility_purchase/models/stock_picking.py:23` `button_validate` — aynı override içine `incoming` dalı. Oversupply toplayıcı `res_oversupply_wizard.py:178-198` yalnız `code == internal` bakar -> gelen irsaliyeler wizard'ı zaten atlar; `skip_oversupply_check` çakışması yok. Kontrol `super()` ÖNCESİ, tekli/çoklu aynı desen (mevcut 33-44 çoklu guard aynen).
- IN hattı tespiti: `picking_type.code == incoming` + satırda `is_subcontract` hamle (core CE alan, canlı teyitli: `purchase_order.py:108,531,1051`, `res_oversupply_wizard.py:126` aynı kullanımı) veya PO satırında fason BOM (`common.find_bom`, varyant-önce desen `purchase_order.py:79-202` ile aynı).
- İhtiyaç: `BOM satırı x IN miktarı`, UoM `_compute_quantity(..., HALF-UP)` (desen: `purchase_order.py:114-129`), iade netli (`origin_returned_move_id` zinciri, desen: `purchase_order.py:166-180`).
- Gönderilen net: aynı PO/SBC grubuna ait RES `done - iade` (cancel hariç). Çözümleme mevcut zincirle: `production_group -> MO -> IN adı -> IN origin -> PO` (`res_oversupply_wizard.py:34-89` `_resolve_order`, `:92-148` `_resolve_line`, `stock_move.py:51-120` batched compute). Ters yön (IN->MO->RES) aynı kayıtlar üzerinden kurulur; formül `_get_x_subcontract_missing` (`purchase_order.py:79-202`) ile aynı filtreler (`internal -> internal/subcontract`, origin `PO` + `PO,%` birleşikleri).
- Kümülatif kural: `kümülatif IN ihtiyacı (bu fiş dahil) <= kümülatif RES done net` olmalı; kısmi IN (6/10) doğal izinli, iadeler neti düşürür.
- Muafiyetler (yanlış blok yok): (a) mamulde fason BOM yoksa atla; (b) bağlı SBC MO'da ham hamle YOKSA atla (fasoncu kendi malzemesi — birincil hakikat, satır-bazlı); (c) `is_storable=False` / `service`+`combo` atla (desen: `inventory/stock_move.py:173-176`, `purchase_order.py:1076`); (d) fason-dışı gelen irsaliye atla. Depo-seviyesi `subcontracting_to_resupply` yalnız ikincil kanıt.
- Mesaj (EN+TR, `tr.po`'ya EN kaynak + TR + occurrence): `Subcontract receipt %(picking)s of %(finished)s (%(qty)s) exceeds sent components: %(comp)s sent %(sent)g, required %(need)g. Send the missing components (RES) first.` / `%(picking)s fason girişi (%(finished)s, %(qty)s) gönderilen bileşeni aşıyor: %(comp)s gönderilen %(sent)g, gerekli %(need)g. Önce eksik bileşenleri (RES) gönderin.`
- `Eksikleri Gönder` (`purchase_order.py:204-311`) bugün taslak/fiiliyat hamlesi kurar, stok bakmaz -> AYNEN KALIR (planlama ölmesin); blok yalnızca Doğrula anında.
- Allowance (mm): fiziksel stok kontrolü aynen uygulanır (`_action_done` talebi `move.quantity`, fazlayı içerir); wizard'da yalnızca PO/MO büyütme muaf (`stock_picking.py:66-79` allowance dalı, `res_oversupply_wizard.py:546+` confirm). Kapı A allowance'a dokunmaz.
- Paylaşımlı ham: negatif blok talebi `(product, location)` gruplar (194-197); eşzamanlı iki validate yarışı kabul edilebilir risk. Bekleyen giriş ipucu (açık PO satırları + tarih) Faz-2 mesaj iyileştirmesi.
- Backorder origin korunur varsayımı + NCR lokasyon ağacı (`child_of` NCR'yi kapsıyor mu) staging kapısı: implementasyondan önce staging `fields_get` + `stock.location` parent zinciri okuması (HOT: ezber alanla kod YOK).

### V3 - maliyet/risk/fayda
- Dar (yalnız Kapı A): küçük diff, mevcut desenlerin yeniden kullanımı, gerçek deliği kapatır. ÖNERİLEN.
- Stok-bazlı yeni Kapı B: gereksiz (on-hand blok zaten var); rezervasyon-duyarlı sıkılaştırma davranış değiştirir, riskli -> Faz-2'ye.
- PO-isimli öncül takibi: birleşmiş origin + aynı hamlı çok PO'da kırılgan -> REDDEDİLDİ.
- Hiçbir şey: delik kalır (fasoncu lokasyonunda sessiz eksi, sıra denetimsiz) -> REDDEDİLDİ.

## Test plan (staging, implementasyon biletine taşınır)
1. RES'siz IN bloklanır (mesaj TR/EN). 2. Kısmi RES (6/10) -> IN 6 açılır, IN 10 bloklanır. 3. RES iadesi neti düşürür -> sonraki IN bloklanır. 4. Fasoncu-kendi-malzemesi hattında IN serbest. 5. Allowance'lı RES stok yettiğince doğrulanır, büyütme yapmaz. 6. 10->12 oversupply stok 10 iken bloklanır (mevcut negatif-blok mesajı). 7. Normal (fason-dışı) IN etkilenmez. 8. Çok bileşenli dengeli zincirde oranlı kontrol.

## Execution
- Worker: explore (read-only research), new session, background.
- SessionID: ses_da5dc8ea0ffeN5L0hvHoVoK3MN (explore - fason-seq-chain-research).
- Attempt 1 FAILED (tool_choice error on explore worker, 2026-12-09): invalid_request_error only "auto" supported for tool_choice. Retrying with general worker, same assignment.
- Attempt 2 FAILED identically (general worker, 2026-12-09, same tool_choice infra error). No further blind retries: same framework error on two different agents = infra issue, not task issue.
- Fallback: coordinator executes the READ-ONLY research inline (no code/DB writes), records findings in this ticket. Implementation delegation retried after infra recovers.
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-research (isolated worktree, detached HEAD).
- Starting revision: 02a5831 (origin/main).
- Next step: report -> review findings -> research done -> open implementation.
