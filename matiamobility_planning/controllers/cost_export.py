# -*- coding: utf-8 -*-
"""Product Cost Excel export (19).

Kaynak: matia (Odoo 15) ``controllers/product_cost_export.py``.
Tek tablo duzeni: 4 maliyet grubu TEK duz tabloda (Screws Base'e dahil).
Route 19 adiyla: ``/matiamobility_planning/cost/export_xlsx``.
Paylasilan yazicilar (``write_cost_sheet`` / ``cost_csv_lines``) birlesik
export (``plan_export.py``) tarafindan da kullanilir.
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


# Single-table layout: the 4 cost groups collapse into ONE flat table.
# Screws belong to Base in Excel (same 1-device set).
_GROUP_LABEL = {'base': 'Base', 'screws': 'Base',
                'outdoor': 'Outdoor', 'seat': 'Seat'}
# Base block stays contiguous: base lines, then screws-as-Base.
_PLAN = [('Base', ['base', 'screws']),
         ('Outdoor', ['outdoor']),
         ('Seat', ['seat'])]
_COLUMNS_BASE = ['Group', 'Code', 'Part', 'Usage Qty', 'UoM',
                 'Unit USD', 'BOM Cost USD']
# Width caps for the base columns (Group, Code, Part, Usage, UoM,
# Unit, BOM). The optional Level column caps at 8, the combo-summary
# overflow column at 12.
_WIDTH_CAPS_BASE = [14, 20, 60, 12, 10, 14, 16]
_LEVEL_CAP = 8


def _usd0_rounded(val):
    """Rounded USD display, no cents (e.g. $4,598).

    @param val: numeric amount.
    @return: str like '$4,598' (fail-safe '$0').
    """
    try:
        return '$%s' % '{:,.0f}'.format(float(val or 0))
    except (TypeError, ValueError):
        return '$0'


class MatiamobilityCostExportController(http.Controller):
    """Standalone Product Cost export (admin-only)."""

    @http.route('/matiamobility_planning/cost/export_xlsx', type='http',
                auth='user', methods=['POST'], csrf=False)
    def export_xlsx(self, **kwargs):
        """Product Cost sheet from the screen payload.

        @return: xlsx download (or CSV fallback without xlsxwriter).
        """
        data_json = kwargs.get('data')
        if not data_json:
            return request.not_found()
        if not request.env.user.has_group('base.group_system'):
            return request.not_found()
        try:
            data = json.loads(data_json)
        except (TypeError, ValueError):
            return request.not_found()
        if not isinstance(data, dict):
            return request.not_found()
        combos = data.get('combos', {}) or {}
        groups = data.get('groups', []) or []
        if not isinstance(groups, list):
            return request.make_response(
                self.env._('Cost export payload is malformed. '
                  'Please retry the export.'),
                status=400)
        for _grp in groups:
            if not isinstance(_grp, dict) or not isinstance(
                    _grp.get('items', []) or [], list):
                return request.make_response(
                    self.env._('Cost export payload is malformed. '
                      'Please retry the export.'),
                    status=400)
        if sum(len(g.get('items', []) or []) for g in groups) > 5000:
            return request.make_response(
                self.env._('Too many cost rows (max 5000).'), status=400)

        if not xlsxwriter:
            csv = cost_csv_lines(combos, groups)
            lines = ['\ufeff' + csv[0]]
            lines.extend(csv[1:])
            content = '\r\n'.join(lines).encode('utf-8')
            filename = 'Product_Cost_%s.csv' % datetime.now().strftime(
                '%Y%m%d_%H%M')
            return request.make_response(
                content,
                headers=[
                    ('Content-Type', 'text/csv; charset=utf-8'),
                    ('Content-Disposition',
                     'attachment; filename=%s' % filename),
                ])
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = workbook.add_worksheet('Product Cost')
        write_cost_sheet(workbook, ws, combos, groups)
        workbook.close()
        output.seek(0)
        filename = 'Product_Cost_%s.xlsx' % datetime.now().strftime(
            '%Y%m%d_%H%M')
        return request.make_response(
            output.getvalue(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument'
                 '.spreadsheetml.sheet'),
                ('Content-Disposition',
                 'attachment; filename=%s' % filename),
            ])


def _lvl0(itm):
    """Item level as int, fail-safe 0 for crafted payloads.

    @param itm: item dict (or anything).
    @return: int level.
    """
    try:
        return int(itm.get('level', 0) or 0)
    except (TypeError, ValueError, AttributeError):
        return 0


def _cost_layout(groups):
    """Shared table layout for the Product Cost sheet.

    @param groups: writer-shape cost groups.
    @return: dict with by_key, has_level, columns, caps, col index,
        bom/level/helper/sum letters (None when no Level column).
    """
    by_key = {g.get('key'): g for g in (groups or [])
              if isinstance(g, dict) and g.get('key')}
    # Level column appears only when a sub-BOM is expanded
    # (any item with level > 0): Group | Level | Code | ...
    has_level = any(
        _lvl0(itm) > 0
        for grp in by_key.values()
        for itm in (grp.get('items', []) or [])
        if isinstance(itm, dict))
    columns = (['Group', 'Level'] if has_level
               else ['Group']) + _COLUMNS_BASE[1:]
    caps = ([_WIDTH_CAPS_BASE[0], _LEVEL_CAP] if has_level
            else [_WIDTH_CAPS_BASE[0]]) + _WIDTH_CAPS_BASE[1:]
    col = {name: idx for idx, name in enumerate(columns)}
    bom_letter = chr(ord('A') + col['BOM Cost USD'])
    if has_level:
        level_letter = chr(ord('A') + col['Level'])
        helper_col = col['BOM Cost USD'] + 1
        helper_letter = chr(ord('A') + helper_col)
        sum_letter = helper_letter
    else:
        level_letter = None
        helper_col = None
        sum_letter = bom_letter
    return {'by_key': by_key, 'has_level': has_level,
            'columns': columns, 'caps': caps, 'col': col,
            'bom_letter': bom_letter, 'level_letter': level_letter,
            'helper_col': helper_col, 'sum_letter': sum_letter}


def cost_csv_lines(combos, groups):
    """CSV fallback lines for the Product Cost sheet.

    @param combos: combo totals dict.
    @param groups: writer-shape cost groups.
    @return: list of text lines.
    """
    lay = _cost_layout(groups)
    by_key = lay['by_key']
    has_level = lay['has_level']
    columns = lay['columns']
    lines = ['Product Cost - 1-device set (USD)']

    lines.append('Full: %s | Base: %s | Base+Outdoor: %s | '
                         'Base+Seat: %s'
                     % (
                         _usd0_rounded(combos.get('full')),
                         _usd0_rounded(combos.get('base')),
                         _usd0_rounded(combos.get('base_outdoor')),
                         _usd0_rounded(combos.get('base_seat'))))
    lines.append(';'.join(columns))
    for label, keys in _PLAN:
        for key in keys:
            grp = by_key.get(key)
            if not grp:
                continue
            for itm in grp.get('items', []) or []:
                if not isinstance(itm, dict):
                    continue
                lvl = _lvl0(itm)
                vals = {
                    'Group': label,
                    'Code': itm.get('code', '') or '',
                    'Part': itm.get('name', ''),
                    'Usage Qty': itm.get('usage', ''),
                    'UoM': itm.get('uom', ''),
                    'Unit USD': itm.get('unit_usd', ''),
                    'BOM Cost USD': itm.get('ext_usd', ''),
                }
                if has_level:
                    vals['Level'] = 'L%d' % lvl if lvl else ''
                lines.append(';'.join(
                    str(vals.get(c, '')) for c in columns))
    return lines


def write_cost_sheet(workbook, ws, combos, groups):
    """Write the Product Cost sheet (shared with plan export).

    @param workbook: xlsxwriter Workbook.
    @param ws: target worksheet.
    @param combos: combo totals dict.
    @param groups: writer-shape cost groups.
    @return: None.
    """
    lay = _cost_layout(groups)
    by_key = lay['by_key']
    has_level = lay['has_level']
    columns = lay['columns']
    caps = lay['caps']
    _C = lay['col']
    bom_letter = lay['bom_letter']
    level_letter = lay['level_letter']
    helper_col = lay['helper_col']
    sum_letter = lay['sum_letter']
    title_fmt = workbook.add_format(
        {'bold': True, 'font_size': 14})
    combo_fmt = workbook.add_format({'bold': True})
    header_fmt = workbook.add_format(
        {'bold': True, 'bg_color': '#1e40af', 'font_color': '#ffffff',
         'border': 1, 'align': 'center', 'valign': 'vcenter'})
    text_fmt = workbook.add_format({'border': 1})
    level_fmt = workbook.add_format(
        {'border': 1, 'align': 'center'})
    qty_fmt = workbook.add_format(
        {'border': 1, 'align': 'center', 'num_format': '#,##0.00'})
    usd_fmt = workbook.add_format(
        {'border': 1, 'num_format': '"$"#,##0.00'})
    usd_child_fmt = workbook.add_format(
        {'border': 1, 'num_format': '"$"#,##0.00',
         'font_color': 'gray'})
    sub_label_fmt = workbook.add_format(
        {'bold': True, 'bg_color': '#dbeafe', 'border': 1})
    sub_usd_fmt = workbook.add_format(
        {'bold': True, 'bg_color': '#dbeafe', 'border': 1,
         'num_format': '"$"#,##0.00'})
    total_label_fmt = workbook.add_format(
        {'bold': True, 'bg_color': '#bfdbfe', 'border': 1})
    total_usd_fmt = workbook.add_format(
        {'bold': True, 'bg_color': '#bfdbfe', 'border': 1,
         'num_format': '"$"#,##0.00'})
    row = 0
    ws.write(row, 0, 'Product Cost - 1-device set (USD)', title_fmt)
    row += 1
    ws.write(row, 0, 'Full: %s | Base: %s | Base+Outdoor: %s | '
                    'Base+Seat: %s' % (
        _usd0_rounded(combos.get('full')),
        _usd0_rounded(combos.get('base')),
        _usd0_rounded(combos.get('base_outdoor')),
        _usd0_rounded(combos.get('base_seat'))), combo_fmt)
    row += 2
    header_row = row
    ws.write_row(header_row, 0, columns, header_fmt)
    if has_level:
        ws.write(header_row, helper_col, 'L0 Cost', header_fmt)
    row += 1
    widths = [len(c) for c in columns]

    def _bump(col, val):
        """Track the widest display value per column.

        @param col: column index.
        @param val: cell value.
        @return: None.
        """
        if val is None:
            return
        widths[col] = max(widths[col], len(str(val)))

    spans = {}
    filter_end = header_row

    def _fnum0(v):
        """Float, fail-safe 0.0 for crafted payloads.

        @param v: raw value.
        @return: float.
        """
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0

    def _write_detail(label, itm):
        """Write one flat detail row.

        @param label: group label.
        @param itm: item dict.
        @return: Excel 1-based row number.
        """
        if not isinstance(itm, dict):
            return _write_detail.row + 1
        global_row = _write_detail.row
        lvl = _lvl0(itm)
        code = itm.get('code', '') or ''
        name = itm.get('name', '') or ''
        usage = _fnum0(itm.get('usage'))
        uom = itm.get('uom', '') or ''
        unit = _fnum0(itm.get('unit_usd'))
        ext = _fnum0(itm.get('ext_usd'))
        ws.write(global_row, _C['Group'], label, text_fmt)
        if has_level:
            ws.write(global_row, _C['Level'],
                     'L%d' % lvl if lvl else '', level_fmt)
            _bump(_C['Level'], 'L%d' % lvl if lvl else '')
        ws.write(global_row, _C['Code'], code, text_fmt)
        ws.write(global_row, _C['Part'], name, text_fmt)
        ws.write_number(global_row, _C['Usage Qty'], usage, qty_fmt)
        ws.write(global_row, _C['UoM'], uom, text_fmt)
        money_fmt = (usd_child_fmt if lvl > 0 else usd_fmt)
        ws.write_number(global_row, _C['Unit USD'], unit, money_fmt)
        ws.write_number(global_row, _C['BOM Cost USD'], ext, money_fmt)
        if has_level:
            excel_row = global_row + 1
            ws.write_formula(
                global_row, helper_col,
                '=IF(%s%d="",%s%d,0)' % (
                    level_letter, excel_row, bom_letter, excel_row))
        er = global_row + 1
        rngs = spans.setdefault(label, [])
        if rngs and rngs[-1][1] + 1 == er:
            rngs[-1] = (rngs[-1][0], er)
        else:
            rngs.append((er, er))
        _bump(_C['Group'], label)
        _bump(_C['Code'], code)
        _bump(_C['Part'], name)
        _bump(_C['Usage Qty'], '%.2f' % usage)
        _bump(_C['UoM'], uom)
        _bump(_C['Unit USD'], '$%.2f' % unit)
        _bump(_C['BOM Cost USD'], '$%.2f' % ext)
        _write_detail.row += 1
        return global_row + 1

    _write_detail.row = row
    for label, keys in _PLAN:
        for key in keys:
            grp = by_key.get(key)
            items = (grp.get('items', []) or []) if grp else []
            for itm in items:
                _write_detail(label, itm)
        label_spans = spans.get(label, [])
        if not label_spans:
            continue
        sr = _write_detail.row
        refs = ','.join('%s%d:%s%d' % (sum_letter, a, sum_letter, b)
                        for a, b in label_spans)
        ws.write(sr, _C['Group'], label, sub_label_fmt)
        for c in range(1, _C['BOM Cost USD']):
            if c == _C['Part']:
                ws.write(sr, c, '%s Subtotal' % label, sub_label_fmt)
            else:
                ws.write(sr, c, '', sub_label_fmt)
        ws.write_formula(sr, _C['BOM Cost USD'],
                         '=SUBTOTAL(109,%s)' % refs, sub_usd_fmt)
        if has_level:
            ws.write(sr, helper_col, '', sub_label_fmt)
        _bump(_C['Part'], '%s Subtotal' % label)
        _write_detail.row += 1
        filter_end = sr
    row = _write_detail.row
    all_refs = ','.join('%s%d:%s%d' % (sum_letter, a, sum_letter, b)
                        for rngs in spans.values() for a, b in rngs)
    if all_refs:
        row += 1
        for c in range(0, _C['BOM Cost USD']):
            if c == _C['Part']:
                ws.write(row, c, 'GRAND TOTAL', total_label_fmt)
            else:
                ws.write(row, c, '', total_label_fmt)
        ws.write_formula(row, _C['BOM Cost USD'],
                         '=SUBTOTAL(109,%s)' % all_refs,
                         total_usd_fmt)
        if has_level:
            ws.write(row, helper_col, '', total_label_fmt)
        _bump(_C['Part'], 'GRAND TOTAL')
    for idx, (w, cap) in enumerate(zip(widths, caps)):
        ws.set_column(idx, idx, min(w + 2, cap))
    if has_level:
        ws.set_column(helper_col, helper_col, None, None,
                      {'hidden': True})
    if filter_end > header_row:
        ws.autofilter(header_row, 0, filter_end, len(columns) - 1)
    ws.freeze_panes(header_row + 1, 0)
    ws.set_landscape()
    ws.fit_to_pages(1, 0)
