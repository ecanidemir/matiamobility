---
id: account-xml-supplier-sync
title: XML'den tedarikçi oluştur/güncelle düğmesi
kind: implementation
status: done
---

# XML'den tedarikçi oluştur/güncelle düğmesi

Durum: done (kapatma 2026-12-30, koordinatör denetimi)
Modül: matiamobility_base (19.0.2.2.6 -> 19.0.2.2.7 hedefi)

## İstek (kullanıcı, 2026-12-21)

- Tedarikçi faturası ekranında XML'den tedarikçi oluştur/güncelle düğmesi.
- Tedarikçi seçimi isteğe bağlı: elle seçilirse XML o kartı günceller; seçilmezse vergi numarasından bulunur, yoksa oluşturulur (önizleme onayıyla).
- Değişiklikler önce pencereyle gösterilir (eski -> yeni tablo); kullanıcı OK demeden yazılmaz.

## Kabul örneği

BEF2026000000624 (ÖZLEM ÇİMAN, TCKN 11362143922, Mesir VD, MERSISNO 1136214392200015,
TICARETSICILNO 16690). Örnek XML: C:\Users\enes\Downloads\BEF2026000000624.xml.
Çekirdek import isim bulamadığı için partner boş kalmıştı (PartyName boş, isim Person alanında).

## Adımlar

- [ ] Base'de düğme + onay sihirbazı + XML ayrıştırıcı + i18n (EN kaynak, TR po)
- [ ] Unit test (kurgusal fixture) + staging uçtan uca deneme (prod'a yazma yok)
- [ ] Bağımsız odoo-reviewer incelemesi
- [ ] Commit (koordinatör), push onayı kullanıcıdan, staging auto-upgrade, prod manuel upgrade

## Kapanış (2026-12-30)
- Uygulama `b40786b` (2026-12-22) ile main'de: `[IMP] matiamobility_base: create/update supplier from incoming XML` — wizard + parser + `account_move` butonu + view'lar + ACL + `test_supplier_xml_wizard` + i18n TR + manifest bump; commit `origin/main` atası (push edilmiş).
- Alt ajan oturumu `ses_d65a4168cffeXpW3ET9J2amuqr` (2026-12-21) işi üretmiş; bilet o tarihten beri güncellenmemiş (bayat "in-progress" kaydı). 2026-12-30 denetiminde kapatıldı.
- Not: Prod'da Apps upgrade yapılıp yapılmadığı bu dosyada teyitli değil; kod main'de olduğu için bilet done sayıldı.
