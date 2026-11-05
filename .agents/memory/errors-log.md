# errors-log.md

2026-11-04 | Windows OpenSSH `UNPROTECTED PRIVATE KEY FILE` (BUILTIN\Users ACL) | cause: repo .ssh key izinleri açık -> fix: `icacls inheritance:r + grant:r "kullanici:(R)"`
2026-11-05 | Odoo 19 MCP 401/False (parola noktasızdı) | cause: yanlış parola; transport şüphesi yanıltıcıydı -> fix: XML-RPC authenticate ile ham test (uid=2), sonra MCP restart. Not: JSON-2 + doğru parola kombo'su hâlâ test edilmedi.
2026-11-05 | User-env değişikliği `service restart` ile MCP'ye geçmedi | cause: Desktop ana process eski env'yi miras bırakır -> fix: `taskkill /F /IM OpenCode.exe` + tam yeniden açılış. Her env değişikliğinde şart.
2026-11-05 | odoo_19 `aggregate_records` Fault (measures `__count` + group_by warehouse_id) | cause: yanlış measures sözdizimi -> fix: dağılım için `search_records` + warehouse_id/company_id okuma kullan.
2026-11-05 | 15 XML-RPC `account.account.company_ids` Invalid field | cause: 15'te alan `company_id` (19'da `company_ids`) -> fix: sürüme göre alan adı kullan.
