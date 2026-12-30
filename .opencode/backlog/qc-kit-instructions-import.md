---
id: qc-kit-instructions-import
title: Kit montaj talimatları PDF'lerini ürüne doküman olarak ekleme
kind: implementation
status: done
---

## Objective
Desktop\gkk\kit_montaj altındaki 23 kit montaj talimatı PDF'ini kaynak
talimatlarıyla aynı desende (product.document, tip=instruction,
attached_on_mrp=bom) staging+prod'a eklemek.

## Evidence (ön kontrol 2026-12-22, prod)
- 23 PDF, MTRWI13xx kalıbı; 23/23 kod Odoo'da var (22 kit bileşeni +
  E2SWAN02), hepsi manufactured, talimatları yoktu.
- Örnek MTRWI1316: 4 sayfa çift dilli montaj talimatı (malzeme tablosu + adımlar).

## Acceptance
- staging+prod: 23 instruction dokümanı; matriste 23 ürün Instruction ✓ + rev.

## Evidence (2026-12-22)
- `import_welding_instructions.py` klasör parametreli yapıldı; staging+prod
  koşuları: imported=23, errors=0, unmatched yok.
- Doğrulama: 23/23 üründe qc_has_instruction=True, revizyonlar doğru
  (01/02/03/04). Dosyalar kit_montaj/aktarilanlar altında.
- Toplam instruction dokümanı: kaynak 19 + kit 23 = 42 ürün.
