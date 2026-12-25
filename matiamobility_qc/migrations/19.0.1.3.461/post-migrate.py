# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Convert step image attachments (M2M) into sequenced photo rows.

The old ``step_image_ids`` Many2many (relation table
``qc_plan_line_step_image_rel``) becomes the ordered One2many
``step_photo_ids`` on the new ``matiamobility.qc.plan.line.image``
model. Existing attachments keep their upload order (attachment id)
as sequence 10, 20, 30...; the first photo is mirrored into the
line's Step Image by the model's sync hook. Idempotent: rows are
only created for lines without photo rows yet.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        "SELECT 1 FROM information_schema.tables "
        "WHERE table_name = 'qc_plan_line_step_image_rel'"
    )
    if not cr.fetchone():
        return
    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    cr.execute(
        "SELECT line_id, attachment_id FROM qc_plan_line_step_image_rel "
        "ORDER BY line_id, attachment_id"
    )
    by_line = {}
    for line_id, attachment_id in cr.fetchall():
        by_line.setdefault(line_id, []).append(attachment_id)
    photo_model = env["matiamobility.qc.plan.line.image"]
    created = 0
    for line_id, attachment_ids in by_line.items():
        line = env["matiamobility.qc.plan.line"].browse(line_id).exists()
        if not line or line.step_photo_ids:
            continue
        for idx, attachment_id in enumerate(attachment_ids, 1):
            attachment = env["ir.attachment"].browse(attachment_id).exists()
            if not attachment or not attachment.datas:
                continue
            photo_model.create(
                {
                    "line_id": line.id,
                    "sequence": idx * 10,
                    "image": attachment.datas,
                }
            )
            created += 1
    cr.execute("DROP TABLE IF EXISTS qc_plan_line_step_image_rel")
    _logger.info("Step photo migration: %s photo rows created", created)
