from odoo import _, api, fields, models
from odoo.exceptions import UserError


class FleetLeasingInstallment(models.Model):
    _name = "fleet.leasing.installment"
    _description = "Cuota de contrato de leasing"
    _order = "due_date, contract_id, sequence"

    contract_id = fields.Many2one(
        "fleet.leasing.contract", string="Contrato", required=True, ondelete="cascade", index=True,
    )
    sequence = fields.Integer(string="N.º", required=True)
    kind = fields.Selection(
        [("installment", "Cuota"), ("residual", "Valor residual")],
        string="Tipo", default="installment", required=True,
    )
    due_date = fields.Date(string="Vencimiento", required=True)
    amount = fields.Monetary(string="Monto", required=True)
    currency_id = fields.Many2one(related="contract_id.currency_id")
    company_id = fields.Many2one(related="contract_id.company_id", store=True)
    partner_id = fields.Many2one(related="contract_id.partner_id", store=True, string="Cliente")
    vehicle_id = fields.Many2one(related="contract_id.vehicle_id", store=True, string="Vehículo")
    state = fields.Selection(
        [("pending", "Pendiente"), ("paid", "Pagada")], string="Estado", default="pending", required=True,
    )
    payment_date = fields.Date(string="Fecha de pago")
    is_overdue = fields.Boolean(
        string="Vencida", compute="_compute_is_overdue", search="_search_is_overdue",
    )

    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.is_overdue = line.state == "pending" and line.due_date < today

    def _search_is_overdue(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            raise UserError(_("Operación no soportada."))
        today = fields.Date.context_today(self)
        overdue = ["&", ("state", "=", "pending"), ("due_date", "<", today)]
        wants_overdue = (operator == "=") == value
        return overdue if wants_overdue else ["!", *overdue]

    @api.depends("contract_id.name", "sequence")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.contract_id.name} - {line.sequence}"

    def action_register_payment(self):
        if self.filtered(lambda line: line.contract_id.state != "active"):
            raise UserError(_("Solo se registran pagos de contratos vigentes."))
        self.filtered(lambda line: line.state == "pending").write({
            "state": "paid",
            "payment_date": fields.Date.context_today(self),
        })
        return True

    def action_undo_payment(self):
        self.write({"state": "pending", "payment_date": False})
        return True
