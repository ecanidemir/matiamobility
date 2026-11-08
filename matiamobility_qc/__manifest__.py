{
    "name": "Matia QC (Quality Control & NCR)",
    "version": "19.0.1.0.0",
    "category": "Matia",
    "summary": "ISO 13485 quality control: inspection plans, checks, NCR lifecycle.",
    "description": """
Matia QC
========

ISO 13485 quality control for medical devices (no OCA/standard Quality app).

* Inspection plans per product template: HTML instruction, PDF drawings,
  free-text criteria, revisioned.
* Inspection checks from receipts / manufacturing orders (one per MO):
  plan shown on screen, pass/fail + note per criterion, one-click NCR.
* Nonconforming product control: NCR lifecycle, segregation to the
  per-warehouse NCR location, five dispositions with stock effect.
* Bilingual UI: source strings English, full Turkish translation.
""",
    "author": "Matia Robotics",
    "website": "https://matia.cloudpepper.site",
    "license": "AGPL-3",
    "depends": ["stock", "mrp", "purchase", "mail"],
    "data": [
        "security/ncr_groups.xml",
        "security/ir.model.access.csv",
        "security/ncr_rules.xml",
        "views/ncr_views.xml",
        "views/qc_views.xml",
        "views/picking_views.xml",
        "views/production_views.xml",
        "views/menu.xml",
        "data/ncr_sequence.xml",
        "data/qc_sequence.xml",
        "reports/ncr_report.xml",
        "wizards/ncr_create_wizard_views.xml",
    ],
    "post_init_hook": "ensure_ncr_locations",
    "installable": True,
    "application": False,
    "auto_install": False,
}
