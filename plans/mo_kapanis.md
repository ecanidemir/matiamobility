# MO Kapanış — Staging (2026-11-07, prod YOK)

> Kaynak 15 salt-okunur, hedef staging. SO/PO kalıbı uygulandı.

## 1) Sayılar

- 15: 3358 (done 1455 + cancel 1629 + confirmed 177 + draft 89 + progress 8).
- 19 (temizlik sonrası): 2128 (confirmed 425 + cancel 1609 + draft 94).
- Eksik yön 15→19: 1623, tamamı cancel → aktarılmıyor (PO kuralıyla tutarlı,
  kullanıcı onaylı).

## 2) Çift-kayıt temizliği (onaylı)

- Fason migrasyonu iki tur çalışmış: WH/MO taslak/iptal kopyalar +
  SBC/15-isimli canlı kopyalar, aynı (origin, ürün, adet).
- Silinen: 1006 (904 SBC ikizi + 102 MO ikizi) + 5 WHUS taslak ikizi +
  562 isimsiz iptal fason kabuk = **1573 kayıt, 0 fail**.
  Hepsi draft/cancel, kuant 0. Stok etkisi yok.
- Kural (kullanıcı): isimler 15'le birebir; bitmiş/başlamış/taslak aynen
  taşınır, iptaller taşınmaz. Doğrulama: eksik yönde iptal-dışı isim YOK.

## 3) Açık durum + final sayım

- 19 açık: 94 draft + 425 confirmed (içinde 19 PO onayından otomatik
  açılan ~240 fason ÜE — canlı, 15 karşılığı yok, doğru).
- Açık doğrulama + 5 ölü fason iptali + 385 üretilen-seri chatter notu
  (`scratch/mo_open.py`, `mo_serialnote2.py`; TR/US dil ayrımı).
- Hayalet temizliği: 1006 WH/MO + 5 WHUS taslak + 312 WHUS/MO arsiv
  çifti silindi (1573 kayıt, 0 fail; ikiz-twin teyitli). 19 final:
  1972 (89 draft + 420 confirmed + 1463 cancel).
- Final denetim (`scratch/mo_final.py`, `mo_adet.py`): şirket 0, tarih 0,
  açık-adet 0 (279+243 açık MO kalanı birebir), ürün-kod gerçek fark 0.
  1455 adet farkı = done→iptal kabuk (tam sipariş adedi, tasarım gereği;
  üretilen chatter'da). 6 cancel/cancel = ölü fasonlar (tutarlılık OK).
  19: 2128 (94 draft + 425 confirmed + 1609 cancel).
- Üretilen-seri notları (`scratch/mo_serialnote2.py`, chatter):
  15'te seri-ürünlü 385 done MO'nun tamamına üretildiği seri yazıldı
  (385/385; TR 235 Türkçe, US 150 İngilizce). Örn WHUS/MO/23-00009 →
  TEKRMD03 16B08A06R (SO/23-00007'nin teslim serisiyle aynı — zincir kapandı).
  19 mrp.production'da note alanı yok, chatter kullanıldı.
