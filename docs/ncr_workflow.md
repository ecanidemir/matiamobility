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
| Böl | İncelemede (manager) | Manager | Çocuk NCR'lar (submitted, kendi kararlarıyla); üst karar = Bölme | Tüm çocuklar kapalı + miktar tutarlılığı |
| Karar Ver | İncelemede → Kararlı | Sadece manager | Karara göre taslak icra belgesi (altta) | — |
| Kapat | Kararlı → Kapalı | Manager | **Stok oynatmaz**; depocunun Envanter'de yürüttüğünü doğrular | Karara göre (altta) |
| Yeni Karar | Kararlı-tamir | Sadece manager | Yeni tur (hüküm Kaldıysa) veya hurda/iade/stok kararı | — |
| Tamir: Başla / Bitir / İptal | İş: Açık → Devam → Bitti/İptal | Teknisyen veya manager | Bitir: tüketimi yürütür + lot döndürür | — |

## Karara göre açılan belge ve kapanış şartı

| Karar | Kararda açılan (taslak) | Kapatma şartı |
|---|---|---|
| Stoğa İade (tavizli) | İade transferi (NCR → kaynak) | Transfer `done` + miktar kapsama |
| Hurda | Satır başına hurda emri | Hurdalar `done` + tam miktar |
| Tedarikçiye İade | Ayrı iade transferi veya fişin standart iade akışı | İade `done` |
| Tamir | Satır başına tamir işi (tüketim BOM'dan hazır) | Hüküm Geçti/Şartlı + doğrulama (bulgu + doğrulayan + tarih); Şartlı'da taviz kaydı; transfer `done` |
| Bölme | Çocuk NCR'lar | Çocukların hepsi kapalı |

## Bilerek böyle tasarlanan noktalar (kaçırmamak için)

- **Kapatma asla stok oynatmaz.** Karar taslağı açar, depocu Envanter'de
  yürütür, kapatma sadece `done` olduğunu doğrular.
- **Tamir kararında iade transferi kararda açılmaz** (1.3.158). Tur
  tekrarlanabilir, hüküm hurda/iade getirebilir; transfer kapanışta
  taslak oluşur (tamirli miktar/lot belli olduktan sonra).
- **Karar transferi kararı verildiği an rezerve olmaz** (1.3.157).
  Eskiden satıra miktar yazıldığı için çekirdek otomatik onaylıyordu;
  şimdi satırlar miktarsız açılır, depocu kapatmada gerçeği girer.
- **Tamir işi listesi karar anındaki BOM anlık görüntüsüdür.**
  Sonradan değişen ürün ağacı eski işleri etkilemez.
- Takip NCR'ı (çıkan parça): stoksuz çocuk NCR, üstte izlenir;
  Hurda seçiminde Odoo'da hurda kaydı açılmaz (kayıt amaçlıdır).
