# HOT.md — Tekrar Eden Hata Desenleri (matiamobility)

> Bu dosya her oturuma **otomatik enjekte edilir** (`opencode.json` instructions).
> ≤30 satır tut, 30 günden eski girdileri temizle. Format: `tarih | parmakizi | kök neden -> çözüm`.
> Ham log `.agents/memory/errors-log.md`'de; 3+ tekrar eden buraya terfi eder.
> `(argerobotik'ten)` işaretli satırlar kardeş projeden taşınan kanıtlı desendir — orada ödendi, burada tekrar ödeme.

2026-11-10 | i18n-cift-dil-kurali (buton/hata/menu metni kaynak koda Turkce gomulmus; EN kullanici Turkce, TR kullanici Ingilizce goruyor) | Odoo kaynak string = en_US tabani; `i18n/tr.po` yoksa/bossa dil secimi calismaz -> Ekranda gorunen HER metin kaynakta Ingilizce + `tr.po`'da Turkce; yeni modulde `i18n/tr.po` zorunlu; her kayitta `#. module:` + `#:` (19 sarti); kapi `python scripts/lint_i18n.py` (0 hata olmadan push yok)
2026-11-05 | user-env-birincil (opencode/MCP/Mem0 401 veya bos config) | Normal Desktop acilisinda User env yeterlidir (`MATIAMOBILITY_*`/`MATIA_*`/`MEM0_API_KEY`); `service restart` YETMEZ, `taskkill /F /IM OpenCode.exe` + tam acilis sart; `load_env.ps1` yalnizca terminal scriptleri icindir -> User-env degisikliginden sonra opencode restart sart; suphede `scripts/check_mem0.ps1`
2026-10-04 | odoo19-xml-ezber-kalibi (tree→list, search group expand/string, cron numbercall/doall, xpath anchor, res.groups category_id→privilege_id, users→user_ids, invisible helper→column_invisible) (argerobotik'ten) | Egitim verisindeki eski Odoo kaliplari Odoo 19'da yok -> Her XML write'tan ONCE fields_get/arch_db/core ornekle dogrula, sonra yaz
2026-11-03 | deploy-penceresi-stored-alan (UndefinedColumn, Apps dahil tum backend kilitlenir) (argerobotik'ten) | Kod restart ile upgrade arasi pencerede registry yeni stored alani SELECT'e ekler, kolon yoktur -> Stored alan deploy'unu upgrade ile pes pese yap; salt-UI tercihleri stored alan yapma, localStorage kullan
2026-10-23 | xmlrpc-None-marshal-Fault (button_cancel/action_confirm None doner) (argerobotik'ten) | Sunucu allow_none=False, None donen metot Fault uretir -> Fault'u hata sanma, basariyi state yeniden-okumayla dogrula
2026-10-23 | xmlrpc-nested-list-args (create [id] doner, execute_kw zaten listeler) (argerobotik'ten) | Id listesini bir daha [] icine alma; create donusunu tekil ID'ye indirge; smoke desenini kopyala
2026-10-03 | mcp-OR-domain-malformed (tuple OR-domain ValueError) (argerobotik'ten) | MCP search_records tuple kosullu OR-domain'i kaldiramiyor -> Tek kosullu domain listeleri kullan, OR yerine iki ayri sorgu at
2026-10-28 | mcp-read-smart-fields-Text-atlar (buyuk JSON Text alanlar fields'siz gelmez) (argerobotik'ten) | Akilli alan seti data_json gibi buyuk Text alanlarini icermez; alan yoktur, bos degildir -> JSON alanlari her zaman fields ile acik iste
2026-10-03 | server-action-CDATA-import-yasak + safe_eval getattr yok (argerobotik'ten) | CDATA Odoo safe_eval ile calisir, import opcode yasak; sandbox'ta getattr yok -> CDATA'da local fn kullan, direkt alan erisimi yap
2026-10-22 | temizlik-like-pattern ile silme YASAK (argerobotik F4 dersi) | like-pattern gercek kayitlari da eslestirip sildi -> Temizlikte yalnizca exact origin/ID listesi; once search_read ile listele-dogrula
2026-10-04 | manifest-CSV-grup-sirasi (No matching record group_*) (argerobotik'ten) | Manifest CSV'yi grup XML'inden once yukledi -> Grup XML'ini manifest data listesinde CSV'nin onune al
2026-10-01 | ps1-BOM-ASCII + shell-&&-yok (argerobotik'ten) | BOM'suz UTF-8'de em-dash ANSI okununca string'i erken kapatir; shell Windows PowerShell'dir, && ayirac yok -> .ps1'leri BOM'lu UTF-8 kaydet + dash kullanma; coklu komutta ; kullan
