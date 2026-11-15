# -*- coding: utf-8 -*-
"""mcp_safe_count.py - odoo_19 MCP sayim bosluklarini kapatan salt-okunur helper.

Neden: odoo_19 MCP'de iki sessiz tuzak var.
  (a) `search_records` sayfa boyu 100'e takilir; 200'luk offset adimi kayip
      yaratir (olcum: 284/194 yanlis sayim) -> sayfalama adimi 100 olmali.
  (b) Yanlis/olmayan alan adiyla `success:true + count:0` doner (hata vermez)
      -> sifir sayimlarinda once alan adi `get_model_fields` ile dogrulanmali.

Bu modul dort ise yarar:
  (1) `execute_method(model, "search_count", args=[domain])` ile gercek toplam.
  (2) `search_records` `count` Degeriyle karsilastir, uyumsuzlukta uyar.
  (3) 100+ kayitta 100'luk sayfalama ile el toplami.
  (4) Alan adi on-dogrulama (`get_model_fields` ciktisina karsi).

Salt-okunur: bu modul ag/env/dosya erisimi YAPMAZ; MCP cagrilarini yapan
oturum (agent) yapar, bu modul yalniz plan + karsilastirma mantigini verir.
Write YOK. `scripts/` konvansiyonu: env okuma yok, bagimsiz calisir.

Kullanim (MCP cagri sirasi, agent tarafinda):
  1. fields = tools.odoo_19.get_model_fields({"model": "sale.order"})
     unknown = validate_domain_fields(domain, fields["result"])
     # unknown bos degilse DUR: alan adini duzelt (sessiz-0 tuzagi).
  2. total = tools.odoo_19.execute_method(
         {"model": "sale.order", "method": "search_count",
          "args": [domain]})
  3. first = tools.odoo_19.search_records(
         {"model": "sale.order", "domain": domain, "fields": ["id"],
          "limit": 100, "offset": 0})
     # first["count"] != total["result"] ise UYARI (sayfa/kayit kaymasi).
  4. total["result"] > 100 ise her (limit, offset) icin search_records cek:
         for limit, offset in page_plan(total["result"]): ...
     el toplamini total ile karsilastir (compare_counts).

Bagimsiz demo (sahte veriyle, ag yok):
  python scripts/mcp_safe_count.py
"""

PAGE_SIZE = 100

# Odoo prefix operatorleri: alan degil, kosul birlestirici.
_PREFIX_OPS = ("&", "|", "!")


def domain_fields(domain):
    """Domaindeki alan adlarini sirali liste olarak dondurur.

    @param domain: Odoo domain listesi, orn. [["state","=","sale"],"&",...].
    @return: Tekil alan adlari (noktali iliskisel alanlar oldugu gibi).
    """
    found = set()
    for cond in domain or []:
        if isinstance(cond, str):
            continue  # prefix operator, alan degil
        if isinstance(cond, (list, tuple)) and cond:
            field = cond[0]
            if isinstance(field, str) and field not in _PREFIX_OPS:
                found.add(field)
    return sorted(found)


def validate_domain_fields(domain, fields_meta):
    """Domain alanlarini get_model_fields ciktisina karsi dogrular.

    Noktali alanlarda (`company_id.country_id.code`) kok segment kontrol
    edilir; iliskisel gecis gecerli sayilir, kok yoksa bilinmeyen sayilir.

    @param domain: Odoo domain listesi.
    @param fields_meta: get_model_fields `result` dict'i (alan -> metadata).
    @return: Bilinmeyen alan adlari listesi (bos = temiz).
    """
    known = set(fields_meta or {})
    unknown = []
    for field in domain_fields(domain):
        root = field.split(".", 1)[0]
        if root not in known:
            unknown.append(field)
    return unknown


def page_plan(total, page_size=PAGE_SIZE):
    """El toplami icin 100'luk sayfa plani cikarir.

    @param total: search_count gercek toplami.
    @param page_size: Sayfa boyu (MCP ~100, degistirme).
    @return: [(limit, offset), ...] listesi; total <= 0 ise [].
    """
    total = int(total or 0)
    if total <= 0:
        return []
    return [
        (page_size, offset)
        for offset in range(0, total, page_size)
    ]


def compare_counts(search_count_total, search_records_count, manual_total=None):
    """Uc kaynagi karsilastirir, uyumsuzluklari uyari listesi dondurur.

    @param search_count_total: execute_method search_count sonucu.
    @param search_records_count: search_records `count` degeri.
    @param manual_total: Sayfa sayfa cekilen kayitlarin el toplami (yoksa None).
    @return: Uyari dizeleri; bos liste = uc kaynak mutabik.
    """
    warnings = []
    if search_records_count != search_count_total:
        warnings.append(
            "search_records count (%s) != search_count (%s): "
            "sayfa kaymasi veya yanlis alan adi, fields_get ile dogrula." % (
                search_records_count, search_count_total))
    if manual_total is not None and manual_total != search_count_total:
        warnings.append(
            "el toplami (%s) != search_count (%s): "
            "offset adimi 100 olmali, kayip sayfa var." % (
                manual_total, search_count_total))
    return warnings


def _demo():
    domain = [["state", "=", "sale"], ["company_id", "!=", False]]
    fields_meta = {"state": {}, "company_id": {}, "name": {}}
    assert validate_domain_fields(domain, fields_meta) == []
    assert validate_domain_fields([["nope_x", "=", 1]], fields_meta) == ["nope_x"]
    assert validate_domain_fields(
        [["company_id.country_id.code", "=", "US"]], fields_meta) == []
    assert page_plan(0) == []
    assert page_plan(100) == [(100, 0)]
    assert page_plan(250) == [(100, 0), (100, 100), (100, 200)]
    assert compare_counts(250, 250, 250) == []
    assert len(compare_counts(250, 100)) == 1
    assert len(compare_counts(250, 250, 200)) == 1
    print("demo OK: 4 helper + 9 assert gecti (ag/env/dosya erisimi yok)")


if __name__ == "__main__":
    _demo()
