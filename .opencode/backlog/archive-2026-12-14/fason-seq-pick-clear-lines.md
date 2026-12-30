---
id: fason-seq-pick-clear-lines
title: Miktarlari Sifirla satir iskeletini korusun (lot/konumlu Details acilsin)
kind: implementation
status: done
priority: 1
scope: matiamobility_inventory
---

## Ariza (kullanici, staging WHTR/IN/26-00260, T2SCNN01 lot-taklipli fason girisi)
Uygunluk Kontrolu tum satirlari dolduruyor; tek urun (14 adet) icin Miktarlari Sifirla'ya basiliyor; sonra satirda miktar girilemiyor, Detaylar'dan girilmesi gerekiyor ve orada lokasyon (+lot) yeniden seciliyor.

## Kok neden (cekirdek-kanitli)
1. `stock.move.quantity` computed+inverse'dir; `action_clear_done_quantities` `move.quantity = 0` yazinca inverse `_process_decrease` qty'si tamamen tukenen satirlari UNLINK eder (lot/lokasyon bilgisi silinir). Detaylar'da sifirdan satir acmak gerekir.
2. Lot-taklipli fason giriste operasyon-listesi Done hucresi cekirdek-gerekcesi salt-okunurdur (`mrp_subcontracting`: `is_subcontract` ise `is_quantity_done_editable = has_tracking == 'none'`) — dogru davranis, degismeyecek.
3. Satirsiz hatta Oktar-yazimi (`move.quantity = X`) lot'suz satir uretip cekirdek MO-split'e girer; sahnede `ZeroDivisionError` ile kanitlandi (staging salt-okunur shell + revert'li diag). Yani hucreyi acmak cozum DEGIL, tehlikeli.

## Cozum (dar, guvenli)
`action_clear_done_quantities`: kaynagi rezervasyon-disi (gelen irsaliye vb., `_should_bypass_reservation()`) hamlelerde sifirlama DOGRUDAN satirlara yazilir (lot/lokasyon korunur, `mrp_subcontracting` context'iyle MO senkronu baskilanir — teslimat yok, MO'ya dokunulmaz); rezervasyonlu hamlelerde (cikis/internal) eski yol aynen (satirlar unlink + rezervasyon cozulur). `picked=False` aynen (Uygunluk Kontrolu geri gelir). `done`/`cancel` dokunulmaz.

## Acceptance
- Clear sonrasi Detaylar'da satir lot+lokasyonla HAZIR gelir; yalniz miktar yazilir, lokasyon secilmez.
- Operasyon-listesi Done hucresi lot-taklipli fason satirda salt-okunur kalir (cekirdek karari; degisiklik yok).
- Rezervasyon-disi disi hareketlerde davranis aynen (satirlar kalkar, rezervasyon cozuldugu gibi).
- `move.quantity` sifirlanir, `picked` temizlenir, Uygunluk Kontrolu geri gelir.
- Staging E2E (revert'li, validate YOK): clear -> satir iskeleti durur -> Detay esdegeri satir-yazim 14 -> geri al 29 -> sifir kalinti. MO qty/lot degismez.
- `lint_i18n --strict` 0/0, `py_compile` temiz, yeni stored alan yok, bump staging otomatik `-u` icin. Mevcut `test_clear_quantities` + YENI iskelet-koruma testi yesil.

## Execution
- Worker: coordinator-inline (subagent infra down; reviewer code-reviewer calisiyor).
- Workspace: C:\work\20-projects\odoo\wt-fason-seq-pickclear, branch feat/fason-seq-pick-clear from origin/main HEAD (re-read at start).
- Delivery: implement -> gates -> commit+push -> wait_ci (dispatch, run 48525462169 GREEN) -> review (code-reviewer ses_da07c0340ffeIWRGjplIsmDG42, mergeable-yes, 2 optional polish applied verbatim) -> merge -> main CI -> staging upgrade + staging E2E.
- Delivery SHA: d5267a1.
- Polish SHA: a978b01 (test var drop, docstring reflow, manifest 2.20 — zero behavior change, no re-review per delivery rules). Checks: py_compile OK, lint --strict 0/0, CI run 48526555731 success.
- Integration: origin/main re-read 21339aa (unchanged) -> fast-forward a978b01 -> main CI run 48527260834 success -> staging upgrade 2.20 (manual -u, service active).
- Staging E2E FULL PASS (TEST-CLEAR-SKEL2, incoming lot-tracked, 9.2.20 code): clear -> skeleton kept (lot+loc, qty 0, unpicked); Details-equivalent line write 3 -> move qty 3; residue 0 (psql ground truth). Zero stock moves, zero validation.
- Note: an earlier throwaway E2E used an INTERNAL picking (legacy unlink path) and correctly showed lines unlinked — that path is intentional (reservation release); skeleton preservation is scoped to bypassed (incoming-like) moves by design.
- Workspace released: wt-fason-seq-pickclear removed (verified below), remote branch retained as durable ref.
- Status: done.
