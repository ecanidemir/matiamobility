---
id: fason-seq-prod-260
title: Prod IN/26-00260 blok incelemesi (PO/26-00088, T2SCNN01 x24)
kind: analysis
status: done
priority: 1
scope: prod (salt-okunur inceleme, yazma YOK)
---

## Soru
Prod upgrade (9.14) sonrasi PO/26-00088 icin WHTR/IN/26-00260 (T2SCNN01 x24) dogrulanmak istendi, "birsuru uyari" cikti. Bug mi, kural mi?

## Hüküm
KURAL CALISIYOR, bug yok. Kod degisikligi YOK.

## Kanit (prod salt-okunur, odoo_19 MCP + psql yok)
- IN/26-00260: assigned, origin PO/26-00088, 7 satir; yalniz T2SCNN01 satirinda yapilan 24 (talep 29). Tum satirlar `is_subcontract`.
- PO satiri 1481: T2SCNN01 siparis 40, `qty_received` 11 -> 11+24=35 <= 40.
- Fason BOM 486 (template-seviye, company 1, subcontractor LEHMANN): 20 bilesen (cogunluk mm/m).
- RES/26-00431 (origin `PO/26-00088,WHTR/SBC/26-00868`): confirmed, done 0 -> gonderilen net 0. Grup 2221 = T2SCNN01 bilesenleri, 40 adetlik tam talep.
- Fasoncu lokasyon (co.1 `Subcontracting` id 27) kuantlari: bilesenlerin cogu NEGATIF (orn. Deri -14960mm, Fiber -13030mm, D Metal -22). Yani 11 adet + diger zincirler kayitsiz tuketimle uretilmis; fasoncu mahsubu ~0.
- 20 uyari satiri = BOM'un 20 bileseni, tasarlanan mesaj (`exceeds available components: sent 0 + 0 at subcontractor`).
- Grup kapsama dogru: satir 1481 -> tek SBC MO grubu 2221, RES'teki 2221 satirlari BOM ile birebir. Multi-grup yanlis-pozitif yok.

## Kullanici aksiyon plani (bu fiş icin)
1. Once WHTR/RES/26-00431 dogrulanmali. Engel: stokta 2 bilesen yetersiz (WHTR/Stock child_of, psql degil MCP quant): Kablo T1CBRN01 (138) 0 vs 10400mm; Velcro Hard-50 T1HLRB51 (1128) 151 vs 19200mm. Diger 18 bilesen yeterli.
2. Once kablo + velcro temin edilir (XX adimi: 35 adet icin >=9100mm kablo + >=16800mm velcro; tam 40 icin >=10400mm + >=19200mm), sonra RES dogrula, sonra IN/26-00260 dogrula (35 <= 40 kapsanir).
3. Gecis etkisi: kural oncesi acilmis tum fason IN'ler ilk seferde RES isteyecek (11 adetlik eski teslimat gibi kayitsiz tuketimler kapanana kadar). Beklenen davraniş, bug degil.
