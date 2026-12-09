from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    leasing_installment_ids = fields.One2many(
        "fleet.leasing.installment", "invoice_id", string="Cuotas de leasing", readonly=True,
    )
