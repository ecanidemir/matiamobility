---
id: ic-cancel-procedure
title: Onaylı SO/PO iptal yöntemi ("can't cancel an order that is sale")
kind: investigation
status: done
---

## Sonuç (2026-11-15, worker kanıtlı)
- Mesaj OCA guard'ı (`purchase_order.py:210`): PO iptalinde bağlı SO sale ise bloklar. Çekirdekte state guard'ı yok, custom guard yok.
- Vaka: SO/26-00122 sale + OUT confirmed + faturasız → PO Cancel bloklanır (birebir).
- Prosedür: (a) teslimat+faturasız: önce SO Cancel, sonra PO Cancel; (b) teslimatlı: önce Return; (c) faturalı: önce credit note; (d) OCA SO-draft ise otomatik iptal eder, sale ise manuel şart; (e) sıra: US PO dene → TR SO iptal → PO iptal tekrar.
- Kural: auto-onay dünyasında PO iptali her zaman önce SO iptali ister.

## Objective
Kullanıcı sorusu (2026-11-15, staging): iptal denemesinde "You can't cancel an order that is sale" hatası. Doğru iptal prosedürünü çıkar (özellikle otomatik-onaylı SO dünyasında).

## Acceptance
- Hata mesajının kaynağı (çekirdek/OCA/custom, dosya:satır + koşul)
- SO sale iken doğru iptal sırası (teslimat/rezervasyon/fatura durumlarına göre dallı)
- Bağlı PO'ya etkisi (karşı belge ne olur, OCA davranışı) + intercompany'de önerilen iptal sırası

## Scope
- Salt-okunur + kod okuma. Write YOK (onaysız). test-matia only, prod/15'e DOKUNMA.

## Execution
- worker: general (cancel procedure probe)
- sessionID: ses_e201a4fbbffehCH1PcBvU5nr3k (general - ic cancel procedure, running)
- workspace: main checkout (read-only)
