from dateutil.relativedelta import relativedelta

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
    days_overdue = fields.Integer(string="Días de atraso", compute="_compute_is_overdue")
    last_reminder_date = fields.Date(string="Último recordatorio", readonly=True, copy=False)
    reminder_count = fields.Integer(string="Recordatorios enviados", readonly=True, copy=False)

    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for line in self:
            line.is_overdue = line.state == "pending" and line.due_date < today
            line.days_overdue = (today - line.due_date).days if line.is_overdue else 0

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

    # ------------------------------------------------------------------
    # Recordatorios de pago
    # ------------------------------------------------------------------
    @api.model
    def _reminder_settings(self):
        """Días de anticipación y cada cuántos días se repite el aviso de una cuota vencida.

        Se ajustan sin tocar código en Ajustes > Técnico > Parámetros del sistema.
        """
        params = self.env["ir.config_parameter"].sudo()
        days_before = int(params.get_param("fleet_leasing.reminder_days_before", 3))
        overdue_interval = int(params.get_param("fleet_leasing.overdue_reminder_interval", 7))
        return days_before, overdue_interval

    @api.model
    def _get_installments_to_remind(self):
        """Cuotas pendientes de contratos vigentes que necesitan aviso hoy:

        - por vencer: vencen exactamente dentro de `days_before` días y aún no se avisaron;
        - vencidas: nunca se avisó desde que vencieron, o el último aviso tiene
          `overdue_interval` días o más.
        """
        today = fields.Date.context_today(self)
        days_before, overdue_interval = self._reminder_settings()
        base = [("state", "=", "pending"), ("contract_id.state", "=", "active")]
        upcoming = self.search(base + [
            ("due_date", "=", today + relativedelta(days=days_before)),
            ("last_reminder_date", "=", False),
        ])
        overdue = self.search(base + [("due_date", "<", today)]).filtered(
            lambda line: not line.last_reminder_date
            or line.last_reminder_date < line.due_date          # el aviso fue el de "por vencer"
            or (today - line.last_reminder_date).days >= overdue_interval
        )
        return upcoming | overdue

    def _send_payment_reminder(self):
        """Envía el aviso por correo al cliente y lo deja en el historial del contrato."""
        template = self.env.ref("fleet_leasing.mail_template_payment_reminder")
        today = fields.Date.context_today(self)
        for line in self:
            contract = line.contract_id
            partner = line.partner_id
            if partner.email:
                subject = template._render_field("subject", line.ids)[line.id]
                body = template._render_field("body_html", line.ids)[line.id]
                contract.message_post(
                    body=body,
                    subject=subject,
                    partner_ids=partner.ids,
                    author_id=contract.company_id.partner_id.id,
                    email_from=contract.company_id.email_formatted or None,
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                    email_layout_xmlid="mail.mail_notification_light",
                )
            else:
                contract.message_post(body=_(
                    "No se envió el recordatorio de la cuota %(number)s: el cliente %(partner)s no tiene correo.",
                    number=line.sequence, partner=partner.display_name,
                ))
            line.write({"last_reminder_date": today, "reminder_count": line.reminder_count + 1})

    @api.model
    def _cron_send_payment_reminders(self):
        """Acción planificada diaria: avisa cuotas por vencer y vencidas, y pide seguimiento de las vencidas."""
        to_remind = self._get_installments_to_remind()
        to_remind._send_payment_reminder()
        to_remind.filtered("is_overdue").contract_id._schedule_collection_activity()
        return True

    def action_send_reminder(self):
        """Botón de la vista de cobros: avisar ya, sin esperar a la acción planificada."""
        pending = self.filtered(lambda line: line.state == "pending" and line.contract_id.state == "active")
        if not pending:
            raise UserError(_("Selecciona cuotas pendientes de contratos vigentes."))
        pending._send_payment_reminder()
        return True
