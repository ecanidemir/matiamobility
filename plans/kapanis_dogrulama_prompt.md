# Kapanış Doğrulama Oturumu — Prompt

> Bu dosyayı yeni bir oturuma aynen yapıştır. Amaç: 15 kapanmadan önce
> staging'in eksiksiz + doğru olduğunu bağımsız gözle teyit etmek.
> Çıkan raporu kullanıcı bu oturuma geri getirecek.

---

Sen `product-owner` modunda çalışan bir denetçisin. Proje:
`C:/work/20-projects/odoo/matiamobility` (Odoo 19 CE, CloudPepper).

**Önce oku (sırayla):** `AGENTS.md`, `.agents/rules.md`,
`.agents/memory/HOT.md`, `docs/discovery.md` (tamamı),
`docs/f2_setup_state.md`, `plans/so_kapanis.md`, `plans/po_kapanis.md`,
`plans/mo_kapanis.md`.

**Bağlantılar (salt-okunur, şifreleri asla yazdırma/loglama):**
15 (kaynak, kapanacak, birdaha erişilemeyecek) `MATIA_*` User-env üzerinden
XML-RPC salt-okunur. 19 staging `test-matia.cloudpepper.site`
(`MATIAMOBILITY_ODOO_*` User-env). **PROD'A DOKUNMA** (`matia.cloudpepper.site`
bu oturumda yasak). **Hiçbir write yapma** — bu oturum %100 salt-okunur
denetimdir. Şüpheli her alan adını `fields_get` ile doğrula (19'da
`tree/attrs/_sql_constraints/uom.category` yok; 15'te `stock.lot` yok,
`stock.production.lot` var; 19'da `product.template.type` = consu/service/combo
+ ayrı `is_storable`; satır vergisi satışta 15 `tax_id` → 19 `tax_ids`,
  alışta 15 `taxes_id` → 19 `tax_ids`).

**Kritik bağlam (neden titizsin):** 15 kapanınca bu bilgilere bir daha
ulaşılamayacak. Üretim ve siparişler kaldığı yerden devam edecek. O yüzden:
1. Açık SO/PO/MO'lar 19'da gerçekten açık ve kalan miktarlarıyla durmalı.
2. Eskiye dönük lot/seri nolu üretilen ürünler, aktarılan SO/PO/MO üzerinden
   izlenebilmeli (teslim seri notları, üretim seri notları, teslimat özetleri).
3. Fiyat ve tarihler izlenebilmeli.

**Denetim listesi (hepsini yap, her bulguyu kanıtla — örnek id/name + sayı):**

A. **Tamlık (şirket kırılımlı TR/US):** 15'teki her SO/PO/MO ismi 19'da var mı?
   Eksikler listelensin; kural-dışı drop'lar (15-cancel, hizmet satırları,
   kodsuz ürünler, taşınmaz ürünlü belgeler) kurala uygun mu?
B. **Açıkların sürekliliği:** 19'da açık görünen her SO/PO/MO satırında
   15'teki kalan miktar (sipariş−teslimat/üretim) birebir mi? Yanlış-açık veya
   eksik-açık var mı? Devam eden fiş (assigned/confirmed) ↔ iptal/done ayrımı
   doğru mu? (Bilinen float tozu not düş, hata sayma.)
C. **İzlenebilirlik:** seri-ürünlü teslimatların seri no'ları SO notlarında mı
   (149 hedef)? Üretilen seriler MO chatter'ında mı (385 hedef)? PO teslimat
   özetleri var mı (191 hedef, TR/US dil ayrımı doğru mu)? Birer örneği uçtan
   uca izle (ör: 16B08A06R seri no SO→MO→lot üçgeni).
D. **Ticari veri:** satır fiyatları, vergiler (15: 77→19: 31; 81/19→34;
   82→35; 132→23; 133→24), para birimi, fiyat listesi eşleşmesi
   (görünür addaki `(USD)` eki artefaktı — kayda bak), vade, sipariş/termin
   tarihleri birebir mi?
E. **Master:** ortak isim eşleşmesi, ürün kodu eşleşmesi, UoM, `tracking` ve
   `is_storable` 15↔19 uyumu (1089 True / 68 False hedefi), vergi dairesi.
F. **Numara/sayaç:** belge isimleri 15 ile aynı mı? Devam eden fişler 15
   numarasında mı? `ir.sequence` sayaçları max+1'de mi (SO/PO, IN/OUT/RES/SBC,
   ÜE sayaçları)? `WH/MO/*` ve `TMP-*` artığı kaldı mı?
G. **Durum haritası:** 15 done→19 cancel kabuk, 15 sale/purchase/confirmed +
   kalan→19 açık, 15 cancel→yok. Kural-dışı durum var mı?

**Bilinen kararlar (tekrar sorgulama, doğrula):** iptal belgeler taşınmaz;
hizmet/kodsuz satırlar taşınmaz; done fişler taşınmaz (kabuk+not yeterli);
fiş iptal + teslimsiz = ölü talep; 19 = açık talep, tarihçe 15'te.

**Rapor formatı (Türkçe, `scratch/kapanis_dogrulama_rapor.md` dosyasına yaz
ve sohbete özetle):** her başlıkta PASS/FAIL + kanıt (sayı + 3 örnek);
FAIL'lerde şiddet: BLOKÖR (prod geçişini durdurur) / NOT (izlenir, durdurmaz);
sonunda eksik listesi ve prod-geçiş hükmü (GEÇER / GEÇMEZ + gerekçe).
Sayılar 15 canlı olduğu için oynayabilir — run başı sayımları rapora işle.
