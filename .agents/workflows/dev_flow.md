---
description: matiamobility Odoo Hub Gelistirme Akisi
---

# Gelistirme Akisi — matiamobility Odoo Hub

Bu workflow, `matiamobility` projesinde (Odoo 19 CE, iki instance: prod + staging, tek server) yapilacak her degisiklik icin izlenmesi gereken adimlari tanimlar.

## 1. Planlama

- Yapilacak degisiklik `plans/` klasoru altina bir plan dosyasi olarak yazilmali.
- Hafiza recall: `.agents/memory/HOT.md`'yi oku + ilgili parmak izini Mem0 `search_memories` ile ara; bilinen desen varsa bastan uygula. `docs/discovery.md`'yi oku.
- Etkilenen modul/ler belirlenmeli: `matiamobility_base`, (ileride) diger `matiamobility_*` modulleri.
- Muhasebe kaydini etkileyen karar varsa ONCE diger modele sorup teyit al (daimi kullanici kurali).
- EE-only modul kullanimi gerekmiyor mu kontrol et (CE projesi). Odoo 15 kalibi (`tree`, `attrs`) ve Odoo 20 kalibi (`ir.access.csv`) kullanma.

## 2. Gelistirme

- Kod degisiklikleri ilgili `matiamobility_*` modulu icinde yapilmali:
  - **Python**: `models/`, `wizards/` — `__init__.py`'de import edilmeli
  - **XML Views**: `views/` — form/list/kanban/report (`list`, `tree` DEGIL)
  - **Data**: `data/` — server actions, automation rules, cron jobs (`noupdate="0"` infra-as-code)
  - **Security**: `security/` — `ir.model.access.csv`, record rules
- **Manifest guncelle**: Yeni `data` dosyasi eklendiyse `__manifest__.py` `data` listesine ekle (sira onemli: security -> views -> data).
- **External dependency**: Yeni Python paketi gerekirse `external_dependencies: {"python": [...]}` ekle.
- **Skill-first**: Odoo Python/XML yazmadan ONCE ilgili skill'i yukle (odoo-19, odoo-dev, ...); supheli alan/yapi icin `fields_get` ile dogrula.
- **Cift dil (EN + TR, ZORUNLU)**: Ekranda gorunen her metin kaynak kodda Ingilizce yazilir (`_()`, `string=`, `help=`, `_description`, XML metinleri, JS `_t()`) ve modulun `i18n/tr.po` dosyasina Turkce karsiligi eklenir. Yeni modulde `i18n/tr.po` dosyasini da olustur. Odoo 19'da her `.po` kaydinda `#. module:` + `#:` zorunlu.

## 3. Test

- **Otomatik test**: modul `tests/` (TransactionCase, rollback'li). Recete + N>0 kurali: `odoo19-core` `modules/testing.md`. Manuel akis testleri tamamlayici.
- **Dogrulama**: `odoo_19` MCP ile `search_read`/`fields_get` uzerinden veri dogrula (`aggregate_records` `__count` Fault verir — dagilim icin `search_records` kullan).
- **Computed field kontrolu**: `stored=True` computed field degisti ise Server Action ile `modified()` tetikle.
- **i18n kapisi**: `python scripts/lint_i18n.py` 0 hata verene kadar duzelt. (kaynak Ingilizce + `i18n/tr.po` Turkce tam).
- **Manifest bump kapisi (otomatik)**: `scripts/check_manifest_bump.py` pre-commit'te ikinci kapi olarak kosar; `models/` veya `migrations/` degisip `__manifest__.py` version ayni kalirsa commit durur (acil durum: `SKIP_MANIFEST_BUMP=1`).
- **Master veri (F2)**: 15'ten okuma `MATIA_*` User-env ile salt-okunur XML-RPC; 19'a yazma `odoo_19` MCP (preview -> validate -> execute, her yazma ayri onayli).

## 4. Dokumantasyon

- Yeni fonksiyon/mantik eklendiyse ilgili `.md` dosyasi guncellenmeli:
  - Modul yapisi -> modul `README.md`
  - Mimari degisiklik -> `docs/`
  - Kalici bulgu -> `docs/discovery.md` sonuna ekle (overwrite YOK)
- **Her degisiklikten sonra** ilgili dokumani guncelle.

## 5. Deploy (CI kapili: dalda bekle, main'e yesilde mergele)

Dogrudan `main`'e push YASAK (hotfix haric). Deploy yalniz `main` push'unda
tetiklendigi icin CI bitmeden `main`'e cikmak bozuk kodu staging'e indirir.
Test ~3-4 dk surer; beklemek sorun degil, cunku bekleme dalda olur, deploy
`main` merge'inden sonra baslar.

1. Dalda calis: `git checkout -b qc-<kisa-isim>` (push'ta CI kosar; `main`
   disi dallar deploy tetiklemez). Dal adi `qc-*` OLMALI (push workflow'u
   yalniz `main` + `qc-*` kosar); baska ad sartsa PR ac (PR her dalda kosar).
2. Dali push'la: `git push -u origin qc-<kisa-isim>`.
3. CI yesilini bekle: `powershell -File scripts/wait_ci.ps1 -Branch qc-<kisa-isim>`
   (0 = yesil, merge serbest; 1/2 = birlestirme, once kirmiziyi duzelt).
4. Yesilde `main`'e birlestir ve push'la (deploy BURADA baslar):
   `git checkout main && git pull --rebase origin main && git merge --ff-only qc-<kisa-isim> && git push origin main`.
   **Surum bump'i tetikleyicidir:** schema/data degisikligi varsa
   `__manifest__.py` `version` artirilmis olmali; yoksa asagidaki otomatik
   upgrade `-u`'yu calistirmaz.
5. CloudPepper webhook'lari **staging ve prod'a otomatik pull** yapar; panelde "Update now" tetiklemek GEREKMEZ.
6. **Staging:** "Auto upgrade module(s) on update" **ACIK** -> bump'li moduller otomatik upgrade edilir.
7. **Prod:** auto-upgrade **KAPALI** -> kod otomatik gelir, modul upgrade'i **manuel**: Odoo UI -> Apps -> ilgili modul -> Upgrade (veya `odoo-bin -u <modul>`).
8. Log'lari izle: ONCE `cloudpepper` `tail_instance_log` / `find_log_errors`; ham `ssh_cloudpepper` `tail -f .../odoo-server.log` sadece cloudpepper yetmezse.
9. **Main-push sonrasi izleme (ZORUNLU, yarim is yasagi):** push'tan sonra `powershell -File scripts/wait_ci.ps1 -Branch main` ile main kosusunu bekle; bilet CI yesilini gormeden `done` OLMAZ.
   - **Kirmizi main kurali:** yeni is main'e merge'lenMEZ (kirmizi zemine kat cikilmaz); once kirmiziyi duzelten fix-forward bilet acilir, yesil gorulunce normal akisa donulur.
   - **Neden branch protection YOK:** dogrudan main push + webhook deploy akisi korunur; kapi CI-gated dal akisi + bu izleme maddesidir, server-side blok degil.

**Hand-off (son mesaj):** uzun deploy anlatimi yazma, tek cumle:
`Manifest 19.0.1.2.65 -> 19.0.1.2.66, commit + push edildi. Staging otomatik upgrade olur; prod'da Apps > <modul> > Upgrade.`
Schema degismediyse: `Kod degisikligi (schema yok), push edildi. Prod'da modul upgrade gerekmez.`

## 6. Post-Deploy Dogrulama

- Canlida etkilenen ozelligin calistigini teyit et (`odoo_19` MCP ile salt-okunur okuma).
- Hata varsa: `git revert` -> push -> CloudPepper Update -> modul Upgrade.

## 7. Hafiza Flush (push oncesi, ZORUNLU)

- Oturumda duzeltilen her hata `log_error` tool'u (`/log-error`) ile kayda girmis mi? Girilmemisse simdi cagir.
- `powershell -File scripts/lint_error_log.ps1` temiz mi? `[auto]` birikmisse kurate et, secret suphesi varsa temizle.
- 3. tekrara ulasan desen `HOT.md`'ye terfi etti mi?
- **i18n kapisi temiz mi?** `python scripts/lint_i18n.py` (0 hata). Degilse once cevirileri tamamla, sonra push.
- **Hook kurulu mu?** `git config --get core.hooksPath` bos ise `powershell -File scripts/setup_githooks.ps1` calistir (yeni klon/kopya sonrasi bir kez). Kurulu hook her committe `--strict` kosar.

## 8. Worktree Hijyeni (merge sonrasi)

- Is `main`'e merge olduktan sonra worktree'yi kaldir: `git worktree remove ../wt-<is>` + `git branch -d <dal>`.
- Merge'lenen dal ASLA birakilmaz: `git branch -d <dal>` (local) + `git push origin --delete <dal>` (remote).
  Sadece `main`'e merge'lenmis (yesil CI'li) dal silinir; merge'siz dala dokunulmaz.
- Beklenen durum: ayni anda en fazla 2-3 worktree (ana klasor + o an calisan isler).
- Denetim/temizlik: `pwsh -File scripts/cleanup_worktrees.ps1` (varsayilan rapor, `-Apply` ile siler; merge olmamis, kilitli ve OpenCode oturum worktree'lerine dokunmaz, degisiklik varsa stash'ler).
