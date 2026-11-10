# Intercompany Transfer (US <-> TR) — tasarim

## Hedef

TR ve US sirketleri arasinda faturali ticari transfer: PO -> SO -> OUT (satici)
/ IN (alici) -> fatura/bill. Fiyatlar belgede serbest girilir. OUT'taki
lot/seri adlari IN'e aynen dolar. Gumruk adimi yok.

## Kilitli kararlar (2026-11-10, kullanici)

- SO onayi ELLE: satici sirket onaylar (`sale_auto_validation=False`).
- Karsi IN ELLE karsilanir: alici urun gelince validate eder; modul receipt'i
  ASLA validate etmez.
- Fiyat serbest giris; marj kurali yok.

## Mimari

- **OCA taban** (git-attach, pin `docs/thirdparty.md`): `OCA/multi-company@19.0`
  icinden `purchase_sale_inter_company` (19.0.1.0.1) +
  `account_invoice_inter_company` (19.0.1.0.6). PO onayi -> karsi SO,
  fatura -> karsi bill.
- **`matiamobility_intercompany`** (bu modul): OCA 19.0'da stok glue'si
  olmadigi icin (`purchase_sale_stock_inter_company` 18.0'da kaldi) yalniz iki
  davranis port edilir: (a) sevk edilen miktarlar receipt move line'larina
  yazilir, (b) lot/seri adi karsida aynen kullanilir.

## 19.0 canli dogrulamalar (staging fields_get + cekirdek kaynak)

- `res.partner.ref_company_ids` VAR (OCA `button_approve` bu yola dayanir).
- `stock.move.line.picked` VAR (compute stored, readonly=False).
- `stock.move._prepare_move_line_vals(quantity=None, reserved_quant=None)` VAR;
  `quantity=0` falsy oldugu icin anahtar eklenmez -> miktar ile create edilir.
- `stock.picking._action_done(self)` argumansiz; backorder `cancel_backorder`
  CONTEXT anahtari. `stock.move._action_done(cancel_backorder=False)` kwarg.
- `product.template.company_id` tek M2o (`company_ids` YOK); bos = paylasimli.
- `purchase.order.note` (html); `notes` alani YOK.
- `sale_order_line._get_location_final()` cekirdekte var ve docstring'i
  "Can be overriden for inter-company transactions" diyor.
- Odoo 19 intercompany transit lokasyonu native (`stock_location_inter_company`).

## Modul kapsami

- `stock.picking.intercompany_picking_id` (M2o self, `check_company` YOK —
  karsi transfer her zaman diger sirkete aittir).
- `res.company.intercompany_sync_notify_user_id` (aktivite hedefi).
- `purchase.order._get_intercompany_open_receipt()`: acik, iade olmayan,
  `incoming` receipt; eslesmemis olan tercih edilir.
- OUT `_action_done` sonrasi: her move icin receipt move'u bulunur, lot'a gore
  eslesen bos satir yeniden kullanilir, yoksa satir yaratilir; `quantity` +
  `picked` yazilir, lot paylasilir (`company_id=False`).
- Hata yolu: savepoint + aktivite (teslimat ASLA rollback olmaz).
- `sale_order_line._get_location_final`: musteri baska sirketse satis
  sirketinin musteri lokasyonu kullanilir.

## Kurulum (staging, 2026-11-10 yazildi, v2 kurali gecerli)

| Ayar | TR | US | Neden |
|---|---|---|---|
| `so_from_po` | True | True | OCA `button_approve` saticinin bayragina bakar; iki yon icin ikisi de acik |
| `sale_auto_validation` | False | False | SO elle onaylanir (kullanici karari) |
| `invoice_auto_validation` | True | True | OCA varsayilani, onayli |
| `intercompany_sale_user_id` | bos | bos | Zorunlu degil: OCA `_prepare_sale_order_data` `user_id=False` yazar; alan yalnizca SO'yu *olusturan* kimlik. Bos ise PO'yu onaylayan kullaniciya duser |
| `intercompany_sync_notify_user_id` | bos | bos | Bos ise `intercompany_sale_user_id` -> SO satis temsilcisi -> islemi yapan |

**Para birimi kurali v2 (kullanici karari: US alici USD girer):** PO **alici**
para biriminde acilir. OCA `_inter_company_create_sale_order` PO para birimini
`self.company_id.partner_id.property_product_pricelist` (alici ortak karti,
satici sirket baglaminda cozulur) ile karsilastirir; esit degilse SO acmaz.
Cozum kod degil yapilandirma — iki parcasi var:
- **Tedarikci Para Birimi BOS** (`property_purchase_currency_id=False`, iki
  yonde): PO varsayilani alici sirketin para birimi olur (US alici -> USD,
  TR alici -> TRY).
- **Karsi-baglam satis listesi:** alici ortak kartinin satici-baglam listesi
  PO biriminde olmali: TR baglaminda US ortagi -> USD liste (`Price List`,
  id 4); US baglaminda TR ortagi -> TRY liste (`Pricelist TRY`, id 3).
Sonuc: US alici PO'yu USD acar, SO USD olusur, fiyat aynen tasinir (butun
zincir USD). TR alici icin ayna goruntu (TRY). Iki yon de staging'de dogrulandi
(S8). v1 kurali (PO satici biriminde) YERINI v2'YE BIRAKTI.
- SO para birimi listeden gelir; `_prepare_sale_order_line_data` override'i
  para birimleri esitse PO fiyatini tasir, farkliysa dokunmaz.
- Fatura zinciri de ayni birimde akar (OCA karsi belgeyi kaynak birime zorlar).

## Kapsam disi

Gumruk adimi, marj/transfer fiyat kurali, receipt otomasyonu (auto-validate),
iade akisi, paket senkronu, multi-step/backorder otomasyonu.

## Test matrisi (staging, hepsi rollback'li)

1. TR->US seri urun: OUT lotlari IN'de ayni adla, miktar dolu, IN acik kalir.
2. US->TR lotsuz urun: miktar dolu, lot yok.
3. Kismi sevkiyat + backorder: iki satir (5+5), ayni lot ezilmez.
4. Fiyat: PO/SO serbest fiyat korunur.
5. Fatura -> karsi bill (OCA `account_invoice_inter_company`).
6. Hata yolu: acik receipt yoksa aktivite duser, OUT `done` kalir.
7. Iade picking'i varken dogru receipt secilir.
8. Transit lokasyonlu sevkiyat da senkronlanir.

## Staging sonucu (2026-11-10): 17/17 PASS

`scratch/ic_scenarios.py` (8/8) + `scratch/ic_scenarios_extra.py` (4/4),
odoo-bin shell, her senaryo savepoint, sonda rollback:

- S1 TR seri alir: 2 lot (`ICSER-001/002`) IN'de ayni adla, giris `assigned`
  (validate edilmedi), karsi transfer bagi kuruldu.
- S2 US lotsuz alir: miktar 5, lot yok.
- S3 kismi sevkiyat (4 talep / 2 gonderim): IN miktari 2, backorder acildi.
- S4 acik giris yok: aktivite PO'ya dustu, teslimat `done` kaldi.
- S5 iki kismi sevkiyat: IN toplam 4 (2+2), cift yazma yok.
- S6 fiyat: PO 123.45 -> SO 123.45; SO'da 200 yapilip onaylaninca PO 200.
- S7 lot sirketler arasi paylasildi (`company_id=False`), ad korundu.
- S8 alici para birimi kurali (v2): PO varsayilani alici biriminde (US alici
  -> USD, TR alici -> TRY), SO ayni birimde + fiyat aynen tasinir. v1 cumlesi
  (TR alir -> USD) ARTIK GECERSIZ.
- S9 fatura otomatik karsi bill acar (`posted`, tutar esit, para birimi kaynakla ayni).
  BULGU: OCA karsi taraf vergisini yeniden hesaplar; satis/alis vergisi farkliysa
  tutar tutmaz, bill `draft` kalir + chatter uyarisi. Test vergisiz urunle gecer.
- S9b otomatik onay kapaliysa karsi bill `draft` kalir.
- S10 iade picking secim disi: giris `done` + iade acikken `_get_intercompany_open_receipt`
  bos doner (iade elenir). Test notu: 19'da iade sihirbazi `action_create_returns`
  kullanir, satir miktarini elle set etmek gerekir.
- S11 transit teslimat sayilir (`stock_location_inter_company` ile dogrulandi),
  iade bayrakli kayit sayilmaz. Not: staging'de `transit` kullanimli lokasyon yok
  (sayim 0); davranis metot seviyede dogrulandi.

## OCA davranis bulgulari (canli, duzeltmelerle)

1. **Para birimi onkosulu v2 (kullanici karari: US alici USD girer):**
   `button_approve`, PO para birimini *alici ortak kartinin satis listesi*
   (satici sirket baglaminda) ile karsilastirir; esit degilse SO acmaz.
   Kural: PO **alici** biriminde acilir; liste tarafi yapilandirmayla eslenir
   (Tedarikci Para Birimi BOS + karsi-baglam satis listesi alici biriminde).
   v1 (PO satici biriminde) YERINI v2'YE BIRAKTI.
2. **Fiyat kaynagi:** OCA SO satirini `product_id` onchange'i ile kurar -> fiyat
   *saticinin fiyat listesinden* gelir, alicinin girdigi PO fiyati sessizce
   duser. `matiamobility_intercompany` `_prepare_sale_order_line_data`'yi
   override edip PO fiyatini tasir (para birimleri farkliysa dokunmaz).
3. **Giris onceden dolu:** 19'da purchase receipt move line'i talep miktariyla
   ve `picked=False` ile onceden olusuyor. "Sadece bos satiri yeniden kullan"
   mantigi miktari ikiye katliyordu (4 yerine 2 hatasi). Kural: `picked=False`
   satir yeniden kullanilir, `picked=True` (kullanici isaretlemis) satira
   dokunulmaz.
4. **Kismi sevkiyatta `button_validate` dogrulamaz:** backorder sihirbazi
   doner; senkron ancak sihirbaz `process()` edilince (ya da
   `_action_done()`) calisir. Test bunu UI akisiyla taklit eder.
5. **SO onayi PO fiyatini geri yazar:** satici SO'da fiyati degistirirse PO
   satiri onayla birlikte guncellenir (OCA tasarimi, belgeler esit kalir).

## Review turu (2026-11-10, 3 subagent - hepsi dogrulanarak uygulandi)

- Senkron motoru + wizard/paketleme + saglamlik ayrı subagentlarda incelendi.
  Kural: her MUST-FIX once canli kod/kaynakla dogrulanir (bu oturumda 3
  reviewer iddiasindan 2'si curutuldu, 1'i dogru cikti).
- Uygulananlar: sudo tamamlama (tek-sirketli kullanicida AccessError -> sessiz
  aktivite olurdu), makbuz satiri FOR UPDATE kilidi + cift-kontrol (ayni
  teslimat no-op, zincir-disi yabanci teslimat aktivite; backorder zinciri
  ayni makbuzu paylasir — S5 regresyonu yakaladi), per-move savepoint (tek
  bozuk satir hepsini bloklamaz) + skip logu, kullanici lotu ezilmez
  (conflict aktiviteye duser), lot once alicida aranir (tekrar yok), basarili
  senkron eski uyarilari temizler, explicit stock+purchase depends, wizard
  Start confirm + yazarlik yorumu, para uyumsuzlugunda warning logu, tr.po
  model satirlari tek-oneke cekildi.
- Test: S1-S8 8/8 + S9-S13 6/6 (S12 conflict izolasyonu, S13 replay korumasi)
  + W1-W3 3/3 = 17/17.
- Bilincli pas: notify son-fallback alici stok sorumlusu (mevcut zincir
  yeterli), inline list (kozmektik), iade/reversal = manuel akis (tasarim).

## Riskler

- **Iade karari (2026-11-10, kullanici):** TR-US arasi genelde iade olmuyor;
  iade akisi MANUEL kalacak, kod yazilmayacak. Iade gerekirse her sirket
  kendi iadesini acar, referansla eslestirir. Fatura iadesi (credit note)
  OCA tarafinda zaten otomatik karsi belge aciyor.

- `stock.lot.company_id=False` geri alinamaz master-data mutasyonu; alici
  sirkette ayni adli lot varsa `_check_unique_lot` hata verir -> savepoint
  yakalar, aktivite duser.
- OCA `sale.order.action_confirm` SO fiyatini PO satirina geri yazar
  (`_intercompany_update_purchase_line_price`); belgeler esit kalir.
- Alan/method adlari OCA 18.0 stok glue'siyle ayni: OCA 19.0'a migrate ederse
  cakisma olur (`auto_install`), o zaman bu modul kaldirilir.

## Wizard (2026-11-10, kodlandi - staging testi bekliyor)

- Istek: Inventory icinde "Start Company Transfer" menusu + wizard; alici
  sirketinde PO'yu acar ve onaylar, OCA karsi SO'yu saticida acar (taslak kalir,
  satici elle onaylar — kilitli karar surer). PO alici biriminde
  (`buyer.currency_id`), fiyat aynen tasinir.
- `matiamobility.intercompany.transfer.wizard` (Transient) + satir modeli:
  gonderen (varsayilan ana sirket/TR) + alici (varsayilan US) + urun/miktar/
  transfer fiyati. Guard'lar: sirketler farkli, en az 1 satir, miktar > 0,
  fiyat >= 0, hizmet tipi urun yok (P2CPAS32 dersi: sale_ok/purchase_ok sarti
  kaldirildi, bayraklar UI domain'i), kullanicinin iki sirkete de erisimi,
  urun ucuncu sirkete aitse hata (FG dersi), okunamayan urunde dost hata
  (AccessError daraltildi + company_ids/product.company_id explicit).
- Sahiplik: kayitlar sudo ile acilir ama PO `user_id` = baslatan kullanici,
  chatter mesaji sudo'suz atilir (OdooBot kirlenmesi kapandi, reviewer bulgusu).
- Yetki: menu + CSV `stock.group_stock_user`. Bilincli karar: herhangi bir
  depo kullanicisi sudo ile onayli PO uretebilir (wizard'in dogasi); istenirse
  menu `group_stock_manager`'a cekilir.
- Menu: Inventory kokunde (`stock.menu_stock_root`) tek menu, hedef `new`.
  Yeni model oldugu icin staging'de Upgrade gerekir (restart yetmez).
- Staging test (2026-11-10): W1 wizard TR->US (US onayli USD PO + TR taslak SO,
  fiyat aynen, sahip gercek kullanici) + W2 guard'lar + W3 purchase_ok=False
  urun yesil; gercek P2CPAS32 ile uctaan-uca kanit (USD 1234.56, lot aynen).
- CSV dersi (duzeltildi): model xmlid `model_` + tam `_name` (tek-onek).
  Reviewer CSV icin "cift-onek normal" dedi -> YANLIS (canli CSV curuttu);
  tr.po `model:` satiri icin "cift-onek" dedi -> DOGRU (duzeltildi). Her
  iddia ayri dogrulanir, toptan guven/yalanlama yok.
