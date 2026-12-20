{
    "name": "Matia QC (Quality Control & NCR)",
    "version": "19.0.1.3.309",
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
  per-warehouse NCR location, five decisions executed via draft documents, split-by-decision child NCRs, repair jobs with part traceability, and inline evidence gallery.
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
        "wizards/ncr_create_wizard_views.xml",
        "wizards/ncr_decide_wizard_views.xml",
        "wizards/ncr_split_wizard_views.xml",
        "wizards/ncr_redecide_wizard_views.xml",
        "wizards/ncr_verify_wizard_views.xml",
        "wizards/ncr_evidence_wizard_views.xml",
        "wizards/ncr_location_audit_wizard_views.xml",
        "wizards/ncr_rework_consume_wizard_views.xml",
        "wizards/ncr_rework_overuse_wizard_views.xml",
        "wizards/ncr_rework_nomaterial_wizard_views.xml",
        "wizards/ncr_rework_pick_wizard_views.xml",
        "wizards/ncr_linked_wizard_views.xml",
        "wizards/ncr_concession_wizard_views.xml",
        # Reports must load BEFORE the views: views/ncr_views.xml references
        # action_report_ncr via %(...)d, which is resolved at load time.
        # A clean install otherwise fails with "External ID not found"
        # (prod/staging survived because the action already existed).
        "reports/ncr_report.xml",
        "reports/qc_report.xml",
        "views/ncr_views.xml",
        "views/ncr_pdf_preview_views.xml",
        "views/ncr_rework_views.xml",
        "views/qc_views.xml",
        "views/qc_settings_views.xml",
        "views/qc_doc_matrix_views.xml",
        "views/picking_views.xml",
        "views/production_views.xml",
        "views/menu.xml",
        "views/containment_views.xml",
        "views/requirement_views.xml",
        "data/ncr_sequence.xml",
        "data/qc_sequence.xml",
        "data/ncr_containment_actions.xml",
        "data/ncr_requirement_categories.xml",
        "data/ncr_notify_rules.xml",
        "data/qc_criterion_library_data.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "matiamobility_qc/static/src/**/*.js",
            "matiamobility_qc/static/src/scss/*.scss",
        ],
    },
    "post_init_hook": "ensure_ncr_setup",
    "installable": True,
    "application": True,
    "auto_install": False,
}
