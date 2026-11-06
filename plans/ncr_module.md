# NCR Modülü (`matiamobility_ncr`) — Planlama Girdisi

> Durum: TASARIM BEKLİYOR. Ayrı oturumda `brainstorm` + `odoo-19` skill ile
> planlanacak, sonra `matiamobility_ncr` modülü yazılacak. Bu dosya tasarım
> öncesi gerçekleri toplar; kararlar tasarım oturumunda verilecek.

## Kullanıcı vizyonu (2026-11-06, aynen)

- Standart kalite / OCA kurulmayacak (gereksiz özellik yükü); 19 için kendimiz
  yazacağız: `matiamobility_ncr`.
- Mal kabul (gelen irsaliye) + üretim emri formlarında hurda butonu gibi **NCR
  butonu**; sıkıntılı parçada NCR dosyası açılır, ürün **otomatik NCR alanına
  transfer** olur.
- NCR dosyası iki aşamalı: önce raporlayan ilk alanı doldurur (note), gönderir;
  karar yetkilisi karar verir. Kapanış kararları: stoğa iade, hurda, (vs —
  tasarımda netleşecek: tedarikçiye iade? yeniden işleme?).
- 15'teki NCR kayıtları veri kaybı olmadan 19'a taşınacak (PDF/HTML arşiv dahil).
- 15'teki yöntem (note alanına otomatik HTML form + print-PDF) hataya açık ama
  pratikti; 19'da düzgün kurgulanacak (aşamalı form + yetki + otomatik transfer).

## 15 gerçekleri (salt-okunur envanter, `scratch/ncr_struct.py`)

- 206 NCR transferi (203 done, 2 cancel, 1 assigned); tipler: NCR IST
  (WHTR/Stock → WHTR/NCR Alanı) + NCR SLC (WHUS/Stock → WHUS/NCR Storage).
- **206/206 notlu**: HTML tablo formu (`1) Uygunsuzluğun Tanımı ve Düzeltme
  Önerisi` + `2) Karar` + ...). Form metni parse edilebilir (bölüm başlıkları
  sabit) — tasarımda "eski notu yeni alanlara bölme" kararı gerekli.
- 147 kayıtta 193 ek (çoğunlukla resim) — `ir.attachment` üzerinden taşınacak;
  PDF çıktısı da ayrıca arşivlenebilir.
- 274 hareket satırı (ürün + miktar) — yeni modelde NCR-satır karşılığı.
- NCR sonrası akış (NCR → hurda/stoğa iade sayıları) henüz çıkarılmadı —
  tasarım oturumunda bakılacak.

## 19 kısıtları (doğrulanmış)

- Quality uygulaması 19 CE'de YOK (diskte `quality*` yok; `quality_control`
  kurulamıyor). Karar defteri: OCA da yok, custom yazılacak.
- 19'da iade (Returns) ayrı tip değil (16.4'te kalktı); NCR tasarımını
  etkilemez (NCR internal transfer + karar akışı).
- `matiamobility_base` deseni geçerli: infra-as-code (`noupdate="0"`),
  `depends` minimal, `_()` çeviri, OCA yok.

## Tasarım oturumu gündemi (öneri)

1. NCR yaşam döngüsü + durumlar (taslak → incelemede → karar → kapalı?) ve
   yetki matrisi (raporlayan / karar veren grupları).
2. Otomatik transfer: hangi lokasyondan NCR alanına (kaynak belgeye göre:
   gelen irsaliye konumu / üretim konumu), şirket bağımsız mı?
3. Kapanış aksiyonları ve stok etkileri (iade/hurda/tedarikçiye iade/yeniden
   işleme) — hurda (`stock.scrap`) ve iade (internal) entegrasyonu.
4. Buton yerleşimi: `stock.picking` (gelen) + `mrp.production` formunda NCR
   butonu (wizard ile NCR açma).
5. 15 migrasyonu: 206 not + 193 ek + 274 satırın yeni modele eşlenmesi;
   eski HTML notun alanlara bölünmesi; PDF arşiv stratejisi.
6. Rapor: açık NCR listesi, karar bekleyenler, hurda/iade özetleri.
