---
id: qc-welding-instructions-import
title: Kaynak üretim talimatları PDF'lerini ürüne doküman olarak ekleme + talimat sayfası
kind: implementation
status: done
---

## Objective
Desktop\gkk\kaynak_taslama altındaki 24 kaynak talimat PDF'ini olduğu gibi
(no form conversion) ürüne `product.document` (tip=instruction) olarak ekle;
Doküman Takibi matrisi işaretlesin. Ayrıca BoM'lu ürünler için ayrı
"Production Instructions" sayfası (aynı matris görünümü, filtreli domain).

## Evidence (ön kontrol 2026-12-22, prod)
- 24 PDF, isim: MTRWI<no>_<KOD>_..._Welding_Instruction_<rev>.pdf
- 19 kod prod'da var; 5 yok: M2H1WN04, M2H1WN50, M2H1WN60, M3L1WN02, M2T1WN02
- instruction tipi doküman prod'da 0; matris qc_has_instruction hepsinde False

## Design
- Import: `scratch/import_welding_instructions.py [URL DB]`; kod+rev dosya
  adından; attached_on_mrp='bom'; idempotent (res_id+name); işlenenler
  aktarilanlar alt klasörüne.
- UI: action_qc_instruction (domain manufactured/subcontract grupları,
  aynı matrix list/search view) + menü Kalite altında seq 25.
- Matris aramasına filtreler: Has Instruction / No Instruction (Manufactured).

## Acceptance
- staging+prod: 19 talimat dokümanı, matriste 19 ürün Instruction=✓ + rev.
- Sayfa staging'de görünür ve filtreler çalışır; prod kodu upgrade bekler.

## Evidence + karar (2026-12-22)
- Veri: staging+prod 19/19 aktarıldı, matriste işaretli (rev 00/01/02 doğru).
- Ayrı "Production Instructions" sayfası KULLANICI TARAFINDAN İPTAL edildi;
  Doküman Takibi geliştirilecek.
- Filtre denemesi kanıtı: qc_has_instruction stored olmadığı için search
  view ParseError ("Unsearchable field") verdi; filtreler geri alındı
  (commit 385c738 -> düzeltme 2498afd, manifest 19.0.1.3.406, staging -u temiz).
- AÇIK TASARIM: durum alanları aranabilir/gruplanabilir olsun mu?
  Seçenekler: (a) stored compute + tetikleyiciler, (b) search= fonksiyonu
  (filtre evet, gruplama hayır), (c) olduğu gibi (sütun var, filtre yok).
  Sütun sadeleştirme (6 durum kolonu vs "Eksikler" özeti) de karara bağlı.
  Kullanıcı planı netleştirince uygulanacak.

## Uygulama (2026-12-22, kullanıcı kararlarıyla)
- Karar: filtre yeterli (B: search=), gruplama Grup/İş Merkezi/Kategori,
  revizyon sütunları kalksın, durumlar tıklanabilir olsun.
- Commit `c94034d` (19.0.1.3.407): qc_has_plan/instruction/drawing/image
  alanlarına search= metodları; matrise filtreler (Has/No Instruction,
  Has/No QC Plan (Manufactured), No Photo); revizyon sütunları görünümden
  kaldırıldı (alanlar duruyor); satırda Instruction + Drawing PDF popup
  butonları (action_open_instruction_pdf / action_open_drawing_pdf,
  qc tarafında bağımsız). Plans/Docs butonları zaten vardı.
- Staging doğrulama (`scratch/verify_matrix_filters.py`): talimatlı=19,
  talimatsız üretim=19, planlı=142, plansız üretim=27, instruction popup
  MTRWI1101...pdf, drawing popup E1BXRN07.pdf, rev kolonları yok.
- Prod: veri aktarıldı (19 talimat); kod prod upgrade'inde (Apps) gelir.
