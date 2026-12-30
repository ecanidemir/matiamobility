---
description: Hata hafızası denetimi — son kürate satırların Magic Context coverage'ını örnekle, eksikleri backfill öner (salt-okunur rapor + onaylı backfill)
---

Hata hafızası denetimini koş: `.agents/memory/errors-log.md` üzerinden `[auto]` satırlarını atlayarak son $ARGUMENTS (varsayılan 20) kürate satırı al.

1. **Örnekleme** — Her satırın fingerprint'ini çıkar (tarihten sonraki ilk segment). `[auto]` satırlarını atla.
2. **Coverage** — Her fingerprint için `ctx_search(query="<fingerprint>", sources=["memory"])` çağır. Hit/Miss olarak işaretle.
3. **Kalite spot-check** — Aynı satırlarda cause/fix segmentlerinin uzunluğunu ve anlamlılığını gözden geçir; placeholder şüphelilerini (çok kısa, jenerik) ayrıca listele.
4. **Rapor** — Kısa tablo: kaç satır denetlendi, kaç hit, kaç miss (fingerprint + ilk 40 karakter), kaç şüpheli-sığ satır.
5. **Backfill** — Miss olan her ders için `ctx_memory(action="write", category=PROJECT_RULES|ARCHITECTURE|CONSTRAINTS|CONFIG_VALUES|NAMING, content="<fingerprint> | <cause> -> <fix>")` çağrısını ÖNER; kullanıcı dönüş mesajında toplu listele (onay sonrası tekil yazma serbest; toplu yazma yok). errors-log.md'ye dokunma (kürasyon dosyası salt-okunur bu komutta); HOT.md'ye terfi adayı görürsen ayrıca bildir, kendin ekleme.

Kurallar: secret ASLA yazdırma/raporlama. Denetim salt-okunur + backfill önerisidir; toplu yazma yapma, her backfill'i rapor satırında göster.
