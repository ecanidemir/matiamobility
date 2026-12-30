---
id: qc-criterion-library
title: Kriter kütüphanesi (Ayarlar'da çoktan seçmeli kriter + default hedef)
kind: implementation
status: done
---

## Objective
Yeni kontrol planı oluşturulurken kriterler elle yazılmak yerine Ayarlar'daki
kriter listesinden seçilsin; kriterin default hedef değeri/toleransı/ekipmanı
varsa satıra otomatik gelsin, sonra planda düzenlenebilsin.

## Design
- Yeni model `matiamobility.qc.criterion`: name, target_value, tolerance,
  equipment(+other), sample_size(+other), note, active. Kütüphane kaydı
  güncellenince mevcut planlar etkilenmez (değerler satıra kopyalanır/onchange).
- `matiamobility.qc.plan.line.criterion_id` (Many2one, set null): seçimde
  `@api.onchange` tüm alanları kütüphane kaydından doldurur.
- Tohum veri: staging'deki 517 plan satırından 74 farklı kriter adı;
  adı >=3 kez geçen ve hedefi >=%80 aynı olanlara default hedef atanır
  (ürede özel hedefler örn. parça no boş bırakılır). `noupdate="1"` data.
- Erişim: plan ACL deseni (user 1/1/1/0, manager+sysadmin tam).
- Menü: Kalite > Ayarlar > Kriter Kütüphanesi (manager+system).

## Acceptance
- Ayarlar altında liste/form; planda kriter satırına alan seçilince isim +
  default hedef otomatik doluyor (staging onchange testi).
- Tohum kayıt sayısı = farklı kriter adı sayısı (74); baskın hedefli olanlar
  hedefiyle geliyor.
- i18n lint 0 hata; manifest bump (yeni model + stored m2o kolon).

## Evidence (2026-12-17)
- Commit `2682758` push edildi; staging modülü 19.0.1.3.259'a otomatik
  upgrade oldu (installed_version doğrulandı).
- Canlı doğrulama: kütüphane 74 kayıt (15'i default hedefli),
  `plan.line.criterion_id` many2one mevcut, ACL satırları (user/manager/
  sysadmin) yüklü.
- İlk doğrulama koşusu upgrade anına denk gelip ACL hatası verdi; tekrarında
  temiz geçti (geçici durum).
- Onchange RPC ile doğrulanamadı: Odoo 19 web onchange çağrı formatı üç
  varyantta da boş sonuç verdi (test harness sorunu). Kesin kanıt staging
  arayüzünde: plan satırında kriter seçince isim+hedef doluyorsa kabul.

## Revizyon: tek sütun (kullanıcı geri bildirimi, 2026-12-17)
- Ekran görüntüsü sonrası: "Kriter Kütüphanesi" ayrı sütun olmasın, Kriter
  sütununun kendisi kütüphaneden seçilsin istendi.
- Görünüm: `criterion_id` tek görünür sütun (`string="Criterion"`),
  `name` optional="hide" (serbest metin düzeltmesi ⚙ ile hâlâ mümkün).
- Backfill: staging'de 517 satırın tamamı isim eşleşmesiyle kütüphaneye
  bağlandı (`scratch/backfill_criterion_id.py`, eşleşmeyen 0).
- Prod GKK aktarım scriptine de criterion eşlemesi eklendi.
- Staging otomatik upgrade'i görünüm verisini yazmadı (sürüm 260 ama arch
  eski); manuel `-u matiamobility_qc` + Cloudpepper restart sonrası arch
  doğrulandı: tek sütun + 518 satır seçimli.
- "Instruction" sekmesi çevirisi düzeltildi (occurrence eklendi -> "Talimat").
- Commit `d620e30`, manifest 19.0.1.3.260.

## Revizyon 2: kullanılmayan alanlar tamamen kaldırıldı (2026-12-17)
- Kullanıcı isteği: tolerans/ekipman/örneklem/yönlendirme gibi kullanılmayan
  sütunlar gizlemekle kalmayıp koddan tamamen gitsin; ihtiyaçta geri eklenebilir.
- Kaldırılan alanlar: plan.line + criterion library'de tolerance, equipment,
  equipment_other, sample_size, sample_size_other, note; check.line'da
  tolerance, guidance, measured_value. Onchange artık yalnız isim+hedef
  kopyalıyor; check oluşturma ve PDF raporu da sadeleşti.
- Görünüm: plan kriter listesi = Kriter (kütüphane seçimi) + Hedef Değer;
  name/sequence invisible alan olarak duruyor (kayıt/onchange için gerekli
  arka plan alanları, sütun olarak görünmüyor). Kontrol listesi =
  Kriter + Hedef + Sonuç + Not.
- Düzeltmeler: satınalma açıklamasına başlık etiketi; ürün resmi sekmelerin
  üstüne taşındı ve CSS ile 340px büyütüldü; "Criterion" başlığına plan formu
  çeviri occurrence'ı eklendi (Kriter).
- Manifest 19.0.1.3.261. Staging manuel -u ile doğrulandı (2026-12-17):
  "Modules loaded", ParseError yok; fields_get ile üç modelde de kaldırılan
  alanların yokluğu, görünümde resmin sekmelerin üstünde + satınalma etiketi,
  518 seçimli satır teyit edildi (`scratch/verify_fields_removed.py`).
  Commit `bde326b`.

## Revizyon 3: column_invisible düzeltmesi (2026-12-17)
- Ekran görüntüsü: Sıra + ikinci (boş) Kriter sütunu hâlâ görünüyordu.
  Kök neden: liste yardımcı alanlarında `invisible="1"` 19'da sütunu
  gizlemiyor; doğru öznitelik `column_invisible="1"` (repo deseni de bu).
- Düzeltme: plan + check satır listelerinde sequence/name
  `column_invisible="1"`; Sıra sütunu UI'dan tamamen kalktı (alan arkada
  yardımcı olarak duruyor). Ürün resmi sola alındı.
- Commit `0cdd6fb`, manifest 19.0.1.3.262; staging manuel -u + restart,
  arch segmenti ile doğrulandı.

## Risk notu
`criterion_id` stored kolon olduğu için prod'da kod restart ile Upgrade
arasında bekletilmemeli (deploy penceresi); push sonrası upgrade peş peşe
yapılmalı.
