# Detection Stage otomatik atama (kaynak bazli)

- Amac: NCR acilirken Detection Stage bos/manuel kalmasin; kaynak neyse
  sahne o olsun. Kural (kullanici, onayli):
  - IN transferinden -> Incoming Inspection (`incoming`)
  - Bitmemis MO'dan (bilesen) -> In-Process (`in_process`)
  - Bitmis MO'dan (mamul) -> Final Inspection (`final`)
  - Manuel (standalone) -> Warehouse (`warehouse`, alan default'u zaten bu)
- Kapsam (SADECE `wizards/ncr_create_wizard.py` + test, saf-Python, schema YOK):
  1. YENI `@api.model _detection_stage_for(source_type,
     picking_type_code, mo_state)` helper (saf esleme, kayitsiz test
     edilebilir): production + `to_close`/`done` -> `final`, diger MO
     state -> `in_process`; picking + `incoming` -> `incoming`, diger
     transfer tipi (outgoing/internal) -> `warehouse`; standalone/bilinmeyen
     -> `warehouse`.
  2. `action_confirm` NCR create vals'ine `"detected_at_location"` eklendi
     (confirm-anindaki gercek `picking_type_id.code` / `production.state`
     ile; wizard acilis-anindaki onbellek degil).
- Kapsam-disi (bilerek): QC-check girisleri ayni wizard'dan gectigi icin
  otomatik kapsanir (check'in picking/MO kaynagina gore); split cocuklari
  parent'tan kopyalamaya devam eder (ayni tespit olayi); tamir-takip
  (`_open_part_ncr`) standalone + `warehouse` kalir (tamirhanede bulunan
  parca, ayri biletlik konu); rapor/liste/arama/view degisikligi YOK
  (alan draft'ta duzenlenebilir kalir - otomatik secim, kilit degil).
- Canli `fields_get` (`matiamobility.ncr`): `detected_at_location`
  selection anahtarlari `incoming/in_process/final/warehouse/field`;
  `source_type` `picking/production/standalone` - hepsi mevcut, yeni alan
  adi YOK. `picking_type_id.code` + MO state degerleri ayni dosyada zaten
  kullaniliyor (satir 431+, 559) - yeni API YOK.
- Kapi: py_compile + XML (degismedi) + `lint_i18n --strict` 0/0 (yeni
  kullanici metni YOK -> `tr.po` degismez) + `check_manifest_bump` temiz
  (wizards/ schema degil -> bump YOK, saf-Python icin servis restart yeter).
- Kabul: 4 koldan acilan NCR'da Detection Stage otomatik dolar; draft'ta
  raportor duzeltebilir; CI yesil.
- Revizyon (2026-11-23, kullanici): OUT + RES -> In-Process, INT ->
  Warehouse. Canli olcum (9 aktif tip): RES ("Resupply Subcontractor")
  ile INT ("Internal Transfers") ayni `code`'u (`internal`) paylasir ->
  ayrim `sequence_code` ile (IN/OUT/INT/RES/MO; repo emsali
  `putaway_check_wizard.py:427`). Tam matris: IN -> incoming; OUT/RES ->
  in_process; MO transferi -> final (uretimden cikmis mamul stoklaniyor;
  bitmis-MO mamuluyle ayni mal - benim hukum, itiraz acik); bitmemis MO
  -> in_process; bitmis MO -> final; manuel -> warehouse; split -> parent
  mirasi; tamir-takip -> warehouse. Tum acilis yollari kapatildi: transfer
  butonu (5 tip) + MO butonu + QC check butonu (hepsi ayni wizard) +
  menuden manuel + split + tamir-takip + (tarihsel) migration.
