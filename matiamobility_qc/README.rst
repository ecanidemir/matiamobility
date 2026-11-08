Matia QC
=========

ISO 13485 quality control for medical devices
(TR + EN bilingual, no OCA/standard Quality app).

Inspection plans per product template (HTML + PDF drawings + criteria,
revisioned). Checks from receipts / manufacturing orders (one per MO;
split serial MOs each get their own). Pass/fail + note per criterion,
one-click NCR bridge.

NCR flow: draft → under review → decided → closed (+ draft → cancelled).
Reporters file and submit; only NCR Manager evaluates, decides, closes.

Dispositions: return to stock, conditional acceptance (concession),
scrap, return to vendor (outgoing transfer), rework (adverse-effect
assessment + re-verification mandatory).

NCR locations live per warehouse directly under the warehouse view root
with the Odoo 15 names (``WHTR/NCR Alanı``, ``WHUS/NCR Storage``), created or
healed by the install hook (``ensure_ncr_locations``) via the shared
``ncr_location`` resolver; warehouses have no XMLIDs so pure XML
records cannot target them. A legacy ``Stock/NCR`` is moved in place,
never duplicated.

See ``plans/ncr_design.md`` (repo root) for the full design.
