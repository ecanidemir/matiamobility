# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Convert the five Impact Yes/No flags from Boolean to Selection.

``distributed_affected``, ``customer_notification_required``,
``advisory_required``, ``supplier_notified``, and ``capa_required``
become Yes/No selections answered on the Impact tab: ``True`` maps to
``'yes'``, ``False`` to ``'no'``, and ``NULL`` stays blank (blank
blocks closing). The column stays under the same name, so fresh
installs match zero rows and change nothing.

Idempotent: reruns (and fresh installs, where the table never
existed) match zero rows and change nothing.
"""

_IMPACT_COLUMNS = (
    "distributed_affected",
    "customer_notification_required",
    "advisory_required",
    "supplier_notified",
    "capa_required",
)


def migrate(cr, version):
    """Rewrite the Impact flag columns to yes/no/blank (if boolean).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND data_type = 'boolean'
        AND column_name IN %s
        """,
        (tuple(_IMPACT_COLUMNS),),
    )
    boolean_cols = {row[0] for row in cr.fetchall()}
    for column in _IMPACT_COLUMNS:
        # Column names come from the constant above, never from the
        # database, so plain formatting stays injection-free.
        if column not in boolean_cols:
            continue
        cr.execute(
            "ALTER TABLE matiamobility_ncr "
            "ALTER COLUMN %s TYPE varchar "
            "USING CASE "
            "WHEN %s THEN 'yes' "
            "WHEN NOT %s THEN 'no' "
            "ELSE NULL END" % (column, column, column)
        )
