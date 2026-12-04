# -*- coding: utf-8 -*-
{
    'name': 'Matia Planning (19)',
    'version': '19.0.1.2.13',
    'category': 'Inventory/Inventory',
    'summary': 'Device capacity, procurement preview and product cost (Odoo 19 rewrite)',
    'description': """Odoo 19 CE rewrite of matia_stock_planning.
Capacity + procurement preview + product cost + exports.
Owl2 frontend, no stored fields on stateless services.""",
    'author': 'Matia Robotics',
    'website': 'https://matiamobility.com',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'stock',
        'stock_picking_batch',
        'mrp',
        'purchase',
        'mail',
    ],
    'external_dependencies': {
        'python': ['xlsxwriter'],
    },
    'data': [
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'views/planning_views.xml',
        'views/planning_menus.xml',
        'views/count_sheet_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'matiamobility_planning/static/src/xml/capacity.xml',
            'matiamobility_planning/static/src/xml/cost.xml',
            'matiamobility_planning/static/src/xml/plan.xml',
            'matiamobility_planning/static/src/xml/export_dialog.xml',
            'matiamobility_planning/static/src/scss/**/*.scss',
            'matiamobility_planning/static/src/js/capacity.js',
            'matiamobility_planning/static/src/js/cost.js',
            'matiamobility_planning/static/src/js/plan.js',
            'matiamobility_planning/static/src/js/export_dialog.js',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
