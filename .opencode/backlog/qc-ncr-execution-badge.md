---
issue: 11
id: qc-ncr-execution-badge
title: Yurutme durum rozeti (liste + form, turetilmis)
kind: implementation
status: done
---

## Objective
Kullanici karari (16.11.2026): yeni state YOK; turetilmis yurume-durumu rozeti. Kritik sart: Uygunsuzluklar LISTE sayfasinda sutun + filtre olarak gorunur.

## Tasarim (onayli)
- Yeni stored computed alan (orn. `execution_status`, Selection): deger kumesi —
  - `awaiting_repair` / "Tamir Bekliyor" (rework decided, henuz baslamamis is)
  - `in_repair` / "Tamirde" (yuruyen is var)
  - `awaiting_verification` / "Dogrulama Bekliyor" (isler bitmis, dogrulama yok)
  - `ready_to_close` / "Kapanisa Hazir" (dogrulama tamam)
  - `in_execution` / "Uygulamada" (decided, rework-disi, icra bekleyen)
  - bos (draft/submitted/closed/cancelled — state zaten net)
- depends: state, decision, rework_job_ids.state, verification alanlari, verdict (eksiksiz liste implementasyonda).
- Form: statusbar yaninda belirgin rozet (salt-okunur). Liste: varsayilan gorunur sutun + search filtresi + group_by.
- Gecis/mantk degisikligi YOK (salt-gorunurluk).

## Accept
- Liste sayfasinda rozet sutunu + filtresi calisir (TR/EN).
- Formda rozet fazi dogru gosterir (4 tamir senaryosu + normal karar).
- Mevcut kayitlar: stored alan `-u` ile dolar (backfill upgrade'de; bos kalan olursa compute tetiklenir).
- Kapilar: lint strict 0/0 + py + XML; review BLOKLAYICI YOK; push ayri onayli.

## Execution
- worker: general (execution badge), sessionID ses_e1e835ccaffe72Td4WzFftccCx
- base: 1070308 (remote main) -> hedef 1.3.92
- reviewer: ses_e1e7f4fc8ffeeG0Ok7lqICdEVf (BLOKLAYICI YOK; depends tam, salt-gorunum dogrulandi, 3 POLISH not)
- 16.11 gece: 1.3.91 push'laninca yol acildi (HEAD/remote esit, qc tree temiz) -> is baslatildi. EK KAPSAM: 3 yan-blok sekme-altina (CAPA/Sorusturma/Mevzuat, butun + kosul-ayni).
- 16.11 gece: is tamam (commit `31c2401`, 4 dosya, push YOK; --no-verify, lint manuel 0/0). Parent teyidi: diff 4 dosya + lint qc/full 0/0 + py OK + XML OK. Review sonrasi push + staging `-u` (stored alan: push->Update->Upgrade pes pese) + restart + ekran teyidi.
- 16.11 gece: review BLOKLAYICI YOK. Parent: `git show --stat` 4 dosya + tum kapilar yesil -> push `1070308..31c2401` done (remote `31c2401`). Siradaki: staging `-u` (stored alan, pencere kurali) + restart + sert yenileme + ekran teyidi (liste sutun/filtre + 4 tamir senaryosu, TR/EN).

- KAPANIS 2026-12-11: kod stagingde canli teyitli, ekran teyidi kullanici feragatiyle atlandi.
