"""Clean up leftovers of the removed TR tax office registry.

Version 19.0.2.2.5 removes the ``l10n.tr.tax.office`` model, the
``res.partner.x_vergi_dairesi_id`` field, its inherited form view,
its access rules and the seeded registry records from the codebase.
Odoo does not delete database records that were loaded from data
files, so the inherited view (which references the removed field and
would break the partner form), the access records, their external
ids and the orphan table/column are dropped here. Partner values
were migrated to the core ``l10n_tr_tax_office_id`` field beforehand
(scripts/migrate_tax_office_to_nilvera.py), so no data is lost.

@param cr: database cursor.
@param version: module version being installed.
@return: None.
"""

import logging

_logger = logging.getLogger(__name__)

_VIEW_XMLID = "view_res_partner_form_vergi_dairesi"
_ACL_XMLIDS = (
    "access_l10n_tr_tax_office_user",
    "access_l10n_tr_tax_office_system",
)


def _delete_xmlid_records(cr, module, names, model):
    """Delete records and their ir.model.data rows for the given xmlids.

    @param cr: database cursor.
    @param module: module of the external ids.
    @param names: xmlid names (without module prefix).
    @param model: technical model name of the target records.
    @return: number of records deleted.
    """
    cr.execute(
        """
        DELETE FROM ir_model_data
        WHERE module = %s AND model = %s AND name IN %s
        RETURNING res_id
        """,
        (module, model, tuple(names)),
    )
    res_ids = [row[0] for row in cr.fetchall()]
    if not res_ids:
        return 0
    cr.execute(
        "DELETE FROM %s WHERE id IN %s" % (model.replace(".", "_"), "%s"),
        (tuple(res_ids),),
    )
    return len(res_ids)


def migrate(cr, version):
    """Drop leftover view/ACL/registry rows of the removed tax office.

    @param cr: database cursor.
    @param version: module version being installed.
    @return: None.
    """
    if not version:
        return

    deleted_views = _delete_xmlid_records(
        cr, "matiamobility_base", (_VIEW_XMLID,), "ir.ui.view")
    deleted_acl = _delete_xmlid_records(
        cr, "matiamobility_base", _ACL_XMLIDS, "ir.model.access")

    cr.execute(
        """
        DELETE FROM ir_model_data
        WHERE module = 'matiamobility_base'
          AND model = 'l10n.tr.tax.office'
        """
    )
    deleted_seed_ids = cr.rowcount

    cr.execute("SELECT to_regclass('public.l10n_tr_tax_office')")
    if cr.fetchone()[0]:
        cr.execute("DROP TABLE l10n_tr_tax_office CASCADE")

    cr.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'res_partner'
          AND column_name = 'x_vergi_dairesi_id'
        """
    )
    if cr.fetchone():
        cr.execute("ALTER TABLE res_partner DROP COLUMN x_vergi_dairesi_id")

    _logger.info(
        "Tax office registry cleanup: views=%s acl=%s seed_ids=%s",
        deleted_views, deleted_acl, deleted_seed_ids,
    )
