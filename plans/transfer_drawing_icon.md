# Transfer + NCR + MO satirlarinda Drawing ikonu (PDF popup)

## Amac
Transfer (picking Operations), detayli operasyonlar, MO bilesenleri ve NCR
parti satirlarinda urun adinin yaninda Drawing ikonu; tiklayinca urunun
`<Internal Reference>.pdf` belgesi modal popup'ta (product.document formu,
`target=new`) acilir. PDF yoksa ikon gizli.

## Kapsam
- `stock.move` (picking Operations + MO Components/byproducts — ayni model):
  `has_product_pdf` + `action_open_product_pdf`.
- `stock.move.line` (detayli operasyonlar + transfer listeleri): ayni alan + aksiyon.
- `matiamobility.ncr.line` (NCR parti satirlari): ayni alan + aksiyon (QC icinde,
  inventory'e bagimlilik yok — secim kurali kopya, bilerek).
- View'lar: picking formu `move_ids` listesi, `stock.move.line.list`,
  MO formu `move_raw_ids` / `move_byproduct_ids`, NCR `line_ids` listesi.
- BOM satirlari DISI (recete, transfer degil).

## Kural
- PDF secimi mevcut kuralin aynisi: `default_code.pdf` exact, sonra
  case-insensitive tekil; kodsuzda tek PDF. (`product_template._pick_product_pdf`
  inventory'de yeniden kullanilir; QC'de ayni mantigin kopyasi.)
- Popup: `ir.actions.act_window`, `res_model=product.document`,
  `res_id=picked.id`, `view_mode=form`, `target=new` — many2one popup ile ayni
  sinif (kullanicinin isaret ettigi product.document sayfasindaki davranis).
- Ikon: `fa-file-pdf-o` + `string="Drawing"` (metin kalir, ikon eksikse bile
  islev korunur). Yeni metinler EN + TR (`Drawing` -> `Cizim` degil `Çizim`;
  mevcut `Drawing`/`Çizim` eslesmesi aynen).
- `has_product_pdf` store=False, batch compute (tek search).

## Kabul
- PDF'li urunde ikon gorunur, tiklayinca dogru `product.document` popup'ta acilir.
- PDF'siz urunde ikon yok.
- `lint_i18n --strict` 0/0, `check_manifest_bump` temiz, py_compile + XML parse OK.
- Staging `-u` sonrasi TR/EN teyidi; prod Upgrade ayri onayli.

## Dogrulama (fields_get, staging canli)
- `product.document`: `name/res_model/res_id/mimetype/datas` VAR; formda `datas`
  binary (popup'taki PDF onizleme bu alan).
- `product.product.has_product_pdf` VAR (readonly, non-stored) — varyanttan okunur.
- `stock.move.product_id` (product.product, required) VAR; `product_tmpl_id` YOK
  (move uzerinden `product_id.product_tmpl_id` kullanilir).
- `stock.move.line.product_id` VAR; `matiamobility.ncr.line.product_id` VAR
  (required); `mrp.bom.line.product_id` VAR (kapsam disi, teyitli).
- Picking formu `move_ids` inline `<list>` + `action_show_details`
  `invisible="not show_details_visible"` emsali (buton + `column_invisible`
  tasiyici deseni gecerli); `stock.move.line.list` (id 708) ve MO formu
  `move_raw_ids` inline `<list>` teyitli.

## Revizyon (2026-11-23): popup PDF'in kendisini gosterir + varyant crash duzeltmesi

- Sikayet: ikon belge formunu aciyordu (Kaydet/Vazgec'li duzenleme ekrani);
  istenen PDF'in dogrudan popup'ta goruntulenmesiydi. Ayrica varyant
  sayfasinda (`product.product`) butona basinca
  `product.product.action_open_product_pdf does not exist` crash'i:
  varyant formu sablon formunu miras alir (buton orada render olur),
  alanlar `_inherits` ile delege olur ama metotlar olmaz.
- Cozum: YENI transient preview (`inventory: matiamobility.product.pdf.preview`,
  `qc: matiamobility.ncr.pdf.preview` — bagimsizlik icin ayri model):
  readonly form + `sanitize=False` Html icinde iframe
  (`/web/content/ir.attachment/<id>/datas?download=false`, kanit deseniyle
  ayni); aksiyon preview kaydini acar, baslik dosya adidir. Kaydet/Vazgec yok
  (`create=0 edit=0`). ACL: inventory `base.group_user` (1,0,1,0); qc reporter
  + sysadmin.
- Varyant crash: YENI `inventory/models/product_product.py` — iki aksiyon
  sablona delege (`action_open_product_pdf`, `action_open_product_pdf_history`).
- Not (cekirdek davranis, degistirilmedi): varyantta Documents sayaci 0
  gorunur cunku belgeler sablona (`product.template`) baglidir (staging olcumu:
  variant 4 -> 0, template 4 -> 1). Cizim varyantta Drawing ikonuyla acilir.
- Bump: inventory 2.10 -> 2.11, qc 3.218 -> 3.219 (manufacturing degisikligi yok).

## Revizyon v3 (2026-11-23): cercevesiz modal + varyant crash (FINAL)

- Kullanici geri bildirimi: belge formu degil PDF'in kendisi acilsin (v2 yapildi);
  sonra cerceve sikayeti (v3): sheet kaldirildi, iframe kenardan kenara
  (75vh) — sadece ince baslik cubugu kalir. Tarayici PDF goruntuleyici
  (yakinlastirma, metin ekleme vb.) korunur.
- Degerlendirildi, KULLANILMADI: cekirdek `useFileViewer` istemci aksiyonu
  (documents kanbanindaki cercevesiz goruntuleyiciyle birebir). Gerekce:
  kullanici bizim gorunumu yeterli buldu ("bizimki daha iyi, metin ekleme
  gibi ozellikleri varmis"); ozel JS + lifecycle riski gereksizdi. Gecmis
  satirlardaki eski fileViewer ret karariyla tutarli.
- Varyant crash duzeltmesi (v3'te): `product.product` formu sablon formunu
  miras alir, metotlar `_inherits` ile gelmez -> `product_product.py`
  delegasyonu (PDF + History). Ayni oturumda staging log kanitli.
- Imza ekleme sorusu (ayri is, yapilmadi): iframe tarayici goruntuleyicisine
  Odoo'dan arac eklenemez; imza gerekiyorsa NCR/is kaydina `signature`
  widget'i ayri biletle.
- Bump: inventory 2.11 -> 2.12, qc 3.219 -> 3.220.
