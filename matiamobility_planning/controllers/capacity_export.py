# -*- coding: utf-8 -*-
"""Capacity screen-mirror Excel export (19).

Kaynak: matia (Odoo 15) ``controllers/main.py``. Tablo duzeni
``capacity_sheet.py`` ile paylasilir (ekran aynasi + birlesik export
asla ayrilmaz). Route 19 adiyla:
``/matiamobility_planning/capacity/export_xlsx``.
"""
import io
import json
from datetime import datetime
from odoo import _, http
from odoo.http import request

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None

from .capacity_sheet import (
    CAPACITY_TITLE,
    capacity_csv_lines,
    write_capacity_sheet,
)


class MatiamobilityPlanningExportController(http.Controller):
    """Screen-mirror capacity export."""

    @http.route('/matiamobility_planning/capacity/export_xlsx', type='http',
                auth='user', methods=['POST'], csrf=False)
    def export_xlsx(self, **kwargs):
        """Excel sheet exactly matching the visible screen columns/rows.

        Capacity screen mirror; every internal user may export what
        the Capacity page already shows them.

        @return: xlsx download (or UTF-8 BOM CSV without xlsxwriter).
        """
        if not request.env.user.has_group('base.group_user'):
            return request.not_found()
        data_json = kwargs.get('data')
        if not data_json:
            return request.not_found()

        try:
            data = json.loads(data_json)
        except (TypeError, ValueError):
            return request.not_found()
        if not isinstance(data, dict):
            return request.not_found()
        headers = data.get('headers', [])
        groups = data.get('groups', [])
        filter_info = data.get('filter_info', '')
        if not isinstance(headers, list) or not headers \
                or not isinstance(groups, list):
            return request.make_response(
                self.env._('Capacity export payload is malformed. '
                  'Please retry the export.'),
                status=400)
        for _grp in groups:
            if not isinstance(_grp, dict) or not isinstance(
                    _grp.get('items', []) or [], list):
                return request.make_response(
                    self.env._('Capacity export payload is malformed. '
                      'Please retry the export.'),
                    status=400)

        if sum(len(g.get('items', []) or []) for g in groups) > 5000:
            return request.make_response(
                self.env._('Too many capacity rows (max 5000).'), status=400)

        if not xlsxwriter:
            csv_lines = capacity_csv_lines(
                headers, groups, filter_info, title=self.env._(CAPACITY_TITLE))
            content = '\r\n'.join(csv_lines).encode('utf-8')
            filename = "TekRMD_Stock_Capacity_Plan_%s.csv" % (
                datetime.now().strftime('%Y%m%d_%H%M'))
            return request.make_response(
                content,
                headers=[
                    ('Content-Type', 'text/csv; charset=utf-8'),
                    ('Content-Disposition',
                     'attachment; filename=%s' % filename),
                ]
            )

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('TekRMD Capacity Plan')
        write_capacity_sheet(
            workbook, worksheet, headers, groups, filter_info,
            title=self.env._(CAPACITY_TITLE))

        workbook.close()
        output.seek(0)

        filename = "TekRMD_Stock_Capacity_Plan_%s.xlsx" % (
            datetime.now().strftime('%Y%m%d_%H%M'))
        return request.make_response(
            output.getvalue(),
            headers=[
                ('Content-Type',
                 'application/vnd.openxmlformats-officedocument'
                 '.spreadsheetml.sheet'),
                ('Content-Disposition',
                 'attachment; filename=%s' % filename),
            ]
        )
