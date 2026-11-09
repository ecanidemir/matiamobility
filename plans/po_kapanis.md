# PO Kapanış — Staging (2026-11-07, prod YOK)

> Kaynak 15 salt-okunur, hedef staging. SO kalıbı uygulandı
> (`plans/so_kapanis.md`, `scratch/po_{recon,fis,cancel13,fix1,seq}.py`).

## 1) Sayılar

- 15: 248 (draft 37 + sent 2 + purchase 196 + cancel 13).
- 19: 230 (draft 39 + cancel 142 + purchase 49).
- TR 192 / US 38 iki tarafta aynı (şirket 0 fark).

## 2) Kararlar (kullanıcı onaylı)

- 13 iptal → AKTARILMIYOR (SO'dan farklı, bilinçli: 15-cancel PO arşive girmez).
- 37 draft + 2 sent → TASLAK taşındı (39/39 ok, 0 fail/drop;
  `scratch/m4_rfq_po_staging.log`, origin `15-rfq:`, onaylanmadı → fiş yok).
- 5 ölü (fiş iptal + teslimsiz: PO/26-00052, PO/26-00021, PO/24-00357,
  PO/24-00363, PO/24-00364) → 19'da iptal (5/5, fişleriyle).
- PO/23-00008 (tam teslimli, harita-dışı kalmış: 15 varyant kodu boş,
  şablon tlog'da yok; ürün 19'da var id 1057) → iptal kabuk eklendi.
- 5 hizmet PO'su kapsam dışı (4'ü tam teslimli zaten; PO/24-00336 açık
  hizmet talebi de kapsam dışı — notta).
- Kalan 49 açık PO'nun tamamında 15'te kalan talep var (yanlış-açık yok).

## 3) Fiş numaraları (onaylı, tamamlandı)

- Açık 49 PO'nun devam eden 15 fişi (assigned 25) 19'a taşındı:
  17 otomatik 1:1 + 8 IN↔IN manuel (`scratch/po_renumber{,2}.py`).
  RES fişleri (WHTR/RES/26-00018..25) 19 numarasında kaldı — 19'da eklenen
  Resupply rotasının ürünü, 15'te karşılığı yok.
- Sayaçlar: IST-in 1→156 (max 155), SLC-in 1→9 (max 8). PO sayacı next=156
  zaten tutarlıydı (işlem yok).

## 4) Teslimat özeti notları (onaylı, tamamlandı — 15 kapanışa hazırlık)

- Sorun: 19'a bakınca "ne gelmiş" görünmüyordu (açık PO'da alınan satırlar
  yok, arşivde alınan miktar yok).
- `scratch/po_recvnote.py`: 191 PO'ya (49 açık + 142 arşiv) satır bazında
  sipariş/alınan + done fiş isimleri yazıldı (191/191, 0 fail).
- Dil: TR şirket Türkçe (`siparis/alinan`, `Tamamlanan fisler`),
  US şirket İngilizce (`ordered/received`, `Done receipts`).
  Örn PO/23-00008: `E1BCAN04: ordered 50, received 50 (WHUS/IN/23-00003)`.
- Varyant kodu boş ürünlerde şablon adı kullanıldı (E1BCAN04 düzeltmesi).
  Stok etkisi sıfır.
