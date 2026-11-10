- Not: sifir-stok kartlarda lokasyon bos/None gorunur (cekirdek `_compute_single_location`, stok yoksa normal); kart varligi kaybolmaz.

## Sade wizard 1.0.4 (2026-11-11, staging GECER 14/14 + 9 unit)

- MO no kaldirildi (context default sunucuda dolar), format bandi kaldirildi (uyari confirm'de), is emri satiri ad+sure (beklenen/operasyon kolonlari kalkti), tuketimde Gereken Seri kolonu kaldirildi, lot dropdown'u stokta olana kisitli (`available_lot_ids`, kaynak konum). Mamul lot/seri MO formundan prefill edilir; lot+isim ikisi birden hata verir.
- Reviewer bulgulari kapatildi: compute yanlis siniftaydi (kritik, upgrade patlatirdi), dakika karsilastirmasi UoM yerine `float_compare`, sifir-miktar satira lot atanmaz, dekorasyonlar <list> seviyesinde (satir boyar), done satir readonly. 14 senaryo (S12 prefill, S13 stokta-lot, S14 cift-secim) + 9 unit yesil.
