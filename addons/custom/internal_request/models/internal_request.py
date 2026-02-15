from odoo import models, fields, api
from odoo.exceptions import UserError


class InternalRequest(models.Model):
    _name = "internal.request"
    _description = "Internal Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(
        string="Request Number", required=True, copy=False, default="New"
    )

    requester_id = fields.Many2one(
        "res.users",
        string="Requester",
        default=lambda self: self.env.user,
        readonly=True,
    )

    date_request = fields.Date(
        string="Request Date", default=fields.Date.today, readonly=True
    )

    approver_lvl1_id = fields.Many2one(
        "res.users", string="Approved by (Level 1)", readonly=True
    )

    approver_lvl2_id = fields.Many2one(
        "res.users", string="Approved by (Level 2)", readonly=True
    )

    purchase_order_id = fields.Many2one(
        "purchase.order",
        string="Purchase Order",
        readonly=True,
    )

    po_count = fields.Integer(compute="_compute_po_count")

    vendor_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        domain=[("supplier_rank", ">", 0)],
        required=True,
    )

    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("approved_lvl1", "Approved Level 1"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("cancelled", "Cancelled"),
            ("done", "Done"),
        ],
        default="draft",
        tracking=True,
    )

    receipt_count = fields.Integer(string="Receipts", compute="_compute_receipt_count")

    fully_received = fields.Boolean(
        string="Fully Received",
        compute="_compute_fully_received",
        store=True,
    )

    reject_reason = fields.Text(string="Reject Reason", tracking=True)

    # picking_ids = fields.One2many(
    #     "stock.picking",
    #     "internal_request_id",
    #     string="Receipts",
    # )

    # 🔑 helper fields (ODOO 17 WAY)
    is_draft = fields.Boolean(compute="_compute_state_flags")
    is_submitted = fields.Boolean(compute="_compute_state_flags")
    is_approved = fields.Boolean(compute="_compute_state_flags")
    is_done = fields.Boolean(compute="_compute_state_flags")
    has_receipts = fields.Boolean(compute="_compute_has_receipts")

    line_ids = fields.One2many(
        "internal.request.line", "request_id", string="Request Lines"
    )

    # -----------------------
    # Workflow Actions
    # -----------------------
    def action_cancel(self):
        for rec in self:
            if rec.purchase_order_id:
                po = rec.purchase_order_id

                # ❌ Kalau sudah ada receipt done → blok
                done_pickings = po.picking_ids.filtered(lambda p: p.state == "done")
            if done_pickings:
                raise UserError(
                    "Tidak bisa cancel IR karena sudah ada Receipt yang tervalidasi. "
                    "Silakan lakukan Return terlebih dahulu."
                )

            # ❌ Kalau PO sudah confirm → cancel PO dulu
            if po.state in ("purchase", "done"):
                po.button_cancel()

            # Kalau masih RFQ → langsung cancel
            elif po.state in ("draft", "sent"):
                po.button_cancel()

        rec.state = "cancelled"

    def _compute_receipt_count(self):
        for rec in self:
            pickings = self.env["stock.picking"].search(
                [
                    ("purchase_id.internal_request_id", "=", rec.id),
                    ("picking_type_id.code", "=", "incoming"),
                ]
            )
            rec.receipt_count = len(pickings)

    def action_view_receipts(self):
        self.ensure_one()

        return {
            "name": "Receipts",
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "view_mode": "tree,form",
            "domain": [
                ("purchase_id.internal_request_id", "=", self.id),
                ("picking_type_id.code", "=", "incoming"),
            ],
            "context": {"create": False},
        }

    def action_submit(self):
        for rec in self:
            if not rec.vendor_id:
                raise UserError("Vendor wajib diisi sebelum submit.")
            rec.state = "submitted"

    def action_approve_lvl1(self):
        for rec in self:
            rec.write(
                {
                    "state": "approved_lvl1",
                    "approver_lvl1_id": self.env.user.id,
                }
            )

    def action_approve_lvl2(self):
        for rec in self:
            rec.write(
                {
                    "state": "approved",
                    "approver_lvl2_id": self.env.user.id,
                }
            )

    def action_reject(self):
        for rec in self:
            rec.state = "rejected"

    def action_done(self):
        self.state = "done"

    def action_create_po(self):
        for rec in self:
            if rec.purchase_order_id:
                raise UserError("Purchase Order already created.")

            if not rec.line_ids:
                raise UserError("No request lines.")

            if not rec.vendor_id:
                raise UserError("Please set a vendor.")

            po_vals = {
                "partner_id": rec.vendor_id.id,
                "origin": rec.name,
                "internal_request_id": rec.id,
                "order_line": [],  # ← WAJIB
            }

            for line in rec.line_ids:
                po_vals["order_line"].append(
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "product_qty": line.quantity,
                            "price_unit": line.product_id.standard_price or 0.0,
                            "name": line.product_id.display_name,
                            "product_uom": line.product_id.uom_po_id.id,
                            "date_planned": fields.Date.today(),
                        },
                    )
                )

            po = self.env["purchase.order"].create(po_vals)
            rec.purchase_order_id = po.id

    def _compute_has_receipts(self):
        for rec in self:
            rec.has_receipts = rec.receipt_count > 0

    @api.depends("state")
    def _compute_state_flags(self):
        for rec in self:
            rec.is_draft = rec.state == "draft"
            rec.is_submitted = rec.state == "submitted"
            rec.is_approved = rec.state == "approved"
            rec.is_done = rec.state == "done"

    @api.depends(
        "line_ids.quantity",
        "purchase_order_id.picking_ids.state",
        "purchase_order_id.picking_ids.move_line_ids.quantity",
    )
    def _compute_fully_received(self):
        for rec in self:
            if not rec.purchase_order_id:
                rec.fully_received = False
                continue

            # total requested per product
            requested = {}
            for line in rec.line_ids:
                requested.setdefault(line.product_id.id, 0.0)
                requested[line.product_id.id] += line.quantity

            # total received per product
            received = {}
            pickings = rec.purchase_order_id.picking_ids.filtered(
                lambda p: p.state == "done" and p.picking_type_id.code == "incoming"
            )

            for picking in pickings:
                for ml in picking.move_line_ids:
                    pid = ml.product_id.id
                    received.setdefault(pid, 0.0)
                    received[pid] += ml.quantity

            rec.fully_received = all(
                received.get(pid, 0.0) >= qty for pid, qty in requested.items()
            )

    # -----------------------
    # Sequence
    # -----------------------

    @api.model
    def create(self, vals):
        if vals.get("name", "New") == "New":
            vals["name"] = (
                self.env["ir.sequence"].next_by_code("internal.request") or "New"
            )
        return super().create(vals)


class InternalRequestLine(models.Model):
    _name = "internal.request.line"
    _description = "Internal Request Line"

    request_id = fields.Many2one("internal.request", required=True, ondelete="cascade")

    product_id = fields.Many2one("product.product", required=True)

    quantity = fields.Float(default=1.0)


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    internal_request_id = fields.Many2one("internal.request", string="Internal Request")


class StockPicking(models.Model):
    _inherit = "stock.picking"

    internal_request_id = fields.Many2one(
        "internal.request",
        string="Internal Request",
        ondelete="set null",
    )
