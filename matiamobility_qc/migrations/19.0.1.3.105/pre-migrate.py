# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Convert ``supplier_related`` from boolean to Yes/No selection.

The form checkbox could not tell "answered No" from "forgot to answer",
so missed ticks locked silently into submitted NCRs. The field becomes a
required Yes/No selection; existing answers map one-to-one
(True -> 'yes', False -> 'no'), untouched (NULL) rows stay NULL so the
form forces an explicit choice.

Idempotent: runs only when the column is still boolean; reruns and
fresh installs (no table/column yet) are no-ops.
"""


def migrate(cr, version):
    """Alter the column type, preserving every existing answer.

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    cr.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name = 'matiamobility_ncr'
                  AND column_name = 'supplier_related'
                  AND data_type = 'boolean'
            ) THEN
                ALTER TABLE matiamobility_ncr
                    ALTER COLUMN supplier_related TYPE varchar
                    USING CASE
                        WHEN supplier_related IS TRUE THEN 'yes'
                        WHEN supplier_related IS FALSE THEN 'no'
                    END;
            END IF;
        END $$;
        """
    )
