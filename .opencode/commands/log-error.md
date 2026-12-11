---
description: Düzeltilen bir hatayı 1-2 satırla kalıcı hafızaya kaydet (errors-log.md + Magic Context, secret asla)
---

Aşağıdaki hata için `log_error` tool'unu çağır (fingerprint, cause, fix argümanlarıyla). Tool yoksa `error-memory` skill'indeki ritüeli manuel uygula: $ARGUMENTS

1. **Recall** — `.agents/memory/HOT.md`'yi oku, `ctx_search` ile parmak izini ara.
2. **Log (max 2 satır)** —
   - `.agents/memory/errors-log.md` sonuna tek satır ekle: `YYYY-MM-DD | parmak izi | kök neden -> çözüm`
   - Kalıcı ders ise `ctx_memory` (action `write`, uygun kategori) ile Magic Context hafızasına yaz.
3. **Promote** — aynı parmak izi 3. kez görülüyorsa `HOT.md`'ye tek satır olarak taşı (≤30 satır sınırını koru).

Kurallar: traceback yapıştırma, secret (`ODOO_PASSWORD`, API key, SSH key) ASLA loglama. Aynı parmak izi 2. kez görülürse satırı güncelle, yeni satır ekleme.
