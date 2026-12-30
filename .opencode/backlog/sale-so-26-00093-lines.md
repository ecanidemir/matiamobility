---
id: sale-so-26-00093-lines
title: SO/26-00093 satırlarını kullanıcının listesine göre güncelle
kind: implementation
status: done
---

## Objective
Prod SO/26-00093 (id 185, draft, Matia Robotics (US) Inc., toplam 84037.6) satırlarını kullanıcının vereceği ürün/adet listesine göre güncelle: var olan satırların adetlerini güncelle, listede olup emirde olmayan ürünleri ekle.

## Acceptance
- Kullanıcı listesi geldiğinde her ürün emirde doğru adetle bulunur (yeni satır veya güncellenmiş satır).
- Yazma öncesi kullanılmayan/eski satırların akıbeti (kalır mı, silinir mi) kullanıcıya netleştirilir; silme gerekiyorsa preview ile gösterilir.
- Değişiklik sonrası emir yeniden okunur; satır adetleri ve toplam doğrulanır.

## Durum
- 2026-12-18: Canlı okuma yapıldı, 52 satır (ürün kodu + adet listesi ana sohbette).
- 2026-12-18: Kullanıcı `Desktop\bbb.xlsx` (63 satır: code/qty/price) gönderdi; birim fiyatlar da listeye göre değişecek. Fark script ile çıkarıldı (`scratch/diff_so93.py`, salt-okunur):
  - Excel'de yinelenen kod yok; qty/price eksik satır yok.
  - 50 kod emirde de var: 41'i aynı, 9'unda değişiklik: N3FTEB42 fiyat 1->0.12; M2WHAN03 adet 22->24; M1CBRN06 adet 16->200 + fiyat ~0.0195->3; M1WHRN02 fiyat ~0.0195->28; P2C2RB01 adet 7->8; M2T2AN01 adet 4->12; T2SCNN01 adet 4->14; M2TLAN01 adet 1->9; N3FTBB62 fiyat ~0.0195->0.24.
  - 12 yeni kod (prod'da tekil variant doğrulandı): M3H1PB05 12x30 (id304), M3H1PB06 12x30 (305), M3TRRN09 30x2 (877, sale_ok=false), E1CBRN26 810x0.1 (235, sale_ok=false, birim mm), E1KPRN01 9x30 (894, sale_ok=false), E1PCK245 18x0.3 (202, sale_ok=false), E3TRTN01 45x0.6 (377, sale_ok=false), N1FTBS41 45x0.12 (642, sale_ok=false), N1FTDS31 36x0.12 (628, sale_ok=false), P3CPIN04 9x5 (1126, sale_ok=false), P3CPPB05 9x25 (1124, sale_ok=false), N1BXRN20 3x100 (878).
  - Emirde olup Excel'de olmayan 2 satır: E2MTAN03 line738 9x240; E2UPAN02 line739 9x613.2.
  - Excel satır 63: kod boş, qty=1, price=10 -> ürün bilinmiyor, kullanıcıya soruldu.
  - Öngörülen yeni toplam (boş satır hariç): mevcutlar kalırsa ~89.584,32; yukarıdaki 2 satır silinirse ~81.905,52.
- Bloklayıcı: kullanıcı cevapları bekleniyor (boş kodlu satır, emirde-olup-listede-olmayan 2 satır, sale_ok=false ürünler, E1CBRN26 mm birimi).
- Sonraki adım: cevaplar gelince `preview_write` + onaylı yazma uygula; yeni satırlarda ürünün kendi birimini kullan (E1CBRN26 mm).

## Execution
- Orchestrator: parent (ana oturum). Küçük/doğrudan veri işi (proje AGENTS alt-ajan ekonomisi); alt ajan açılırsa `opencode-go/muse-ember-1.1` (kullanıcı talimatı, GPT yok).

## Teslim (2026-12-18, prod yazma kullanıcı cevaplarıyla yetkilendirildi)
Kullanıcı kararları: kodu boş satır pas geçildi; E2MTAN03 + E2UPAN02 silindi; sale_ok=false ürünler eklendi; E1CBRN26 mm birimiyle girildi; büyük fiyat/adet değişimleri onaylandı.
- Güncellenen 9 satır: 725 (N3FTEB42 fiyat 0.12), 731 (N3FTBB62 fiyat 0.24), 732 (M2WHAN03 adet 24), 733 (M1CBRN06 adet 200 fiyat 3), 741 (M1WHRN02 fiyat 28), 747 (P2C2RB01 adet 8), 763 (M2T2AN01 adet 12), 764 (T2SCNN01 adet 14), 775 (M2TLAN01 adet 9).
- Eklenen 12 satır: 839 M3H1PB05, 840 M3H1PB06, 841 M3TRRN09, 842 E1CBRN26 (810, birim mm id7 doğrulandı), 843 E1KPRN01, 844 E1PCK245, 845 E3TRTN01, 846 N1FTBS41, 847 N1FTDS31, 848 P3CPIN04, 849 P3CPPB05, 850 N1BXRN20.
- Silinen 2 satır: 738 E2MTAN03, 739 E2UPAN02.
- Yazma yolu: MCP `validate_write` + `execute_approved_write` (preview token tek başına yetersiz; validate şart — probe 725 ile doğrulandı). Kod değişikliği yok, bağımsız code-review uygulanmadı; doğrulama canlı yeniden-okumayla yapıldı.
- Doğrulama: `python scratch/diff_so93.py` (canlı XML-RPC + bbb.xlsx) -> SO_ONLY boş, CHANGES boş, NEW boş; satır sayısı 62; toplam 81905.52 (öngörüyle birebir).
