# RES Over-Supply to PO/MO Growth (purchase 1.5.0)

## Istek
RES (fasona gonderim) fisinde ihtiyac`t`tan fazla bilesen gonderilirse, Doğrula
bizi uyarsin: `xxx urunu icin talep yy, sen zz gonderiyorsun; ilgili PO ve MO
artirilacak, emin misin?` Onay verilirse PO + MO (+ giris hamlesi) temiz sekilde
büyüsün; PO ve MO chatter`ina not düşülsün. Fasoncu mutabik, birim fiyat sabit.

## Kararlar (kullanici)
- Tetikleme: otomatik degil, **buton + onizleme + onay** (Doğrula akisinda wizard).
- Kapsam v1: **tek bilesenli fason receteler**; cok bilesenlide engelle + uyar.
- Chatter: PO + MO`ya artis notu sart.

## Tasarim
- `stock.picking.button_validate` override (`matiamobility_purchase`, RES kosulu:
  internal + internal->internal + origin tek PO): fazla gonderim varsa standart
  validate yerine wizard dondurur. Wizard onaysiz validate yapilmaz.
- Wizard `matiamobility.res.oversupply.wizard` + satir `...line`: her fazla bilesen
  icin mamul, talep/gonderim/fazla, delta mamul (`floor(fazla / birim)`), yeni PO/MO
  miktari, maliyet etkisi (delta x price_unit). Mesaj formati:
  `<comp>: talep <yy> <uom>, gonderim <zz>; <finished> PO <a>-><b>, MO <c>-><d>; emin misin?`
- Uygulama sirasi (hepsi ayni transaction, once tum satirlar validate edilir):
  1. PO satir `product_qty += delta` (purchase state`te standart `_create_or_update_picking`
     giris hamlesini senkronlar; draft PO`da MO henuz yoksa sadece PO + chatter).
  2. Fason MO `change.production.qty` ile (`mo, product_qty=new`) — ham + mamul
     olceklenir, scheduler tetiklenir.
  3. Chatter: PO + MO + picking uzerine Ingilizce not (tr.po cevirisi).
  4. Donus: `picking.button_validate()` yeniden cagrilir (fazla artik yeni talebe
     esit, wizard tekrar acilmaz; diger eksik satirlar varsa standart backorder acar).
- Guard`lar (v1, untouched disiplini): PO state draft/purchase; `qty_received==0`;
  MO tek eslesme, state confirmed/progress, `qty_produced==0`; recete tek satirli ve
  satir bileseni = fazla bilesen; `delta>=1` yoksa buffer olarak kalir (uyari, engel yok).
  Cok bilesenli / cok eslesmeli / kismi teslimatli durumda UserError + gerekce.
- Yeni stored alan yok (transient wizard); deploy penceresi riski yok.

## Dogrulama
- `py_compile` + `lint_i18n --strict` 0 hata.
- odoo-reviewer (kritik yok).
- Staging (ayri onay): RES`te fazla miktar gir -> wizard mesaji TR/EN -> Onayla ->
  PO/MO/chatter teyit -> Doğrula tamam.

## Canli bulgu (2026-11-10, staging)
- PO satir `write` acik fason MO'yu OTOMATIK buyutuyor (37->38 shell teyitli):
  `action_confirm` once `old_mo` snapshot alir, yazidan sonra MO hedefteyse
  `change.production.qty` atlanir, chatter gercek degerlerle yazilir.
  Eski bayatlik kontrolu tam bu yuzden patliyordu (once PO yazilip sonra
  MO okunuyordu).

## Ornek (canli veri)
PO/26-00149 satir 38 `[M3C2MN09]` 76; recete 156 tek satir 1x M3C2TN06.
RES 82 gonderirse delta 6 mamul: PO 76->82, SBC MO (WHTR/SBC/26-00570) 76->82,
giris hamlesi senkron, maliyet +6x birim fiyat.
