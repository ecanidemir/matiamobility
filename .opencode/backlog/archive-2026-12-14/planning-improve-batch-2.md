---
id: planning-improve-batch-2
title: Plan iyilestirme paketi 2 (kalan orta + bilgi maddeleri)
kind: implementation
status: done
---

## Objective
Denetimde kalan ORTA + BİLGİ maddelerinin güvenli minimumla kapatılması.

## Scope (8 madde)
1. Kapsama havuzu (`_rfq_coverage_map`): manuel PO sessizce planı "karşılandı" göstermesin + satır-sıra bağımlılığı bitsin. En güvenli minimum: kapsamı belge-bağlı yap (planın kendi belgeleri + açıkça eşleşenler) VEYA kaynağı etikette göster; havuz paylaşımı kalıyorsa kuralı ekranda açıkla. Davranış değişikliği raporda belirtilecek.
2. Yuvarlama (`ceil(netf-EPS)` + `int(float(qty))` kırpma): bölünebilir birimlerde (kg/m) ürünün UoM yuvarlamasına göre ondalığı koru; adetlikte `ceil` kalır. Kesirli hedef girişine izin yoksa girişte mesaj söyle. Sessiz dönüşümler bitecek.
3. Döngü guard + seviye kesintisi: `child_path` int-tuple karşılaştırması gerçekten çalışsın (ölü kod diriltilecek); 10-seviye kesintisinde kesilen dal sayısı summary'de uyarı olarak dönsün (sessizlik bitecek). Phantom dalda seviye artışı gözden geçirilecek.
4. `edges` first-wins: konum-override'lı planda deterministik seçim (şirket-öncelikli) veya kenar notu logu. Nadir senaryo — küçük dokunuş.
5. `min_qty`: release önizlemede min-altı satırlar ayrı grupta toplansın + "yuvarla / böl / yine de gönder" seçimi (otomatik değişiklik YOK, seçim kullanıcıda).
6. `incoming`/`open_mo` uyarısı: gelen + açık üretim netin bir kısmını karşılıyorsa "gelen var, siparişi kısmayı düşün" uyarısı (düşüm YOK — tasarım kararı korunuyor).
7. Vida notu: ekrana "Screws Base'e dahildir" notu (Excel ile kırılım farkı kapanır).
8. Kilit sertleştirme + ağaç notu: satır modeline `release_state` kontrolü (UI'dan tetiklenen yol yok — hardening); ağaç alt-satırlarına "bu görünüm ebeveyn-başına brüttür, sipariş neti üst satırdadır" notu.

## Acceptance
- Her maddeye önce failing test (UI notları için arch-assertion), sonra düzeltme.
- `lint_i18n --strict` 0/0 (EN + `tr.po` TR, occurrence'lı), `check_manifest_bump` temiz, testler yeşil.
- Otomatik miktar/fiyat değişikliği YOK (uyarı + seçim + not ağırlıklı); döngü/rounding düzeltmeleri davranış-değişikliği notuyla.
- Stok hareketi yok, 15'e yazma yok, prod'a dokunulmadı. Push yok.

## Execution
- Worker (ilk): general (ses_dbfc1f488ffesgOnYVjxxGF92F) — oturum kaydı silindi; dalda teslim yok.
- Worker (retry): general (ses_dbfa68a55ffeA3oOUftAe2yYvW, completed, delivery f523880, pushsuz; 15 dosya +1298/−163)
- Reviewer: code-reviewer (ses_dbf969066ffeZi3OWbSfXjxrFm, pending)
- Branch/worktree: feat/planning-improve-batch-2 @ C:/work/20-projects/odoo/wt-planning-improve-batch-2 (temiz, taban 67ba583)
- Starting revision: 67ba583
