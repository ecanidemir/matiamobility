# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Uygulamalar menusu: Matia modullerini tek tusta guncelle.

On ek ``matiamobility_`` ile baslayan, durumu kurulu (``installed``)
olan her modul otomatik kapsanir; ileride eklenecek moduller ayni
oneki kullandigi surece koda dokunmadan dahil olur. Henuz kurulmamis
moduller yalnizca listede gorunur hale gelir (kurulum ayri yapilir).
"""

import logging

from odoo import _, api, models

_logger = logging.getLogger(__name__)

_MATIA_PREFIX = "matiamobility_"


class IrModuleModule(models.Model):
    """``ir.module.module`` uzerinde Matia toplu guncelleme aksiyonu."""

    _inherit = "ir.module.module"

    @api.model
    def action_update_matiamobility_apps(self):
        """Uygulama listesini guncelleyip Matia modullerini yukseltir.

        Once ``update_list`` calisir (diskteki yeni surumler/kurulu
        olmayan yeni moduller listeye duser), ardindan on eki
        ``matiamobility_`` ile baslayan kurulu moduller
        ``button_immediate_upgrade`` ile yukseltilir.

        LIKE kalibindaki ``_`` tek-karakter joker oldugu icin alan
        sorgusu genis tutulup kayitlar Python tarafinda
        ``startswith`` ile kesin oneke indirgenir.

        @return: Yukseltme sonrasi istemci aksiyonu (reload) veya
            yukseltilecek modul yoksa bildirim aksiyonu.
        """
        self.update_list()
        candidates = self.search(
            [("name", "ilike", _MATIA_PREFIX), ("state", "=", "installed")]
        )
        modules = candidates.filtered(lambda m: m.name.startswith(_MATIA_PREFIX))
        if not modules:
            message = self.env._("No installed Matia module found to upgrade.")
            _logger.info("Matia uygulamalarini guncelle: %s", message)
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": self.env._("Matia Apps"),
                    "message": message,
                    "type": "warning",
                    "sticky": False,
                },
            }
        _logger.info(
            "Matia uygulamalari guncelleniyor: %s",
            ", ".join(sorted(modules.mapped("name"))),
        )
        return modules.button_immediate_upgrade()
