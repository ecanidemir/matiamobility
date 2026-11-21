# NCR İs Akışı (matiamobility_qc, Odoo 19)

![NCR akış şeması](ncr_flow.png)

Kaynak: `matiamobility_qc/models/ncr.py` (butonlar `action_*`, kapılar
`_check_*`). Şema `ncr_flow.dot` dosyasından üretilir
(`dot -Tpng docs/ncr_flow.dot -o docs/ncr_flow.png`).

## Buton tablosu

| Buton | Durum | Kim | Açılan / olan işlem | Kapanış şartı |
|---|---|---|---|---|
| Gönder | Taslak → İncelemede | Raportör | Stokluysa NCR konumuna ayırma (stok yetersizse durur) | — |
| İptal | Taslak/İncelemede → İptal | Raportör/manager | Ayrılmışsa stok kaynağa geri taşınır | — |
| Böl | İncelemede/Kararlı (submitted/decided) | Manager/sysadmin | Çocuk NCR'lar (submitted, kendi kararlarıyla); üst karar = Bölme | Tüm çocuklar kapalı + miktar tutarlılığı |
| Karar Ver | İncelemede → Kararlı | Manager/sysadmin | Karara göre hazır icra belgesi (altta: onaylı transfer / taslak hurda / açık tamir işi; bölmede belge yok) | — |
| Kapat | Kararlı → Kapalı | Manager/sysadmin | **Stok oynatmaz**; depocunun Envanter'de yürüttüğünü doğrular | Karara göre (altta) |
| Yeni Karar | Kararlı-tamir | Manager/sysadmin | Yeni tur (hüküm Kaldıysa) veya hurda/iade/stok kararı | — |
| Tamir: Başla / Bitir / İptal | İş: Açık → Devam → Bitti/İptal | Teknisyen veya manager | Bitir: tüketimi yürütür + lot döndürür + muayene bulgusu ve hükmü (Geçti/Kaldı; Şartlı yalnız Taviz Kaydet ile) kaydeder, NCR aynasını günceller | — |
| Taviz Kaydet | Kararlı-tamir (doğrulama Geçti) | Manager/sysadmin | Şartlı Geçiş + yalnız gerekçe (onaylayan = kararı kaydeden) | Gerekçe (concession_justification) |

## Karara göre açılan belge ve kapanış şartı

| Karar | Kararda açılan (hazır) | Kapatma şartı |
|---|---|---|
| Stoğa İade (tavizli: gerekçe zorunlu) | İade transferi (NCR → kaynak, onaylı) | Transfer `done` + miktar kapsama + taviz gerekçesi |
| Hurda | Satır başına hurda emri | Hurdalar `done` + tam miktar |
| Tedarikçiye İade | Ayrı iade transferi veya fişin standart iade akışı | İade `done` |
| Tamir | Satır başına tamir işi (tüketim BOM'dan hazır; transfer YOK) | Stoksuz: hüküm Geçti/Şartlı + doğrulama ile kapanır (Şartlı taviz wizard'ıyla); stoklu: hüküm sonrası Yeni Karar ile iade/hurda, kapanış o yeni kararın şartıyla |
| Bölme | Çocuk NCR'lar | Çocukların hepsi kapalı |

## Bilerek böyle tasarlanan noktalar (kaçırmamak için)

- **Kapatma asla stok oynatmaz.** Karar hazır belgeyi açar (onaylı transfer /
  taslak hurda / açık tamir işi), depocu Envanter'de
  yürütür, kapatma sadece `done` olduğunu doğrular.
- **Tamir kararında iade transferi kararda açılmaz** (1.3.158, 1.3.196). Tur
  tekrarlanabilir, hüküm hurda/iade getirebilir; iade transferi sonraki iade
  kararında (Yeni Karar) açılır. Tamir kapanışı stoksuz doğrudan, stoklu yeni
  kararın belgesiyle olur.
- **Karar transferi kararı verildiği an rezerve olmaz** (1.3.157).
  Eskiden satıra miktar yazıldığı için çekirdek otomatik onaylıyordu;
  şimdi satırlar miktarsız açılır, depocu kapatmada gerçeği girer.
- **Doğrulama iş bitiminde yapılır** (1.3.187). Bitiren bulgu + Geçti/Kaldı
  yazar (Bitir wizard'ı yalnız Geçti/Kaldı sorar; Şartlı yalnız Taviz Kaydet
  ile); NCR aynası güncellenir, yönetici Record New Decision ile devam
  eder. "Doğrulamayı Kaydet" yalnız bitmiş-ama-hükümsüz eski işler içindir;
  "Sonraki Tamir Turunu Başlat" kalktı (yeni tur = tamirle yeni karar).
  Kapanışta yönetici/farklılık kuralı yok; Şartlı Geçiş yalnız Record
  Concession ile verilir.
- **Tamir işi listesi karar anındaki BOM anlık görüntüsüdür.**
  Sonradan değişen ürün ağacı eski işleri etkilemez.
- Takip NCR'ı (çıkan parça): stoksuz çocuk NCR, üstte izlenir;
  Hurda seçiminde Odoo'da hurda kaydı açılmaz (kayıt amaçlıdır).
