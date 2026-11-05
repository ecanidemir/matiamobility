# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Turkish tax office registry (vergi dairesi listesi)."""

from odoo import api, fields, models


class L10nTrTaxOffice(models.Model):
    """Official tax office code + name pairs (GIB identifiers).

    Seeded from the Odoo 15 ``account.tax.office`` table (1053 coded
    records). The ``code`` is the stable key: a future e-invoice
    (Nilvera, faz-2) mapping will join on it, so codes must stay stable
    while names may be corrected.
    """

    _name = "l10n.tr.tax.office"
    _description = "TR Tax Office"
    _order = "code, name"

    code = fields.Char(string="Code", required=True)
    name = fields.Char(string="Name", required=True, translate=False)
    active = fields.Boolean(string="Active", default=True)
    name_search_key = fields.Char(
        string="Search Key",
        compute="_compute_name_search_key",
        store=True,
        readonly=True,
        help="Lowercase Turkish-folded name for case-insensitive search "
        "(dotted/dotless I problem).",
    )

    _code_unique = models.Constraint(
        "UNIQUE(code)",
        "Tax office code must be unique.",
    )

    @api.depends("name")
    def _compute_name_search_key(self):
        """Fold Turkish-specific casing so lowercase search always matches.

        ``str.lower()`` turns dotted capital I (U+0130) into ``i`` + a
        combining dot (U+0307), which never equals a plain ``i`` typed by
        the user. Removing the combining mark and folding dotless ``ı``
        into ``i`` makes ``sarıgazi`` match ``SARIGAZİ``.
        """
        for record in self:
            key = (record.name or "").lower().replace("\u0307", "")
            record.name_search_key = key.replace("ı", "i")

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Search the folded key alongside the raw name.

        Plain ``ilike`` on ``name`` misses Turkish dotted-I matches
        (typing ``sarigazi`` never matches ``SARIGAZI`` holding a
        dotted capital I), so also compare against
        :field:`name_search_key` with the same folding applied to the
        typed text. Falls back to standard behavior when there is
        nothing foldable to match.
        """
        if not name or operator not in ("ilike", "not ilike"):
            return super().name_search(name, domain, operator, limit)
        folded = name.lower().replace(chr(0x307), "").replace(chr(0x131), "i")
        domain = [
            "|",
            ("name", operator, name),
            ("name_search_key", operator, folded),
        ] + list(domain or [])
        return [(r.id, r.display_name) for r in self.search(domain, limit=limit)]
