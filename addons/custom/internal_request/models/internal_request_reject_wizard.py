from odoo import models, fields
from odoo.exceptions import UserError

class InternalRequestRejectWizard(models.TransientModel):
    _name = "internal.request.reject.wizard"
    _description = "Reject Internal Request"

    request_id = fields.Many2one("internal.request", required=True)
    reason = fields.Text(string="Reject Reason", required=True)

    def action_confirm(self):
        self.ensure_one()
        if not self.reason:
            raise UserError("Reject reason is required.")

        self.request_id.write({
            "state": "rejected",
            "reject_reason": self.reason,
        })

        # Create activity for requester
        self.request_id.activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=self.request_id.requester_id.id,
            summary="Internal Request Rejected",
            note=self.reason,
        )
