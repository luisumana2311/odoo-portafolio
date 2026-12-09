from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount


class FleetLeasingContract(models.Model):
    _name = "fleet.leasing.contract"
    _description = "Contrato de leasing de vehículo"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_date desc, id desc"
    # Cobros solo lee contratos, pero debe poder dejar recordatorios en el historial.
    _mail_post_access = "read"

    name = fields.Char(
        string="Referencia", required=True, copy=False, readonly=True, default=lambda self: _("Nuevo"),
    )
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("active", "Vigente"),
            ("closed", "Finalizado"),
            ("cancelled", "Cancelado"),
        ],
        string="Estado", default="draft", required=True, copy=False, tracking=True,
    )
    partner_id = fields.Many2one("res.partner", string="Cliente", required=True, tracking=True)
    user_id = fields.Many2one(
        "res.users", string="Responsable", default=lambda self: self.env.user, tracking=True,
        help="Recibe las tareas de seguimiento cuando hay cuotas vencidas.",
    )
    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehículo", required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", string="Compañía", required=True, default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(related="company_id.currency_id", string="Moneda")

    # Condiciones financieras
    start_date = fields.Date(string="Fecha de inicio", required=True, default=fields.Date.context_today)
    term_months = fields.Integer(string="Plazo (meses)", required=True, default=36, tracking=True)
    vehicle_price = fields.Monetary(string="Precio del vehículo", required=True, tracking=True)
    down_payment = fields.Monetary(string="Prima")
    residual_value = fields.Monetary(
        string="Valor residual", help="Monto de la opción de compra al final del contrato.",
    )
    annual_rate = fields.Float(string="Tasa anual (%)", digits=(5, 2), default=12.0, tracking=True)

    # Calculados
    financed_amount = fields.Monetary(string="Monto financiado", compute="_compute_financed_amount", store=True)
    monthly_payment = fields.Monetary(string="Cuota mensual", compute="_compute_monthly_payment", store=True)
    end_date = fields.Date(string="Fecha de fin", compute="_compute_end_date", store=True)
    total_payable = fields.Monetary(
        string="Total a pagar", compute="_compute_monthly_payment", store=True,
        help="Prima + cuotas + valor residual.",
    )

    installment_ids = fields.One2many("fleet.leasing.installment", "contract_id", string="Cuotas")
    paid_amount = fields.Monetary(string="Pagado", compute="_compute_balances", store=True)
    balance = fields.Monetary(string="Saldo pendiente", compute="_compute_balances", store=True)
    next_due_date = fields.Date(string="Próximo vencimiento", compute="_compute_balances", store=True)
    overdue_count = fields.Integer(string="Cuotas vencidas", compute="_compute_overdue_count")
    installment_count = fields.Integer(compute="_compute_balances", store=True)

    invoice_count = fields.Integer(string="Facturas", compute="_compute_invoice_count")

    notes = fields.Html(string="Notas")

    _name_uniq = models.Constraint(
        "UNIQUE(name, company_id)", "La referencia del contrato debe ser única por compañía.",
    )
    _term_positive = models.Constraint("CHECK(term_months > 0)", "El plazo debe ser mayor que cero.")

    # ------------------------------------------------------------------
    # Cálculos
    # ------------------------------------------------------------------
    @api.depends("vehicle_price", "down_payment")
    def _compute_financed_amount(self):
        for contract in self:
            contract.financed_amount = contract.vehicle_price - contract.down_payment

    @api.depends("financed_amount", "residual_value", "annual_rate", "term_months", "down_payment")
    def _compute_monthly_payment(self):
        for contract in self:
            contract.monthly_payment = self._annuity_payment(
                contract.financed_amount, contract.residual_value, contract.annual_rate, contract.term_months,
            )
            contract.total_payable = (
                contract.down_payment + contract.monthly_payment * contract.term_months + contract.residual_value
            )

    @staticmethod
    def _annuity_payment(principal, residual, annual_rate, months):
        """Cuota fija mensual (sistema francés) con valor residual (balloon) al final.

        Se paga en `months` cuotas el valor presente de lo financiado menos el valor
        presente del residual:  C = (P - R / (1+i)^n) * i / (1 - (1+i)^-n),  i = tasa mensual.
        """
        if months <= 0 or principal <= 0:
            return 0.0
        i = annual_rate / 100.0 / 12.0
        if not i:
            return (principal - residual) / months
        return (principal - residual / (1 + i) ** months) * i / (1 - (1 + i) ** -months)

    @api.depends("start_date", "term_months")
    def _compute_end_date(self):
        for contract in self:
            if contract.start_date and contract.term_months:
                contract.end_date = contract.start_date + relativedelta(months=contract.term_months)
            else:
                contract.end_date = False

    @api.depends("installment_ids.amount", "installment_ids.state", "installment_ids.due_date")
    def _compute_balances(self):
        for contract in self:
            installments = contract.installment_ids
            paid = installments.filtered(lambda line: line.state == "paid")
            pending = installments - paid
            contract.installment_count = len(installments)
            contract.paid_amount = sum(paid.mapped("amount"))
            contract.balance = sum(pending.mapped("amount"))
            contract.next_due_date = min(pending.mapped("due_date"), default=False)

    def _compute_invoice_count(self):
        for contract in self:
            contract.invoice_count = len(contract.installment_ids.invoice_id)

    def action_view_invoices(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Facturas de %s", self.name),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", self.installment_ids.invoice_id.ids)],
            "context": {"create": False},
        }

    def _compute_overdue_count(self):
        # Depende de la fecha de hoy: no se almacena.
        today = fields.Date.context_today(self)
        for contract in self:
            contract.overdue_count = len(contract.installment_ids.filtered(
                lambda line: line.state == "pending" and line.due_date < today
            ))

    # ------------------------------------------------------------------
    # Validaciones
    # ------------------------------------------------------------------
    @api.constrains("vehicle_price", "down_payment", "residual_value", "annual_rate")
    def _check_amounts(self):
        for contract in self:
            if contract.vehicle_price <= 0:
                raise ValidationError(_("El precio del vehículo debe ser mayor que cero."))
            if contract.down_payment < 0 or contract.residual_value < 0 or contract.annual_rate < 0:
                raise ValidationError(_("La prima, el valor residual y la tasa no pueden ser negativos."))
            if contract.down_payment + contract.residual_value >= contract.vehicle_price:
                raise ValidationError(_("La prima más el valor residual debe ser menor que el precio del vehículo."))

    @api.constrains("vehicle_id", "state")
    def _check_one_active_contract_per_vehicle(self):
        for contract in self.filtered(lambda c: c.state == "active"):
            others = self.search_count([
                ("vehicle_id", "=", contract.vehicle_id.id),
                ("state", "=", "active"),
                ("id", "!=", contract.id),
            ])
            if others:
                raise ValidationError(_(
                    "El vehículo %s ya tiene un contrato de leasing vigente.", contract.vehicle_id.display_name,
                ))

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("Nuevo")) == _("Nuevo"):
                vals["name"] = self.env["ir.sequence"].next_by_code("fleet.leasing.contract") or _("Nuevo")
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if any(contract.state != "draft" for contract in self):
            raise UserError(_("Solo se pueden eliminar contratos en borrador."))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def _prepare_installment_vals(self):
        self.ensure_one()
        amount = self.currency_id.round(self.monthly_payment)
        vals = [
            {
                "contract_id": self.id,
                "sequence": number,
                "due_date": self.start_date + relativedelta(months=number),
                "amount": amount,
                "kind": "installment",
            }
            for number in range(1, self.term_months + 1)
        ]
        if self.residual_value:
            vals.append({
                "contract_id": self.id,
                "sequence": self.term_months + 1,
                "due_date": self.end_date,
                "amount": self.residual_value,
                "kind": "residual",
            })
        return vals

    def action_activate(self):
        for contract in self:
            if contract.state != "draft":
                raise UserError(_("Solo se pueden activar contratos en borrador."))
            contract.installment_ids.unlink()
            self.env["fleet.leasing.installment"].create(contract._prepare_installment_vals())
            contract.state = "active"
        return True

    def action_close(self):
        for contract in self:
            if contract.installment_ids.filtered(lambda line: line.state == "pending"):
                raise UserError(_("No se puede finalizar %s: tiene cuotas pendientes.", contract.name))
            contract.state = "closed"
        return True

    def action_cancel(self):
        self.filtered(lambda c: c.state in ("draft", "active")).state = "cancelled"
        return True

    def _schedule_collection_activity(self):
        """Crea una tarea de llamada al responsable si el contrato tiene cuotas vencidas.

        No duplica: si ya hay una tarea de cobro abierta en el contrato, no crea otra.
        """
        call_type = self.env.ref("mail.mail_activity_data_call")
        for contract in self:
            overdue = contract.installment_ids.filtered("is_overdue")
            if not overdue or not contract.user_id:
                continue
            if contract.activity_ids.filtered(lambda act: act.activity_type_id == call_type):
                continue
            contract.activity_schedule(
                "mail.mail_activity_data_call",
                date_deadline=fields.Date.context_today(self),
                summary=_("Cobrar cuotas vencidas"),
                note=_(
                    "%(count)s cuota(s) vencida(s) por %(amount)s. La más antigua tiene %(days)s días de atraso.",
                    count=len(overdue),
                    amount=format_amount(self.env, sum(overdue.mapped("amount")), contract.currency_id),
                    days=max(overdue.mapped("days_overdue")),
                ),
                user_id=contract.user_id.id,
            )

    def action_reset_to_draft(self):
        for contract in self.filtered(lambda c: c.state == "cancelled"):
            contract.installment_ids.unlink()
            contract.state = "draft"
        return True
