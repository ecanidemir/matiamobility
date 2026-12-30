---
id: qc-independent-acceptance-398
title: matiamobility_qc NCR+tamir bağımsız kabul denetimi (19.0.1.3.398)
kind: verification
status: done
---

## Objective
Salt-okunur kod denetimi + staging AUDIT- canlı senaryoları; kod/DB değişikliği yok (staging AUDIT kayıtları hariç), prod'a dokunma yok. Odak yalnız işi engelleyen/yarım bırakan/yanlış stok-kayıt üreten/çıktıyı yanıltan gerçek hatalar.

## Base
- HEAD 9a6733a (b22649b dahil), manifest 19.0.1.3.398 — 2026-12-21 doğrulandı.

## Assignments
- A derin kod: code-reviewer ses_d6706f504ffeTp3xM4qJjBBicv — ncr.py segregasyon/_prepare_*, ncr_line düzeltme dalı, split preseed, print şablonları statik
- B zincir envanteri: explore ses_d6706f4edffefbsWPGwDlFsELM — view/wizard/JS/server/write/stok/çıktı zinciri
- C staging senaryolar: general ses_d6706f4ecffenSu9OXU3QotiLJ — AUDIT- önekli canlı koşular, rol kontrolleri, PDF render (test-matia; prod yok)

## Ara bulgular (B, envanter — 2026-12-21)
- Kırık referans yok: görünür-butonsuz/sunucusuz metot yok; manifest data 31 dosya diskle tam uyumlu; assets wildcard 3 JS+2 SCSS kapsıyor.
- action_cancel split-child kapısı var (ncr.py:7200-7211 _check_cancel_reversal) — child cancel edilemez; geri taşıma move'ları kapıdan önce ama aynı tx rollback.
- Rework action_start gatesiz değil; job write (ncr_rework.py:651-652,715-725,755-764) kapatıyor.
- Düşük: overuse/nomaterial snapshot yalnız wizard tarafında (sunucu _confirmation_wizard_ok snapshot'a bakmıyor; yalnız yaratan kullanıcı bypass edebilir).
- Düşük/doküman: yanlış context adı docstring'leri; create wizard docstring "stok oynar" iddiası kodla çelişik; create wizard generic exception maskeliyor (ncr_create_wizard.py:918-919, logger yok).
- Şüpheli (doğrulanamadı): _confirm_redecide scrap/return_stock/split'te yalnız decision_note geçiyor (view gizlemiyorsa girdi kaybı); pick/line write operator kontrolsüz (ACL'e bağlı).
- KAPANDI (B tur-3): view field→model hepsi bulundu (18 x_* + has_drawing_pdf qc_plan.py:119); decide wizard view invisibility ile _confirm_redecide uyumlu — girdi kaybı YOK; action_redecide options okuması temiz.
- KESİN (B tur-3, orta-düşük): Rework operator izolasyonu yok — ACL reporter'a rework/rework.line write veriyor (ir.model.access.csv:19-22,63-64), operator ir.rule yok (ncr_rules.xml:32-41 yalnız multi-company); line write'da operator kontrolü yok (ncr_rework.py:2183-2220) → başka reporter RPC ile başkasının consumption satırına source/lot/miktar yazabilir; UI x_assigned_other gizlemesi sunucuda karşılıksız.
- Kapatılan şüpheliler: çift action_open_product_pdf farklı sınıflar; forecast bilinçli gizli API; rework Cancel metni doğru.

## Bulgular — A derin kod (2026-12-21, kod kanıtlı; canlı teyit C'de)
- MAJOR-1 (ncr_line.py:806-822,838-869,1089-1151; ncr.py:5376-5382): Damgasız kısmi-boşluk satırda ikinci artış yanlış reddediliyor. Senaryo: shelf 15, submit 10 ayırır, back-to-draft→15 credit geçer, resubmit 5'lik move damgasız kalır; back-to-draft→10'a düş; tekrar 15'e yükselt → "Only 5 available" reddi (havuzdaki 10 credit'e girmez, stamp_credit=0).
- MAJOR-2 (ncr.py:6160-6181,4487-4488,7186-7279): Damgasız satırda Cancel paylaşılan havuzda kilitleniyor. Damgasız dalda _check_cancel_reversal lokasyondaki TÜM ürün/lot kalanını sayıyor (diğer canlı NCR claim'leri düşülmüyor; submit gate 5186-5194 düşüyor) → B havuzda durdukça A cancel edilemez + yanıltıcı mesaj.
- MİNÖR-1 (ncr.py:7091-7125): Backorder tahsisi çok-lotlu move'un lot bazlı dağılımını yok sayıyor (preliminary sırasıyla) → yanlış relink; close gate yakalıyor, bir tur gecikme.
- Temiz (kod kanıtı): segregasyon forged-write kapısı; düzeltme dalı kardeş stoğu çekemiyor; _prepare_missing_execution_documents katkısız pending relinklemiyor; _prepare_execution_picking kalan bölünmesi/None/boş picking; split preseed forged kapısı; print şablonları statik (colgroup/th/td, thead, t-if alanları, i18n occurrence).

## Canlı sonuçlar (C, test-matia, AUDIT-C)
- S1 return_stock geçti (596 closed), scrap geçti (597, lot B 20→18), rework decide geçti (598, job 69), split geçti (parent 600 autoclose, çocuklar 602/601 closed). vendor_return tıkandı — return picking oluşmadı, close doğru reddetti (tasarım: receipt üzerinden; bilinen madde).
- S7 no-lot scrap+Close geçti (585, (83,25)→(82,25)); zero-stock reddi beklenen şekilde; S8 Cancel geçti (587, stok geri döndü); S4 draft kilitleri gözlendi (submitted'da satır ekleme/qty reddi).
- MAJOR-1 exact-15: artış varyantı ÇÜRÜTÜLDÜ (submit10→back→15 resubmit geçti, tam segregate (0,15); gap oluşmadı). Ancak sonrakinde 10'a düşürme+resubmit `Only 5.0 available for AUDIT-20261221-LotPart in WHTR/Stock.` ile bloklandı — aynı availability-credit ailesinden canlı blok gözlemi.
- MAJOR-2: B'siz cancel geçti (beklenen); B'li izole varyant kurulamadı (stok 0). Önceki turdaki B'li blok confounded kaldı → kod bulgusu duruyor, canlı izole teyit yok.
- S2/S3 tıkandı (script nomaterial wizard confirm çağırmadı — ürün hatası değil); S10 tıkandı (script user_ids alanı + mevcut rol kullanıcıları login çakışması); S5/S6/S9 stok tükenmesi/script nedeniyle doğrulanamadı.
- S11 PDF geçti (585 + eski 232): karar + gerekçe HTML'de var, boş satır 0; önceki "bulunamadı" anahtar kelime listesi farkıydı.
- Açık AUDIT-C (27): 566,570-584,586,588,589,592,595,598,599,603,605,606,607 — staging'de bırakıldı, prod'a dokunulmadı.

## Sonuç
Ana akış çalışıyor (S1 4/5 canlı, split autoclose, Cancel, Close, PDF). Önce MAJOR-1 ailesi (düzeltme dalında availability credit — canlı düşürme bloğu gözlendi) ve MAJOR-2 (paylaşılan havuzda Cancel) düzeltilmeli. S2/S3/S5/S6/S9/S10 canlıda doğrulanamadı (script/stok engeli; kod izi temiz/no-findings-with-caveats). Ayrıntılı rapor kullanıcıya sunuldu.

## Acceptance
Envanter tablosu + senaryo sonuçları (kanıt: kayıt no, stok öncesi/sonrası) + önem sıralı bulgular (dosya:satır, adım, etki, kod kanıtı) + form↔çıktı farkı + "sorun bulunamadı" başlıkları 1 cümle kanıtla + sonuç.
Bilinen maddeler (yeniden bulgu yok): eşzamanlı submit yarışı, receipt coverage ilişkisiz return, JS fail-open, kriter yinelenen kayıtlar, vendor return tasarımı, lotsuz lot-takipli tamir (oluşma yolu yok), Consumed Parts Drawing butonu yokluğu.
