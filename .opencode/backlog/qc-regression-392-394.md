---
id: qc-regression-392-394
title: matiamobility_qc 392-394 derin regresyon denetimi (salt-okunur + AUDIT- staging)
kind: verification
status: done
---

## Objective
394 (HEAD 4630391) sonrası 392-394 değişimlerinin kırdığı/eksik bıraktığı her şeyi bulmak.
Salt-okunur kod denetimi + staging'de AUDIT- önekli canlı senaryolar (kapatıp temiz bırak).
Kod/DB kalıcı değişikliği yok, prod'a dokunulmaz.

## Kapsam
1. ncr.py _check_submitted_segregation + write() submitted dalı
2. ncr_line.py düzeltme dalı (fazla dönüşü)
3. Backorder/top-up ailesi
4. Print koşulları (ncr_report.xml / qc_report.xml)

## Bilerek dokunulmayanlar (yeniden bulgu yazma)
Eşzamanlı iki submit havuz yarışı, receipt coverage ilişkisiz return'leri, JS fail-open,
kriter yinelenen kayıtlar, vendor return receipt tasarımı, lot'suz iş oluşma yolu olmaması,
Consumed Parts'ta Drawing olmaması.

## Execution
- HEAD 4630391, manifest 19.0.1.3.394 doğrulandı (392=e3c3e57, 393=29c40fb, 394=4630391).
- Worker A (kod, odoo-reviewer, muse-ember-1.1#max): ses_d6756fa95ffeqm0LJFL8I8cc0D — aile 1-4 satır denetimi.
- Worker B (canlı 1-3, general, muse-ember-1.1#max): ses_d6756fa91ffezsZQS0roqyXZ8H — AUDIT-A- senaryoları.
- Worker C (print, general, muse-ember-1.1#max): ses_d6756fa87ffemg5j15Xxi0vjUX — AUDIT-PRINT- PDF karşılaştırması.
- Workspace: ana repo (salt-okunur denetim, ayrı worktree yok); kod değişikliği yasak.
- Tur 1 (2026-12-21): Kod işçisi aile 1-2 GEÇTİ; Bulgu 1-A MİNÖR (direct-write submit action_submit yan etkilerini atlar: _sync_plan/segregation üretimi/notify yok, havuz kanıtı sayesinde unsegregated submit yok), Bulgu 1-B MİNÖR (son faz AccessError ham yükselir, ara durum kalmaz). Aile 2 belirsiz sınır: aynı write'ta iki satır azaltmada sibling_claim eski miktar sayar (ncr_line.py:698-708) — canlı toplu-azaltma testi bekliyor. Aile 3-4 kod okuması tur 2'ye devam gönderildi.
- Tur 1: Canlı işçi (AUDIT-A) ve print işçi hazırlıkta kaldı, senaryo koşmadı. İkisine de aynı oturumlardan somut devam gitti (scratch betik + smoke_lib XML-RPC deseni). Print işçisinin kod ön-bulgusu: ncr_report.xml:162 advisory koşulu 96c1fb9'da distributed dalı çevrildi; yeni koşul view/sunucu kapılarıyla tutarlı, canlı PDF kanıtı bekleniyor.
- Tur 2 blokaj: MATIA_ODOO_STAGING_* env'leri eski host odoobulut.com'a işaret ediyor (XML-RPC 404, SSL self-signed kanıtlı). Doğru yol: base URL https://test-matia.cloudpepper.site, DB test-matia, kimlik MATIAMOBILITY_ODOO_* — her iki canlı işçiye de override talimatı gitti.
- Tur 3 (kod, aile 3-4): 3a MAJOR (sınırlı): lot'suz/çok-lotlu move'da pending tahsisi sözlük sırasıyla ilk lot anahtarına yazılabilir (ncr.py:7085-7101) -> wrong/missing top-up, kapanış short-lot ile tıkanır (yanlış kapanış değil). 3b risk 2 KESİN MAJOR: yetersiz-pending dalında eski pending'ler iptal edilmiyor (pending_pickings yalnız 7036/7051/7103/7108'de; modelde picking cancel yalnız redecide'da o anki return_picking_id ncr.py:5852-5858). Senaryo: kısmi validation -> backorder P1 pending -> Close rescue P1 yetersiz bulur -> return_picking_id=False + yeni top-up T -> depo P1+T doğrularsa çifte hareket; kapanış yalnız done<needed bakar (ncr.py:6788-6792) yakalamaz. 3b risk 1 GEÇTİ (relink edilmeyen pending done olunca kapanışta sayılır, ncr.py:6681-6699).
- Tur 4 (canlı, parent devraldı - işçiler B/C hazırlıkta durdu, betikler scratch/audit_a_*.py): KRİTİK print: NCR PDF tüm kayıtlarda 500 (ncr_report.xml:412 datas domain, stored değil), plan PDF 500 (ncr_report.xml:459 line.note yok). qc.check PDF/TR GEÇTİ. KRİTİK altında kalan NCR dalları PDF'siz, kod hükümleri geçerli. Aile1 canlı: forged write'lar (reporter+manager, 4 varyant) reddedildi GEÇTİ; 1d GEÇTİ; split-child preseed MAJOR: manager+ncr_split ctx submitted child (segregated=False) + satır ekleme + resubmit çift iddia (parent 5 stamped + child 3, fiziksel 5; kök ncr.py:5167-5169 _split_child_ids filtresi). Aile2 canlı tamamı GEÇTİ (S2-A azaltma+resubmit+scrap close, S2-B lot kimliği tam dönüş, origin kimliği availability kapısı doğru reddi, S2-C çift satır UI+recordset birebir, S2-D damgasız birebir, Cancel yolları). Aile3 canlı: relink doğru belge, top-up remainder birebir (3); 3b2 canlıda kısmen çürütüldü (miktarlar ayrık, pending 2. close'ta relink) -> önem MİNÖR/belirsiz; ayrıca relink edilmiş pending'in manuel cancel'ı sonrası rescue kilidi gözlendi (458 decided takılı kaldı, stok dengeli) belirsiz bulgu. 3a canlı tetiklenemedi (kod kanıtı duruyor).
- Temizlik: 440-457 cancelled/closed; tek kalıntı 458 (decided, rp temizlendi, stoğu origin'de, kapanış rescue guard'da kilitli - denetçi cancel'ı sonrası). lotA origin 202 (6 birim S2-A scrap validate ile tüketildi, kayıt 448 closed/scrap 64). Geçici kullanıcılar pasif. Senaryo betikleri scratch/audit_a_s1*.py, s2*.py, s3*.py + .out.txt kanıtları. 3c GEÇTİ (UoM yuvarlama MİNÖR belirsiz), 3d GEÇTİ (vendor fallback = _allowed_dest_ids birebir). Aile 4 MİNÖRler: L316 supplementary aramasında company/location filtresi yok; tr.po:7580,7586 (+7544-7656 aralığı) sahte ncr_report_document occurrence; L161 boş ref satırı; L410 koşulsuz Evidence başlığı; L426 datas'sız görsel görünmez. Advisory L162 kod düzeyinde GEÇTİ, containment/closure/criteria/evidence dalları kod düzeyinde GEÇTİ. Canlı PDF (işçi C) ve canlı senaryolar (işçi B) sürüyor.
