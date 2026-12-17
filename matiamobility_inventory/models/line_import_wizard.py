# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Import sale/purchase/internal-transfer lines from a two-column Excel file."""

from openpyxl.utils.exceptions import InvalidFileException

from odoo import _, fields, models
from odoo.exceptions import UserError

from .line_import_parser import parse_code_qty_file

MAX_IMPORT_ROWS = 1000


class LineImportWizard(models.TransientModel):
    """Upload a part code + quantity list into the active document.

    One wizard serves three targets (sale order, purchase order, internal
    transfer). The opening action presets ``target`` and the parent document.
    Validation is fail-fast: unknown codes, ambiguous codes or bad rows abort
    the whole import with zero writes.
    """

    _name = "matiamobility.line.import.wizard"
    _description = "Import Document Lines from Excel"

    # Class-level selection labels: there is no record to read
    # ``self.env._`` from, so the plain ``_`` is the only option here.
    # pylint: disable=prefer-env-translation
    target = fields.Selection(
        selection=[
            ("sale", _("Sales Order")),
            ("purchase", _("Purchase Order")),
            ("picking", _("Internal Transfer")),
        ],
        string="Target",
        required=True,
    )
    # pylint: enable=prefer-env-translation
    file = fields.Binary(string="Excel File", required=True)
    filename = fields.Char(string="File Name")
    sale_order_id = fields.Many2one(
        "sale.order", string="Sales Order", ondelete="cascade"
    )
    purchase_order_id = fields.Many2one(
        "purchase.order", string="Purchase Order", ondelete="cascade"
    )
    picking_id = fields.Many2one(
        "stock.picking", string="Internal Transfer", ondelete="cascade"
    )

    def action_import(self):
        """Validate the file and append the parsed lines to the document.

        @return: client notification with the result summary.
        """
        self.ensure_one()
        self._check_extension()
        try:
            rows, errors, header_skipped = parse_code_qty_file(self.file or b"")
        except (ValueError, KeyError, InvalidFileException):
            raise UserError(
                self.env._(
                    "Cannot read %(file)s. Only .xlsx files with two columns "
                    "(part code, quantity) are supported.",
                    file=self.filename or "",
                )
            ) from None
        if len(rows) > MAX_IMPORT_ROWS:
            raise UserError(
                self.env._(
                    "Too many rows in %(file)s (maximum %(limit)s). Split the "
                    "file and try again.",
                    file=self.filename or "",
                    limit=MAX_IMPORT_ROWS,
                )
            )
        if errors:
            raise UserError(self._format_row_errors(errors))
        if not rows:
            raise UserError(
                self.env._("No data rows found in %(file)s.", file=self.filename or "")
            )
        products = self._resolve_products([code for code, _qty in rows])
        added = self._import_rows(rows, products)
        doc_name, record = self._target_record()
        record.message_post(body=self._success_body(doc_name, added, header_skipped))
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Lines Imported"),
                "message": self.env._(
                    "Added %(added)s lines to %(doc)s.",
                    added=added,
                    doc=doc_name,
                ),
                "type": "success",
                "sticky": False,
            },
        }

    def _check_extension(self):
        """Reject non-Excel uploads with a clear message.

        @raise UserError: when the file name does not end with .xlsx.
        """
        if not (self.filename or "").casefold().endswith(".xlsx"):
            raise UserError(
                self.env._(
                    "Only .xlsx files are supported (got %(file)s).",
                    file=self.filename or "",
                )
            )

    def _format_row_errors(self, errors):
        """Build the fail-fast message for unparsable rows.

        @param errors: list of (excel_row_number, reason, raw_value) tuples.
        @return: translated message listing every bad row.
        """
        lines = []
        for lineno, reason, _raw in errors:
            if reason == "empty_code":
                lines.append(
                    self.env._("Row %(row)s: empty product code.", row=lineno)
                )
            else:
                lines.append(
                    self.env._(
                        "Row %(row)s: quantity must be a positive number.",
                        row=lineno,
                    )
                )
        details = "; ".join(lines)
        return self.env._(
            "Cannot import %(file)s. Fix these rows and try again: %(details)s",
            file=self.filename or "",
            details=details,
        )

    def _resolve_products(self, codes):
        """Map distinct codes to products, failing fast on gaps.

        @param codes: list of part codes in file order (may repeat).
        @return: dict mapping each code to its single product.product.
        @raise UserError: when a code is missing or matches several products.
        """
        distinct = list(dict.fromkeys(codes))
        found = self.env["product.product"].search([("default_code", "in", distinct)])
        by_code = {}
        for product in found:
            by_code.setdefault(product.default_code, []).append(product)
        missing = [code for code in distinct if code not in by_code]
        ambiguous = [code for code in distinct if len(by_code.get(code, [])) > 1]
        if missing:
            raise UserError(
                self.env._(
                    "These product codes were not found (nothing was added): "
                    "%(codes)s.",
                    codes=", ".join(missing),
                )
            )
        if ambiguous:
            raise UserError(
                self.env._(
                    "These product codes match more than one product "
                    "(nothing was added): %(codes)s.",
                    codes=", ".join(ambiguous),
                )
            )
        return {code: by_code[code][0] for code in distinct}

    def _target_record(self):
        """Return the (display name, record) pair for the active target.

        @return: (document display name, target record).
        @raise UserError: when the target or document state is not allowed.
        """
        if self.target == "sale":
            order = self.sale_order_id
            if not order or order.state not in ("draft", "sent"):
                raise UserError(
                    self.env._(
                        "This action is only available on draft or sent "
                        "quotations."
                    )
                )
            return order.display_name, order
        if self.target == "purchase":
            order = self.purchase_order_id
            if not order or order.state not in ("draft", "sent"):
                raise UserError(
                    self.env._("This action is only available on draft RFQs.")
                )
            return order.display_name, order
        picking = self.picking_id
        if (
            not picking
            or picking.state != "draft"
            or picking.picking_type_id.code != "internal"
            or picking.picking_type_id.sequence_code != "INT"
        ):
            raise UserError(
                self.env._(
                    "This action is only available on draft internal "
                    "transfers."
                )
            )
        return picking.display_name, picking

    def _import_rows(self, rows, products):
        """Create the document lines for already validated rows.

        @param rows: list of (code, qty) tuples.
        @param products: dict mapping each code to its product.
        @return: number of created lines.
        """
        if self.target == "sale":
            return self._import_sale_lines(rows, products)
        if self.target == "purchase":
            return self._import_purchase_lines(rows, products)
        return self._import_picking_moves(rows, products)

    def _import_sale_lines(self, rows, products):
        """Append sale order lines, mirroring the UI onchange for prices.

        @param rows: list of (code, qty) tuples.
        @param products: dict mapping each code to its product.
        @return: number of created lines.
        """
        order = self.sale_order_id
        new_lines = self.env["sale.order.line"].create(
            [
                {
                    "order_id": order.id,
                    "product_id": products[code].id,
                    "product_uom_qty": qty,
                    "product_uom_id": products[code].uom_id.id,
                }
                for code, qty in rows
            ]
        )
        for line in new_lines:
            line._onchange_product_id()
        return len(new_lines)

    def _import_purchase_lines(self, rows, products):
        """Append purchase order lines, mirroring the UI onchange for prices.

        Quantity is set after the onchange because the UI onchange resets it
        before suggesting a default.

        @param rows: list of (code, qty) tuples.
        @param products: dict mapping each code to its product.
        @return: number of created lines.
        """
        order = self.purchase_order_id
        new_lines = self.env["purchase.order.line"].create(
            [{"order_id": order.id, "product_id": products[code].id} for code, _qty in rows]
        )
        for line in new_lines:
            line.onchange_product_id()
        for line, (_code, qty) in zip(new_lines, rows, strict=True):
            line.product_qty = qty
        return len(new_lines)

    def _import_picking_moves(self, rows, products):
        """Append draft stock moves to a draft internal transfer.

        The transfer stays draft, so no reservation is created (reservation
        happens at confirm). Locations and company come from the picking.

        @param rows: list of (code, qty) tuples.
        @param products: dict mapping each code to its product.
        @return: number of created moves.
        """
        picking = self.picking_id
        before = set(picking.move_ids.ids)
        picking.write(
            {
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": products[code].id,
                            "product_uom_qty": qty,
                            "product_uom": products[code].uom_id.id,
                            "location_id": picking.location_id.id,
                            "location_dest_id": picking.location_dest_id.id,
                            "company_id": picking.company_id.id,
                        },
                    )
                    for code, qty in rows
                ]
            }
        )
        return len(set(picking.move_ids.ids) - before)

    def _success_body(self, doc_name, added, header_skipped):
        """Build the plain-text chatter note for a successful import.

        @param doc_name: document display name.
        @param added: number of created lines.
        @param header_skipped: whether the first row was treated as a header.
        @return: translated plain-text body (Odoo wraps it, no HTML here).
        """
        if header_skipped:
            return self.env._(
                "Added %(added)s lines to %(doc)s from %(file)s. "
                "First row treated as header and skipped.",
                added=added,
                doc=doc_name,
                file=self.filename or "",
            )
        return self.env._(
            "Added %(added)s lines to %(doc)s from %(file)s.",
            added=added,
            doc=doc_name,
            file=self.filename or "",
        )
