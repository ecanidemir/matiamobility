# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""TCMB (Turkiye Cumhuriyet Merkez Bankasi) doviz kuru guncelleme.

Gunluk kurlar TCMB XML servisinden cekilir (ForexBuying / Birim), tersi
alinarak Odoo para birimi kuru formatina cevrilir ve ilgili tarihe
``res.currency.rate`` kaydi olarak yazilir.

Argerobotik'teki kanitlanmis implementasyondan uyarlanmistir (model ve
cron yapisi ayni, isim alani matiamobility_base'e tasindi).
"""

import datetime
import logging
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from odoo import fields, models

_logger = logging.getLogger(__name__)

_TCMB_TODAY_URL_DEFAULT = "https://www.tcmb.gov.tr/kurlar/today.xml"
_TCMB_HISTORICAL_URL_DEFAULT = "https://www.tcmb.gov.tr/kurlar/{ym}/{stamp}.xml"

_PARAM_TODAY_URL = "matiamobility_base.tcmb_today_url"
_PARAM_HISTORICAL_URL = "matiamobility_base.tcmb_historical_url"

_TCMB_TIMEOUT_SECONDS = 30
_TCMB_MIN_XML_BYTES = 50
_TCMB_BACKFILL_DAYS_OFFSET = 29
_TCMB_RATE_TOLERANCE = 1e-12


class ResCurrency(models.Model):
    """TCMB kur cekme ve uygulama mantigini tasiyan para birimi genisletmesi."""

    _inherit = "res.currency"

    def _get_tcmb_urls(self):
        """TCMB servis adreslerini verir (config_parameter, varsayilanla).

        Hardcoded URL yasagina uygun: adresler
        ``matiamobility_base.tcmb_today_url`` /
        ``matiamobility_base.tcmb_historical_url`` parametrelerinden okunur,
        parametre yoksa TCMB varsayilani kullanilir.

        @param self: Para birimi kayit seti.
        @return tuple[str, str]: (gunluk_url, tarihsel_url_sablonu).
        """
        params = self.env["ir.config_parameter"].sudo()
        today_url = params.get_param(_PARAM_TODAY_URL, _TCMB_TODAY_URL_DEFAULT)
        historical_url = params.get_param(_PARAM_HISTORICAL_URL, _TCMB_HISTORICAL_URL_DEFAULT)
        return today_url, historical_url

    def cron_update_tcmb_rates(self):
        """TCMB guncel kurlari cekip TRY tabanli tum sirketlere uygular.

        XML bir kez indirilir ve cozumlenir; para birimleri bir kez okunur,
        ardindan ana para birimi TRY olan her sirket icin kurlar topluca yazilir.

        @param self: Para birimi kayit seti (cron baglaminda bos olabilir).
        @return: None.
        """
        rate_date = fields.Date.context_today(self)
        today_url, _historical_url = self._get_tcmb_urls()
        data, _reason = self._fetch_tcmb_xml(today_url, rate_date)
        if not data:
            return
        tcmb_rates, xml_date = self._parse_tcmb_xml(data, rate_date)
        if not tcmb_rates:
            return
        clean_rates = {code: rate for code, rate in tcmb_rates.items() if rate}
        if not clean_rates:
            return
        currencies = self.search(
            [("active", "=", True), ("name", "in", list(clean_rates.keys()))]
        )
        if not currencies:
            return
        companies = self.env["res.company"].sudo().search([])
        for company in companies:
            if company.currency_id.name != "TRY":
                continue
            self._apply_tcmb_rates(tcmb_rates, xml_date, company, currencies=currencies)

    def action_backfill_last_30_days(self):
        """Son 30 gunun eksik TCMB kurlarini ice aktarir (manuel buton).

        @param self: Para birimi kayit seti.
        @return dict: ir.actions.client bildirim aksiyonu.
        """
        end_date = fields.Date.context_today(self)
        start_date = end_date - datetime.timedelta(days=_TCMB_BACKFILL_DAYS_OFFSET)
        stats = self.backfill_tcmb_rates(start_date, end_date)
        message = self.env._("TCMB completed: %s created, %s updated, %s skipped, %s failed.") % (
            stats.get("created", 0),
            stats.get("updated", 0),
            stats.get("skipped", 0),
            stats.get("errors", 0),
        )
        _logger.info("TCMB 30-day backfill: %s", message)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("TCMB Exchange Rates"),
                "message": message,
                "type": "success" if not stats.get("errors") else "warning",
                "sticky": False,
            },
        }

    def backfill_tcmb_rates(self, start_date, end_date):
        """Verilen tarih araligi icin TCMB tarihsel kurlarini ice aktarir.

        Cron ile ayni kapsama sahiptir: ana para birimi TRY olan tum
        sirketlere yazar. TCMB'nin veri yayinlamadigi gunler
        (hafta sonu/resmi tatil, 404) ``skipped`` sayilir; yalnizca
        cozumlenemeyen icerik hata degildir, eksik gun bir sonraki
        backfill/cron ile tamamlanir.

        @param self: Para birimi kayit seti.
        @param start_date: Baslangic tarihi (date veya YYYY-MM-DD string).
        @param end_date: Bitis tarihi (date veya YYYY-MM-DD string).
        @return: Olusturulan/guncellenen/atlanan/hatali gun sayaclari sozlugu.
        """
        companies = self.env["res.company"].sudo().search([])
        companies = companies.filtered(lambda c: c.currency_id.name == "TRY")
        if not companies:
            return {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        if isinstance(start_date, str):
            start_date = fields.Date.from_string(start_date)
        if isinstance(end_date, str):
            end_date = fields.Date.from_string(end_date)
        # One currency read for the whole backfill (the table is tiny);
        # rate reads/writes below run sudoed so a restricted button
        # user sees the same rows as the cron.
        currencies = self.sudo().search([("active", "=", True)])
        stats = {"created": 0, "updated": 0, "skipped": 0, "errors": 0}
        current = start_date
        _today_url, historical_template = self._get_tcmb_urls()
        while current <= end_date:
            url = historical_template.format(
                ym=current.strftime("%Y%m"),
                stamp=current.strftime("%d%m%Y"),
            )
            data, reason = self._fetch_tcmb_xml(url, current)
            if data is None:
                stats["skipped" if reason == "missing" else "errors"] += 1
            else:
                tcmb_rates, xml_date = self._parse_tcmb_xml(data, current)
                if not tcmb_rates:
                    stats["errors"] += 1
                else:
                    for company in companies:
                        result = self._apply_tcmb_rates(
                            tcmb_rates, xml_date, company,
                            currencies=currencies,
                        )
                        stats["created"] += result["created"]
                        stats["updated"] += result["updated"]
            current += datetime.timedelta(days=1)
        return stats

    def _fetch_tcmb_xml(self, url, rate_date):
        """TCMB XML verisini indirir.

        @param self: Para birimi kayit seti.
        @param url: Indirilecek TCMB XML adresi.
        @param rate_date: Loglama icin kullanilan ilgili tarih.
        @return: (ham XML baytlari veya None, sebep) ikilisi; sebep
            "ok", "missing" (404/tatil, atlanir) veya "error"
            (tasima/cozumleme sorunu, sayaca hata olarak gecer).
        """
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Odoo/19.0 MatiamobilityBase"})
            with urllib.request.urlopen(req, timeout=_TCMB_TIMEOUT_SECONDS) as response:
                data = response.read()
            if not data or len(data) < _TCMB_MIN_XML_BYTES:
                return None, "error"
            return data, "ok"
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None, "missing"
            _logger.warning("TCMB %s fetch error: %s", rate_date, exc)
            return None, "error"
        except Exception as exc:
            _logger.warning("TCMB %s fetch error: %s", rate_date, exc)
            return None, "error"

    def _parse_tcmb_xml(self, data, fallback_date):
        """TCMB XML'ini {para kodu: TL karsiligi} sozlugune cevirir.

        @param self: Para birimi kayit seti.
        @param data: Ham TCMB XML baytlari.
        @param fallback_date: XML tarih ozniteligi yoksa kullanilacak tarih.
        @return: (kur sozlugu, kur tarihi string) ikilisi.
        """
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            return {}, fallback_date
        tarih_str = root.attrib.get("Tarih", "")
        if tarih_str and len(tarih_str.split(".")) == 3:
            parts = tarih_str.split(".")
            rate_date = f"{parts[2]}-{parts[1]}-{parts[0]}"
        else:
            rate_date = str(fallback_date)
        tcmb_rates = {}
        for currency_node in root.findall("Currency"):
            code = currency_node.get("CurrencyCode") or currency_node.get("Kod")
            if not code:
                continue
            forex_buying_node = currency_node.find("ForexBuying")
            unit_node = currency_node.find("Unit")
            if forex_buying_node is None or not forex_buying_node.text:
                continue
            try:
                unit = int(unit_node.text) if unit_node is not None and unit_node.text else 1
                rate_val = float(forex_buying_node.text) / unit
                tcmb_rates[code] = rate_val
            except (ValueError, ZeroDivisionError):
                continue
        return tcmb_rates, rate_date

    def _apply_tcmb_rates(self, tcmb_rates, rate_date, company, currencies=None):
        """Cozumlu TCMB kurlari tek sirkete toplu olarak yazar.

        Mevcut kurlar tek sorguda okunur (para-id -> kayit sozlugu),
        yeni kurlar tek ``create`` cagrisi ile yazilir, degisen kurlar
        guncellenir. Sifir/bos TCMB degeri atlanir (sifira bolme korumasi).

        @param self: Para birimi kayit seti.
        @param tcmb_rates: {para kodu: TL karsiligi} sozlugu.
        @param rate_date: Kur tarihi (YYYY-MM-DD string).
        @param company: Kurlarin yazilacagi sirket kaydi.
        @param currencies: Onceden okunmus para birimleri (opsiyonel).
        @return: {'created': int, 'updated': int} sayaclari.
        """
        clean_rates = {code: rate for code, rate in tcmb_rates.items() if rate}
        stats = {"created": 0, "updated": 0}
        if not clean_rates:
            return stats
        if currencies is None:
            currencies = self.sudo().search(
                [("active", "=", True), ("name", "in", list(clean_rates.keys()))]
            )
        else:
            currencies = currencies.filtered(lambda c: c.name in clean_rates)
        if not currencies:
            return stats
        RateModel = self.env["res.currency.rate"].sudo()
        existing = RateModel.search(
            [
                ("currency_id", "in", currencies.ids),
                ("name", "=", rate_date),
                ("company_id", "=", company.id),
            ]
        )
        existing_by_currency = {rate.currency_id.id: rate for rate in existing}
        to_create = []
        for currency in currencies:
            tcmb_rate = clean_rates.get(currency.name)
            if not tcmb_rate:
                continue
            odoo_rate = 1.0 / tcmb_rate
            current = existing_by_currency.get(currency.id)
            if current:
                if abs(current.rate - odoo_rate) > _TCMB_RATE_TOLERANCE:
                    current.write({"rate": odoo_rate})
                    stats["updated"] += 1
            else:
                to_create.append(
                    {
                        "currency_id": currency.id,
                        "name": rate_date,
                        "rate": odoo_rate,
                        "company_id": company.id,
                    }
                )
        if to_create:
            RateModel.create(to_create)
            stats["created"] += len(to_create)
        return stats
