# MO Operator Guide — Working Notes (Enes, 2026-11-16)

Source: user notes, to be expanded. Doc target: shopfloor operator, simple English.
Example MO: WHUS/MO/26-00072 (staging).

## Note 1 — Paper form used for warehouse picking (2026-11-16)

MO printout is also the warehouse pick list. Three ways:

1. **Reserved print (lots on paper):** Reserve first (Check Availability), then print.
   Paper shows lot/serial per line. Warehouse picks exactly what is written.
2. **Unreserved / blank print (write by hand):** Unreserve first, print blank.
   Warehouse writes the picked lot on the paper with a pen while picking.
   Then the user types the handwritten lots into the MO.
3. **Hybrid (recommended in practice):** Print while reserved, but if the warehouse
   takes something else, they cross out / write the change on the paper.
   Then the MO lots are corrected in Odoo from the paper notes.

Open questions for next notes: which option is default? Who prints? When?

## Note 2 — Serial generation: Generate vs manual, Clear matters (2026-11-16)

- **Generate Serial** creates the next serial in Matia format automatically
  (e.g. TEKRMD02 uses the 8-char TEKRMD rule). Operators should use it,
  not invent numbers.
- If the generated serial will **not** be used, press **Clear**.
  This matters: without Clear the generated serial stays in the system
  as a dead lot and pollutes stock.lot (Clear deletes only Generate-made,
  still-unused lots; manual/used ones are kept).
- Manual typing is allowed but must follow the same Matia format
  (system validates it on the MO form).
- Print order: generate the serial FIRST, then print the MO form,
  so the finished-product serial field is not empty on the paper.

## Note 3 — Locks + availability drill-down + reservation move (2026-11-16)

- Component lines are locked: operators cannot add/remove lines
  (prevents errors).
- Each component's availability is visible on the **Available (forecast report)**
  button; clicking it opens stock on-hand + reserved detail.
- If a part is reserved for another MO, it can be unreserved there and
  reserved for this MO (check this for parts that do not show Available).
- Work Orders tab: starting/stopping work orders is disabled
  (time is entered only in the Produce window).

## Note 4 — Manual lot pick via Details + Scheduled Date (2026-11-16)

- To pick a lot/serial for a component by hand: click **Details**
  on that line; choose from the lots shown in stock.
- **Scheduled Date** = estimated start date of the MO;
  used for forward planning.
