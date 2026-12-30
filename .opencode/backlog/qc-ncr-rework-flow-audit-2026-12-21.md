---
id: qc-ncr-rework-flow-audit-2026-12-21
title: matiamobility_qc NCR/rework salt-okunur akış denetimi
kind: verification
status: done
---

## Objective
HEAD 1c0e52a1c8809691ce81e1a1c4fa5fccdc3ef1f6, manifest 19.0.1.3.377 üzerinde;
yalnızca işi engelleyen/yarım/yanlış sonuç üreten akış kusurları.
Kod/DB değişikliği YOK.

## Acceptance
1. Tüm aksiyonlar zincir izleme (view→JS gate→wizard→server→write→stock→chatter/stamp)
2. Senaryo matrisi (ilk karar, tamir sonrası, split öncesi/sonrası, kısmi, lot/seri, eşzamanlılık, boş alan)
3. PDF ↔ form bölüm bölüm karşılaştırma
4. Rol akışları (Reporter/Manager/Admin/Teknisyen/Depo)
Her bulgu dosya:satır + senaryo + etki + önem (KRİTİK/MAJOR/MİNÖR, akış etkisine göre).

## Execution
Base: HEAD 1c0e52a1c8809691ce81e1a1c4fa5fccdc3ef1f6, manifest 19.0.1.3.377 (2026-12-21 doğrulandı).
- Dilim A: aksiyon zincirleri + rol akışları — odoo-reviewer, ses_d68228ea7ffeHiLHaufofIn6zX
- Dilim B: senaryo matrisi / stok / split / rework — reviewer, ses_d68228e98ffeTGVpdWirzYzOol
- Dilim C: PDF rapor ↔ form — reviewer, ses_d68228e97ffeJkd2fqW01NXhDv
Workspace: ana checkout (salt-okunur, worktree yok). Durum: A tamam (2026-12-21), B+C çalışıyor.

## Dilim A sonuçları (aksiyon zincirleri + roller)
- Bulgu A1 (MAJOR): Reporter/Manager'da stok grubu garanti değil → Submit segregation AccessError ile bloklanır (ncr_groups.xml:14,20; ncr.py:4824-4838; aynı desen Decide :5790-5798, Close :5920-5929, Cancel :6043-6049).
- Bulgu A2 (MAJOR olarak raporlandı → orchestrator çapraz doğrulamasında REDDEDİLDİ): `_check_operator_rights` hem NCR Reporter/Manager/Sysadmin HEM stok grubu istiyor (`ncr_rework.py:566-574`) ve create `:617` + write `:652` yollarında çağrılıyor; stok-only atama açık mesajla reddediliyor (docstring `:553-558` tam bu senaryoyu anlatıyor). Kalan küçük belirsizlik: operatör alanının domain'i stok-only kullanıcıyı listeliyor olabilir (doğrulanmadı) — en fazla kaydetmede-reddedilen seçim, işi kilitlemiyor.
- Doğrulanamadı: wizard içi onay zincirleri (decide/redecide/split/pick), write() kapıları (Cancel/Decide), rework Finish stok tüketimi gövdesi, QC Check finish/open_ncr gövdeleri, picking/MO buton zincirleri — ikinci turda tamamlanacak.
- Dilim A ek turu (tamamlandı): wizard onay zincirleri (decide/redecide/split/pick) çalışıyor; write() geçiş tablosu + buton-bağlam kapıları çalışıyor; rework Finish tek transaction, kısmi tamamlama kalıcı değil; QC Check finish/open_ncr çalışıyor; picking/MO zincirleri çalışıyor; satır Drawing çalışıyor. Yeni MİNÖR'ler: pick wizard yetersiz lotu sessiz kabul eder (wizards/ncr_rework_pick_wizard.py:146-163, eksiklik Finish'te patlar); draft Cancel butonu sahip olmayan Reporter'a görünür ama sunucu reddeder (views/ncr_views.xml:64 ↔ models/ncr.py:3888-3894); QC action_open_ncr sunucuda verdict/state kontrolü yapmaz, yalnız view gizler (models/qc_check.py:531-565, yalnız RPC yolu etkiler).
- Sorunsuz (kanıtlı): Back to Draft, Print, Linked Records, Add Photo, Plan Approve/Edit, Plan/Rework Drawing, ürün tıklama JS, job satır tıklama JS, JS faz kapısı.

## Dilim B sonuçları (senaryo matrisi)
- B1 (MAJOR): Ek transfer/scrap kapsama havuzu yalnız origin metniyle; varış lokasyonu kontrolü yok (models/ncr.py:6615-6633, 6742-6767). Not: kaynak lokasyon+şirket+claimsiz olma kontrolleri var, risk daralmış durumda.
- B2 (MAJOR): İki NCR aynı lot havuzunu "already there" sayarak decided olabilir; _check_ncr_stock diğer canlı NCR claim'lerini düşmez (models/ncr.py:5148-5193, 6334-6390).
- B3 (MAJOR): Close, kısmi validate edilmiş transferi tam taleple yeniden üretir; depo yeniyi tam validate ederse mükerrer stok hareketi (models/ncr.py:6844-6864).
- B5 (MİNÖR): Receipt vendor-return havuzu NCR dışı return'leri de sayar (docstring kabul ediyor; models/ncr.py:6406-6474).
- B6 (MİNÖR): Bildirim hook hatası yutulur, badge/chatter stale kalabilir; kapanış canlı kontrol yaptığı için akış bozulmaz (models/stock_picking.py:286-347; stock_scrap.py:58-103).
- Dilim B ek turu: iki Close durdurulur (closed blanket red + transition tablosu, ncr.py:3764-3773, 2890); iki aynı decision "Illegal transition decided→decided" ile reddedilir (:3843-3852); iki Start rework job write gate'i ile reddedilir (ncr_rework.py:734-764); 0-satır DB CHECK ile yaratılamaz (ncr_line.py:204-208) + submit gate (:4200-4205); seri guard var *qty=1 + lot zorunlu* (ncr_line.py:1028-1050); _prepare_decision_moves tek transaction, yarım belge kalmaz, idempotent (ncr.py:7008-7026, 7456-7458).
- B4 (ilk raporda MİNÖR) ek turda KAPANDI: back-to-draft sonrası satır kimlik/miktar değişimi segregate damgasını sistem yazmasıyla temizler (ncr_line.py:644-690) → bulgu geri çekildi.
- B7 (MİNÖR, yeni): Düz eşzamanlı write kilitsiz, last-writer-wins alan ezilmesi (models/ncr.py:3451-3912); buton yolları kilitli, belge etkisi yok.

## Dilim C sonuçları (PDF ↔ form)
- C1 (MAJOR): Çıktıda Containment bölümü koşulsuz, containment_actions boşsa "N/A"; segregated bayrağı/gerekmez durumu görünmez (reports/ncr_report.xml:138-149) — formla çelişir.
- C2 (MAJOR): Supplementary belgeler yalnız parent origin'iyle aranır; split çocuklarının ek belgeleri parent çıktısında yok; form Close sekmesi ekleri hiç göstermez (reports/ncr_report.xml:336-353; views/ncr_views.xml:393-401).
- C3-C7 (MİNÖR): 0-miktar tüketim satırları + selected_source/bom alanları çıktıda yok (ncr_report.xml:277,294); round/uom/lot_move yok, verify_note verdict'siz gizli (:242-254); advisory_no_reason formda gizliyken çıktıda basılabilir (:162); etiket farkları + koşulsuz "N/A" hücreler (:175-177); kapanış başlığı/satırları koşulsuz boş basar (:322,362-365).
- Sorunsuz: karar geçmişi tüm turlar, çocuk kararları parent çıktısında görünür (child.decision :314), süreler aynı compute, ana belgeler aynı alanlar, labor süresi etiketi doğru (dakika).

## Genel hüküm
KRİTİK bulgu yok (doğru grup atamalarıyla akışlar uçtan uca çalışıyor; çift-tıklama/eşzamanlılık buton yollarında kilitli). Sistem olduğu gibi USABLE ancak sırayla: (1) B3 - kısmi transfer sonrası Close'un tam talep üretmesi mükerrer stok riski — ilk düzeltme; (2) A1 - kullanıcılarda stok grubu ataması doğrulanmalı, kod garanti etmiyor; (3) B1/B2 claim/origin bütünlüğü; (4) C1/C2 PDF düzeltmeleri.
Reddedilen bulgular: A2 (guard her iki yolda da çalışıyor), B4 (stamp temizliği var).
