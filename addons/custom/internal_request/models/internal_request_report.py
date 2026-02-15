from odoo import models, fields, tools


class InternalRequestReport(models.Model):
    _name = "internal.request.report"
    _description = "Internal Request vs PO vs Receipt"
    _auto = False

    request_id = fields.Many2one("internal.request", string="Internal Request")
    vendor_id = fields.Many2one("res.partner", string="Vendor")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved_lvl1", "Approved Level 1"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("done", "Done"),
        ],
        string="IR State",
    )

    total_requested = fields.Float(string="Total Requested")
    total_ordered = fields.Float(string="Total Ordered (PO)")
    total_received = fields.Float(string="Total Received")

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
        CREATE OR REPLACE VIEW {self._table} AS (
            SELECT
                ir.id AS id,
                ir.id AS request_id,
                ir.vendor_id AS vendor_id,
                ir.state AS state,

                COALESCE(SUM(irl.quantity), 0) AS total_requested,
                COALESCE(SUM(pol.product_qty), 0) AS total_ordered,
                COALESCE(SUM(sml.quantity), 0) AS total_received

            FROM internal_request ir
            LEFT JOIN internal_request_line irl
                ON irl.request_id = ir.id

            LEFT JOIN purchase_order po
                ON po.internal_request_id = ir.id
            LEFT JOIN purchase_order_line pol
                ON pol.order_id = po.id

            LEFT JOIN stock_move sm
                ON sm.purchase_line_id = pol.id
            LEFT JOIN stock_picking sp
                ON sp.id = sm.picking_id
               AND sp.state = 'done'
               AND sp.picking_type_id IN (
                   SELECT id FROM stock_picking_type WHERE code = 'incoming'
               )

            LEFT JOIN stock_move_line sml
                ON sml.move_id = sm.id

            GROUP BY ir.id, ir.vendor_id, ir.state
        )
    """)
