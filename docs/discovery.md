# Discovery - matiamobility Odoo 19 (temiz proje)

> Her seans bu dosyayı OKU, kalıcı bulguyu SONA ekle (overwrite YOK).

> **ARSIV:** Onceki kayitlar (200 bolumun 185'i) -> [docs/discovery/archive-2026-11-04_2026-11-18.md](discovery/archive-2026-11-04_2026-11-18.md)

> Yeni kalici bulgu bu dosyanin SONUNA eklenir (overwrite YOK). Arsiv dosyasi da append-only kalir.

## Staging Upgrade forward-ref arizasi: action -> asagidaki view (2026-11-15, pushlandi - Upgrade bekliyor)

- Ariza (staging): Upgrade `External ID not found: matiamobility_qc.view_qc_check_list_no_create` (`views/qc_views.xml:195`, `action_qc_check` view_ids eval`i).
- Kok neden (kod, veri degil): kayit dosyada VARDI ama action`dan SONRA tanimliydi (`2a8d0df` action`i uste, view`i alta eklemis). Odoo data dosyalari yukaridan asagiya yuklenir; ilk kurulumda/Upgrade`de action satiri `ref()` cozulurken hedef henuz DB`de yok -> eval patlar. Kayit id`si dogruydu, sira yanlisti.
- Duzeltme (`matiamobility_qc` 19.0.1.3.63 -> 1.3.64, SADECE `views/qc_views.xml` + manifest): `view_qc_check_list_no_create` kaydi (yorumuyla birlikte) `action_qc_check`ten ONCEYE tasindi + dosyaya NOTE yorumu (gelecekte action-once-view sirasi korunmasi icin). Referans degismedi (id dogruydu). Not: HEAD`te iki commit de 1.3.63 diyordu (`2a8d0df` + `5d60f8e`); sira 1.3.64 ile devam etti.
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (8 modul), XML parse 23/23 OK, py_compile OK. Yeni kullanici metni YOK -> `tr.po` degismedi. Stored alan YOK (pencere riski yok) ama view/registry icin `-u matiamobility_qc` yine SART. Stok hareketi YOK, 15`e yazma YOK, prod`a DOKUNULMADI.
- Paralel disiplin: worktree`de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) - commit SADECE 2 QC dosyasi + discovery`de SADECE bu girdi (hunk-filtreli `--cached`).
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> Upgrade`in bitmesi + menu Kontrol Kayitlari acilisi (Yeni yok) teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Faz-gecis: once kirmizi, sonra mesaj + confirm JS'e tasindi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Is (kullanici, onayli, 2 kalem): (1) Karar butonunun onay mesajinda "bertaraf" kalmis; tum confirm/uyari metinleri taranip duzeltilecek. (2) Gonder/Karar/Kapat'a basinca ONCE zorunlu alan kontrolu yapilip eksikler cekirdek kirmizisiyla isaretlenecek (mesaj YOK); eksik yoksa normal confirm + uyari mesajlari gelecek (kirmizi sessiz, mesaj ancak tamamsa).
- Madde-1 sonucu (tara + dogrula, kod degisikligi gerektirmedi): repo-geneli case-insensitive tarama (`bertaraf|disposition`, EN + TR, tum modul + `tr.po`) 0 bulgu verdi. Karar butonu EN kaynagi zaten yeni terminolojide ("Record this decision? ...", `ncr_views.xml:30`); uc confirm TR karsiligi da temiz ("Bu karar yazilsin mi? ...", "Incelemeye gonderilsin mi? ...", "Bu NCR kapatilsin mi? ..."). Stale DB cevirisi suphesi (kullanici gordugu eski metin) Upgrade ile kapanir: asagidaki tasima ayni msgid'leri code-type kayda ceviriyor.
- Madde-2 tasarim (`matiamobility_qc` 19.0.1.3.64 -> 1.3.65, SADECE 4 dosya): (1) `views/ncr_views.xml`: uc faz butonundan (submit/decide/close) `confirm=` KALDIRILDI + nedenini aciklayan XML yorumu (cancel/rework_round/approve confirm'lari aynen). (2) `static/src/js/ncr_gate.js`: `beforeExecuteActionButton` artik gate-once calisir — eksik varsa boyar + `false` doner (SESSIZ: dialog yok, RPC yok, mesaj yok); eksik yoksa `ConfirmationDialog` ile ayni metni sorar (`_t()` tik-aninda cagrilir, kullanici dilinde; modul-seviyesi `_t()` bundle-diline donardi), onayda `super` (kaydet + aksiyon), vazgecmede `false`. Dialog patlarsa fallback `super` (kayit asla strand olmaz; server guard'lar aynen). (3) `i18n/tr.po`: 3 kaydin occurrence'i `model_terms:ir.ui.view` -> `code:addons/.../ncr_gate.js:0` + `#. odoo-javascript`; msgid/msgstr AYNI (yeniden ceviri yok).
- Cekirdek-kanit (canli 19.0 kodu, `webfetch` yerine raw GitHub): `FormController.beforeExecuteActionButton` `record.save()` doner; `useViewButtons.onClickViewButton` once `clickParams.confirm` varsa dialog acar, onayla `execute()` kosar, `beforeExecuteAction` `false` donerse durur (`undefinedAsTrue`). Yani view `confirm=` gate'ten ONCE patliyordu — JS-onayi sartti, kaldirma gerekcesi bu. `dialog` servisi + `ConfirmationDialog` import yolu + `add(..., {onClose})` kalibi hook'un kendisiyle birebir.
- Kapi: `lint_i18n --strict` 0 hata 0 uyari (full-repo 8 modul + qc tekil), `node --check` OK, XML parse OK, py_compile OK. Stored alan YOK (pencere riski yok) ama view/JS/registry icin `-u matiamobility_qc` yine SART (+ assets degisikliginde restart: bundle process-basi cache'lenir). Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty) — commit SADECE bu isin 4 QC dosyasi (`git add` dosya-yollu). Bu girdi commit DISI (dosya paralel oturumda degisik).
- Siradaki (kullanicida): panel Update now + staging/prod `odoo-bin -d <db> -u matiamobility_qc` (manuel `-u` SART, auto-upgrade duruk) -> eksikli taslakta Gonder/Karar/Kapat'in SESSIZ kirmizi + dialogsuz durdugu; tam formda confirm'in geldigi (TR/EN ayni metin); onaysiz kapatmada islemsiz kalindigi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## Split wizard kaynak sorulmuyor: satirlar 1:1 sabitlendi (2026-11-15, kodlandi/pushlandi - Upgrade bekliyor)

- Ariza (kullanici, staging, onayli): bolme wizard'inda kullanici kaynak secmek zorunda kaliyor, yanlis seccincede Bolme satirlari WHUS/NCR/26-00037 kaynagindan olmali hatasi yiyordu (Split rows must come from guard'i).
- Kok neden: line_ids listesi editable bottom ile satir EKLEMEYE/SILMEYE acikti ama gorunumde source secici YOKTU; eklenen bos satir kaynaksiz kalip confirm'de guard'a takiliyordu. Ayrica silinen satir dagitim-disi kalirdi (kapsama deligi close aninda gec fark edilirdi).
- Duzeltme (matiamobility_qc 19.0.1.3.65 -> 1.3.66, SADECE 3 dosya + discovery): (1) liste create=0 delete=0 - satirlar default_get ile ana NCR'dan 1:1 otomatik gelir, kullanici yalniz karar miktarlarini yazar; kaynak SORULMAZ. (2) ncr_id gorunumde explicit readonly=1 (modelde zaten readonly; degistirilemez, salt-okunur gorunur). (3) NcrSplitWizard docstring'ine sabit-satir kontrati isaretlendi. Server guard'i AYNEN (kaynak ana NCR degilse red + RPC bypass kapali).
- Kapi: lint_i18n --strict 0 hata 0 uyari (8 modul), py_compile + XML parse 23/23 temiz. Yeni kullanici metni YOK -> tr.po degismedi. Stored alan YOK (pencere riski yok) ama view/registry icin -u matiamobility_qc yine SART. Stok hareketi YOK, 15'e yazma YOK, prod'a DOKUNULMADI.
- Paralel disiplin: worktree'de baskasinin uncommitted isleri vardi (errors-log/rules/discovery/thirdparty + discovery'de 2 yabanci hunk) - commit SADECE bu isin 3 QC dosyasi + discovery'de SADECE bu girdi (hunk-filtreli --cached).
- Siradaki (kullanicida): panel Update now + staging/prod odoo-bin -d test-matia -u matiamobility_qc (manuel -u SART, auto-upgrade duruk) -> wizard'da satir ekleme/silme ikonunun YOKLUGU + satirlarin ana NCR ile birebirligi + confirm akisi teyidi (TR/EN), sonra prod Upgrade (ayri onayli).

## MCP sayim helper (2026-11-15, repo-only - commit yok)

- `scripts/mcp_safe_count.py` yazildi (py_compile + demo 9/9 temiz): search_count gercegi + search_records karsilastirmasi + 100'luk sayfa plani + `get_model_fields` on-dogrulama; salt-okunur, env/ag/dosya erisimi yok, write YOK.

## NCR vendor-return makbuz akisi + rozet matrisi (2026-11-17, pushlandi `33e977e` - staging 114 GECER)

- Karar (kullanici, onayli): iade karari NCR'dan bagimsiz OUT acmaz; karar rafi iade eder (NCR->kaynak, done) ve IN fisine not duser; kullanici IN'deki standart Return / Return for Exchange sihirbaziyla iadeyi tamamlar, NCR kapanis done iadeyi denetler. Kapatmadan pencereyi kapatmak serbest — IN'den tekrar calistirilabilir.
- Kapsam (`matiamobility_qc` 1.3.114): `return_type` (Return / Return for Exchange, kararda zorunlu) + chatter'a tip notu; manuel NCR'da taslakken IN baglanabilir (guard carve-out + vendor/supplier onchange); rozet tum kararlara genisletildi (transfer/iade/hurda/cocuk + tamir aynen): `awaiting_transfer/transferred`, `awaiting_return/returned`, `awaiting_scrap/scrapped`, `awaiting_children/children_closed`; `stock.picking._action_done` override baglantili NCR rozetini tazeler (stored kaldi, group_by calisir).
- Dogrulama (staging, rollback'li): karar icin Return Type sarti; karar->ra iade+wizard aksiyonsuz; standart iade done->rozet `returned`; close `closed`; iptal iade eder; manuel IN baglama guard'dan gecer.
- Dersler (errors-log + Mem0): `default_picking_id` context'i `stock.move.create`'e `picking_id` sizdirir -> NCR hareketlerinde explicit `picking_id=False` sart; dialog-butonu `None` donerse istemci `act_window_close` uretir -> helper butonlar dialog'u yeniden acmali; `readonly` alanlar `force_save` yoksa web_save'e girmez (liste ici dahil).
- NOT: bu girdi commit DISI (discovery paralel oturumda degisik; kod `33e977e`'de pushlandi).

## NCR yonetici duzeltme alanlari: severity + IN bagi (2026-11-17, pushlandi - staging 117 GECER)

- Istek (kullanici): Supplier Related gibi Severity ve Source Transfer da yonetici tarafindan her zaman duzenlenebilmeli.
- Kapsam: view readonly'leri manager desenine cekildi (draft herkese + submitted yonetici); `_check_phase_lock` dar yonetici duzeltmesi vendor/supplier + severity + picking_id oldu; kaynak guard carve-out submitted+manager'a genisletildi (yalniz standalone, uretim/QC baglantisiz; duzeltme alanlariyla kombine kayda izinli).
- Dogrulama (staging, rollback'li): taslak IN baglama OK; submitted manager severity+picking kombine OK; reporter BLOCKED; karar sonrasi kilit aynen.
- NOT: bu girdi commit DISI (discovery paralel oturumda degisik).

## Impersonate Login prod kurulumu (2026-11-17, GECER)

- Staging'deki gibi prod'a da kuruldu (kullanici onayli): `OCA/server-auth` 19.0 `dirs=['impersonate_login']` prod'a 4. modul olarak attach edildi (`01a1e8b4-...`), `install_addons=['impersonate_login']` ile kuruldu: `19.0.1.0.1 installed`, toplam 89->90 modul, servis `started`. Ayar: webhook ON, auto_upgrade OFF (staging ile ayni). Staging'deki surumle birebir (`19.0.1.0.1`).
- Kullanim: `Impersonate Users` grubundaki kullanici avatar menusunden veya `res.users` listesinden Switch Login; sag ustte Back to Original User.
## MO tuketim guard kisitlamasi: qty_producing akisi kaydi blokluyordu (2026-11-17, kodlandi - reviewer + push bekliyor)

- Ariza (kullanici, staging): WHTR/MO/26-00137-002 (40 adet) Quantity Producing 0->20 + Kaydet -> \[M3H1PB04] Handle Arm Support -Cataphoresis at WHTR/Stock: need 20 Units but only 0 on hand; increase is blocked.- Kok neden (cekirdek-kanitli): Quantity Producing degisince cekirdek \_onchange_qty_producing\ -> \_change_producing\ (odoo/19.0 mrp_production.py:955-957,1411-1444) her bilesene \(qty_producing-qty_produced)*unit_factor\ yazar + picked=True; Kaydet bunu stock.move.write olarak gonderir, guard 0->20 artisini stok 0 gorunce bloklar. Kaydet duymesi degil, Kaydetin tasidigi cekirdek otomatigi. Staging teyitli: MO 71 confirmed/product_qty 40/qty_producing 0, M3H1PB04 move demand 40/qty 0, WHTR/Stock alti kuant 0.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.53): quantity dalina \_matia_qty_within_producing\ muafiyeti - yeni tuketim uretim-formulu icindeyse (\(qty_producing-qty_produced)*unit_factor\, UoM cevrimli, compare'li) stok kontrolu atlanir; formul ustu (manuel sisirme) aynen bloklu. product_uom_qty yolu degismedi. unit_factor fields_get ile teyitli (float). Stored alan YOK.
- Test: test_22 (stoksuz: producing 0 iken quantity bloklu; producing 1 iken quantity=1 gecer; quantity=2 bloklu); test_16 regresyonsuz. Kapi: py_compile + lint --strict 0/0 (modul + full-repo 8 modul).
## MO baskisi quantity olcegi (2026-11-17, pushlandi 426632f - staging Upgrade bekliyor)

- Istek (kullanici): MO uretim emri ciktisi quantity e ne yazildiysa ona gore gelsin (orn. 20/40). Produce yapisi degismiyor (rezerve edilemeyen varsa uyarip duruyor, oraya dokunulmadi).
- Kapsam (matiamobility_manufacturing 19.0.1.2.54): YENI \_matia_run_factor\ (0<qp<qty ise qp/qty, yoksa 1.0) + \_matia_needed_run_qty\ (demand x faktor) + \_matia_open_run_qty\ (max(need_run - reserved, 0)); siralama run-open ile (faktor 1 iken eski sirayla birebir); rapor header run varsa '20 / 40 Units' (yeni cevrilebilir metin YOK); Open kolonu run-open. test_23 eklendi. Kapi: py_compile + XML + lint --strict 0/0.
- Kritik not (cekirdek-kanitli, 19.0 stock_move.py:2084-2086): Check availability \picked\ satirlari atlar; qp yazildiktan sonra (picked=True) Uygunluk Kontrolu sessizce hicbir sey rezerve etmez. Dogru sira: ONCE Uygunluk Kontrolu (qp=0, picksiz) -> SONRA 20 yaz -> baski. Kullaniciya soylendi.

## MO baski raf-gercegi: rezerve = rafta bulunan (2026-11-17, pushlandi 8838d7d - staging Upgrade bekliyor)

- Sikayet (kullanici, staging): 20 yazinca stokta olmasa da hepsine 20 reserved yazdi. Istek: 20'nin 10'u stokta varsa 10 reserved + 10 open; bulunan urunde From dolu; normal calissin.
- Kok neden (canli-kanitli, MO-137 qp=20): _change_producing planli satirlari kaynaga yazar (M3H1PB04 satir 20@WHTR/Stock); satir-olusumu otomatik kuant rezervi yapar (kuant qty 0/res 20, free -20). Eski baski satir toplami = rezerve saydigi icin plansiz satirlar rezerve gorundu.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.55): YENI _matia_shelf_quants/_shelf_qty/_covered_run_qty (min(need_run, raf toplami)); Reserved kolonu covered, Open kolonu need-covered; From once stoklu kuant lokasyonlari (yedek: putaway/satir/kaynak); _matia_reserved_qty silindi (baska referans yok). Produce/wizard/guard aynen. test_23 raf-bazli. Kapi: py_compile + XML + lint --strict 0/0.

## QP-sonrasi Uygunluk Kontrolu rebuild (2026-11-17, pushlandi be15988 - staging Upgrade + test bekliyor)

- Istek (kullanici, ekran goruntulu): qp=0'da Consumed bulunan kadar gorunuyor; 20'de de oyle olmali, ayri sutun olmadan.
- Kok neden (cekirdek-kanitli): qp yazinca _change_producing planli satir + picked yazar; core _action_assign picked'leri atlar (19.0 stock_move.py:2082-2086) -> Kontrol sessiz no-op, Consumed planlanan 20'de kalir.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.56): mrp.production.action_assign override - super sonrasi kismi-run'da picked+non-manual satirlara rebuild: unpick -> _do_unreserve (19.0 stock_move.py:1037 picked atladigi icin unpick sart) -> _action_assign(force_qty=need_run). Consumed bulunan kadar olur; full run + manuel satirlar aynen; produce/wizard/guard degismedi. Covered sutun fikri geri cekildi (istenmedi). test_24 eklendi. Kapi: py_compile + XML + lint --strict 0/0.

## Kismi turda rozet/baslik yesili (2026-11-17, pushlandi 32f5eac - staging Upgrade + test bekliyor)

- Sikayet (kullanici, ekran goruntulu): Consumed dogru ama forecast sutunu tutarsiz; stok olsa bile kalan miktar icin Not Available (or. 30/30 karsilanan satir kirmizi; popover Not Available 25/50 tam-siparis bazli).
- Kok neden: rozet forecast_availability >= product_qty (tam siparis, 19.0 widget); kismi tur hicbir zaman yesil olamazdi.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.57): tur karsilanmissa forecast_availability = product_qty (rozet yesil; durum makinesine dokunmaz - durum satir-bazli); baslik _compute_components_availability tur-kapsamli (covered>=need); arama-sonucu ayni tanima gecer. Produce/wizard/guard/rezervasyon aynen. test_25 eklendi. Kapi: py_compile + lint --strict 0/0 (modul + full-repo). Popover detay tam-siparis bazli kalir (cekirdek rapor, dokunulmadi).
- Duzeltme-2 (32f5eac): bump state filtresinin onune alindi - rezerve (assigned) satirlar hic ugramiyordu, tum rozetler kirmizi kaliyordu; test_25 assign sonrasi dogrular.

## Print covered: serbest + kendi payi (2026-11-17, pushlandi 0cb44cd - staging Upgrade + test bekliyor)

- Sikayet (kullanici, ekran goruntulu): baskida T2 29 Reserved gorunuyor, oysa 5'i baska MO'da; gercekte 24 rezerve edilebildi.
- Kok neden: covered raf toplamina bakiyordu, baskasinin rezervini dusmuyordu.
- Duzeltme (matiamobility_manufacturing 19.0.1.2.60): covered = min(need, free + own-shelf-lines); olu totals helper silindi; test_26 paylasilan-rezervasyon vakasini kilitler. Ayrica final review bulgusu: fason (subcontractor) MO'lar partial path disinda birakildi (super assign atlanmamali). Kapi: py_compile + lint --strict 0/0 (modul + full-repo).

## Kismi tur: test hizalama + kendi-rezerv duzeltmesi (2026-11-17, pushlandi `2c47b9a` - staging 1.2.65 Upgrade GECER)

- Fixture hizalama (1.2.63/1.2.64): `test_17` `at_confirm` rezervasyonunu dusurup picked'i acikca yazar (duz ORM satiri `picked` birakmaz); `test_19` kapagi ebeveyn lokasyonun kuantindan kanitlar (satir forecast'i bilerek 0 - tasarim); `test_20` non-stored availability'yi assert oncesi invalidate eder.
- GERCEK HATA (1.2.65): `_compute_components_availability` serbest stoktan TUM rezervasyonlari dusuyordu, MO'nun kendi payi dahil -> tam rezerve emir "Not Available" kaliyordu. Kendi unpicked payi (`_matia_own_reserved_qty`) geri eklenir.
- Test durumu (`scratch_mfg2`, 54 test): 2 failed + 12 error; tamami bu isle ILGISIZ onceden kirmizi (6 "Enter the total time" fixture, `test_08` harf eslemesi, `test_05/09/10/13/14/15` lot NotNullViolation). Bu isin testleri `test_22/23/24/25/26` YESIL.
- Staging (test-matia) 1.2.65 Upgrade (stop -> `-u` -> start, exit 0, ERROR 0, servis active/HTTP 200) + rollback'li kanit: MO 71 `WHTR/MO/26-00137-002` (40 adet) qp=20 -> `action_assign` sonrasi satir miktarlari run ihtiyacina iner (T2HSCB01 20, M3H2TN99 40), baski basligi `Upper Body Kit 20 / 40 Units`; hucre gercekligi: T2HSCB01 Reserved 20 / Open bos / From `OTS Storage/18D`, M3H1PB04 Reserved bos / Open 20, M3M2PB11 Reserved 18 / Open 22. Rozet bu emirde `unavailable` (gercekten eksik bilesen var); run kapsanmissa `available` (`test_25`).
- 19 imza notu: rapor render `env["ir.actions.report"]._render_qweb_html("xmlid", ids)` (self, report_ref, docids, data=None).
- Prod yazma YOK (kullanici onayi bekliyor: panel Update now + manufacturing 1.2.65 Upgrade).

## NCR kapanisi: "icra etme, dogrula" + izlenebilirlik sekmesi (2026-11-17, kodlandi - push/Upgrade bekliyor)

- Canli test (staging, WHTR/MO/26-00115 -> M2F2WN01 x1): sihirbazdan NCR `WHTR/NCR/26-00043` (satir 385, kaynak Welding Storage) -> Gonder (ayirma 51520, 42->41, NCR Alani +1) -> karar Scrap (taslak hurda id 6, `New`, kaynak NCR Alani 177, hedef Inventory adjustment 13) -> Kapat (hurda `SP/00003` done, hareket 51521, NCR closed). Uc adim da DB'den dogrulandi; akis bugunku haliyle sorunsuz.
- KULLANICI KARARI: kapatma HICBIR stok islemi yapmayacak (karar veren != icra eden); hurda emri ve karar transferi depoda elle dogrulanacak, NCR yalnizca "yapildi mi?" kontrolu yapacak. `matiamobility_qc` 19.0.1.3.118: `_close_scrap` + `_close_execution_picking` SILINDI, `_close_split` -> `_check_close_split`; `_prepare_missing_execution_documents` (eksik/silinmis taslagi yeniden olusturur, ASLA calistirmaz, iptal transferi sifirlar); `_check_close_execution`/`_check_close_scrap` miktar kapsamasini da dogrular (backorder/kismi hurda kapatmayi durdurur); kapatmadan `_check_ncr_stock` kaldirildi (belge durumu kanit; aksi halde hurda/transfer bittikten sonra lokasyon bos oldugu icin kapanis kendini blokerdi).
- Bildirim: `stock.scrap.do_scrap` + `stock.picking._action_done` (karar transferi ve fis iadesi) bagli NCR'a chatter ("... was validated by X; ... can be closed") + `execution_status` tazeleme (sudo, try/except; stok dogrulamasini asla bozmaz).
- Closure & Traceability sekmesi: karar transferi + durumu, fis iade belgeleri (`picking.return_ids`), parti bazli belge listesi (ayirma/karar hareketi, hurda emri + durumlari), tamir isleri ve alt NCR listeleri - hepsi non-stored computed kopya + linkli.
- BONUS BUG (canli, kullanici bildirdi): NCR sihirbazi "Load Finished Product/Load Components" `(5,0,0)` ile satirlari silmeye calisiyor ama `ir.model.access.csv`'de `ncr.wizard.line` unlink'i kimseye acik degildi ("No group currently allows this operation"); reporter+manager satirlarina unlink=1 verildi.
- 19 BULGUSU (hurda hedefi): Odoo 19'da `stock_location_scrapped`/`scrap_location` alani YOK; `stock.scrap._compute_scrap_location_id` sirketin **en kucuk id'li `inventory` kullanimli** lokasyonunu secer -> bu DB'de "Inventory adjustment". Hurda ayrimi hareketin `scrap_id` bagindan izlenir; ayri "Scrap" lokasyonu istenirse NCR hurda emrine acikca yazdirilmali (acik karar).
- Kapi: py_compile (36 py) + XML parse (23) + `node --check` + lint --strict 0/0 (8 modul). Stored alan yok (pencere riski yok) ama view/JS/registry icin `-u matiamobility_qc` SART.
- Siradaki (kullanicida): panel Update now + staging `odoo-bin -d test-matia -u matiamobility_qc` -> (a) `WHTR/NCR/26-00042` (hurda taslagi hazir) Kapat denemesi ENGELLENMELI, (b) hurda Inventory'den elle dogrulaninca NCR'a chatter + rozet "Hurdaya Ayrildi", (c) sonra Kapat basmali; (d) Closure sekmesinde linkler; (e) sihirbaz yukleme butonlari. Sonra prod Upgrade (ayri onayli).
