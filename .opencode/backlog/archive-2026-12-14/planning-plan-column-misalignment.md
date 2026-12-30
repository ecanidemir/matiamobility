---
id: planning-plan-column-misalignment
title: Plan sayfasi sutun kayikligi (baslik/satir hucre uyumsuzlugu)
kind: implementation
status: done
---

## Objective
Plan sayfasında (ihtiyaç ağacı tablosu) başlık sütunları ile satır hücreleri kayık görünüyor. Kullanıcı ekran görüntüsü: başlıklar `Parça | TR | US | İhtiyaç | Planlanan | Tahm. USD`, satırlarda hücre sayısı/konumu tutmuyor (örn. `8 / 54`, giriş kutusu `200`, `138`, `$231,19` kayık).

## Acceptance
- Başlıktaki her sütunun altında doğru hücre duruyor (hizalı tablo).
- Neden kanıtlı: başlık `<th>` sayısı vs satır `<td>` sayısı (gizli/kosullu sütunlar, colspan, batch-1'de eklenen span'lar dahil).
- Arch-assertion testi (başlık hücre sayısı == satır hücre sayısı, koşullu dallar dahil).
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz. Stok/prod etkisi yok. Push yok.

## Execution
- Worker: general (ses_dbfc1f488ffesgOnYVjxxGF92F — batch-2 oturumuna eklendi, aynı worktree; yazar çakışması yok)
- Branch/worktree: feat/planning-improve-batch-2 (taban bb154d3)
- Starting revision: bb154d3
- Not: batch-2 zaten `plan.xml`'de çalışıyordu; kayıklık aynı dosyada diye aynı işçiye verildi.
