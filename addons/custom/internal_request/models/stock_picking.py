from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        res = super().button_validate()

        for picking in self:
            if (
                picking.picking_type_id.code == "incoming"
                and picking.purchase_id
                and picking.purchase_id.internal_request_id
            ):
                ir = picking.purchase_id.internal_request_id

                if ir.fully_received:
                    ir.state = "done"

        return res
