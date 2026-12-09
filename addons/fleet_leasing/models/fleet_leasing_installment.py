from dateutil.relativedelta import relativedelta

from odoo import Command, _, api, fields, models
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
    # Sin factura, el estado lo pone cobros a mano. Con factura, lo manda la contabilidad:
    # la cuota queda pagada cuando la factura se paga, y vuelve a pendiente si se revierte.
    state = fields.Selection(
        [("pending", "Pendiente"), ("paid", "Pagada")], string="Estado", default="pending", required=True,
        compute="_compute_state_from_invoice", store=True, readonly=False,
    )
    payment_date = fields.Date(
        string="Fecha de pago", compute="_compute_state_from_invoice", store=True, readonly=False,
    )
    invoice_id = fields.Many2one(
        "account.move", string="Factura", readonly=True, copy=False, index="btree_not_null",
    )
    invoice_payment_state = fields.Selection(related="invoice_id.payment_state", string="Pago de la factura")
    is_overdue = fields.Boolean(
        string="Vencida", compute="_compute_is_overdue", search="_search_is_overdue",
    )
    days_overdue = fields.Integer(string="Días de atraso", compute="_compute_is_overdue")
    last_reminder_date = fields.Date(string="Último recordatorio", readonly=True, copy=False)
    reminder_count = fields.Integer(string="Recordatorios enviados", readonly=True, copy=False)

    @api.depends("invoice_id.payment_state", "invoice_id.state")
    def _compute_state_from_invoice(self):
        today = fields.Date.context_today(self)
        for line in self:
            invoice = line.invoice_id
            if not invoice:
                # Sin factura se conserva lo que haya puesto cobros.
                line.state = line.state or "pending"
                line.payment_date = line.payment_date
            elif invoice.state == "posted" and invoice.payment_state in ("paid", "in_payment"):
                line.state = "paid"
                line.payment_date = line.payment_date or today
            else:
                line.state = "pending"
                line.payment_date = False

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
        invoiced = self.filtered("invoice_id")
        if invoiced:
            # Una cuota facturada se cobra en contabilidad, para que el pago quede conciliado.
            if invoiced != self:
                raise UserError(_("Selecciona solo cuotas facturadas o solo cuotas sin facturar."))
            return invoiced.invoice_id.filtered(lambda inv: inv.state == "posted").action_register_payment()
        self.filtered(lambda line: line.state == "pending").write({
            "state": "paid",
            "payment_date": fields.Date.context_today(self),
        })
        return True

    def action_undo_payment(self):
        if self.filtered("invoice_id"):
            raise UserError(_("El pago de una cuota facturada se anula en contabilidad, desde su factura."))
        self.write({"state": "pending", "payment_date": False})
        return True

    # ------------------------------------------------------------------
    # Facturación
    # ------------------------------------------------------------------
    def _needs_invoice(self):
        """Pendiente, de un contrato vigente y sin una factura válida (o con una anulada o revertida)."""
        self.ensure_one()
        invoice = self.invoice_id
        return (
            self.state == "pending"
            and self.contract_id.state == "active"
            and (not invoice or invoice.state == "cancel" or invoice.payment_state == "reversed")
        )

    def _prepare_invoice_vals(self):
        self.ensure_one()
        contract = self.contract_id
        product = self.env.ref(
            "fleet_leasing.product_leasing_residual" if self.kind == "residual"
            else "fleet_leasing.product_leasing_installment"
        )
        today = fields.Date.context_today(self)
        if self.kind == "residual":
            label = _("Opción de compra (valor residual) – %(contract)s – %(vehicle)s",
                      contract=contract.name, vehicle=contract.vehicle_id.display_name)
        else:
            label = _("Cuota %(number)s de %(total)s – %(contract)s – %(vehicle)s",
                      number=self.sequence, total=contract.term_months,
                      contract=contract.name, vehicle=contract.vehicle_id.display_name)
        return {
            "move_type": "out_invoice",
            "partner_id": contract.partner_id.id,
            "company_id": contract.company_id.id,
            "invoice_date": min(today, self.due_date),
            # Sin término de pago, el vencimiento de la factura es el de la cuota.
            "invoice_payment_term_id": False,
            "invoice_date_due": self.due_date,
            "invoice_origin": self.display_name,
            "invoice_user_id": contract.user_id.id,
            "invoice_line_ids": [Command.create({
                "product_id": product.id,
                "name": label,
                "quantity": 1,
                "price_unit": self.amount,
                # El monto de la cuota ya es el total que paga el cliente.
                "tax_ids": [Command.clear()],
            })],
        }

    def _create_invoices(self):
        """Crea y publica una factura por cuota. Devuelve las facturas creadas."""
        to_invoice = self.filtered(lambda line: line._needs_invoice())
        invoices = self.env["account.move"]
        for line in to_invoice:
            invoice = self.env["account.move"].with_company(line.company_id).create(line._prepare_invoice_vals())
            invoice.action_post()
            line.invoice_id = invoice
            line.contract_id.message_post(body=_(
                "Cuota %(number)s facturada: %(invoice)s.", number=line.sequence, invoice=invoice._get_html_link(),
            ))
            invoices |= invoice
        return invoices

    def action_create_invoice(self):
        """Botón "Facturar" de la vista de cobros."""
        invoices = self._create_invoices()
        if not invoices:
            raise UserError(_("Las cuotas seleccionadas ya están facturadas, pagadas o no son de contratos vigentes."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Facturas de leasing"),
            "res_model": "account.move",
            "view_mode": "list,form",
            "domain": [("id", "in", invoices.ids)],
        }

    @api.model
    def _cron_create_invoices(self):
        """Acción planificada diaria: factura las cuotas que vencen en los próximos N días."""
        days = int(self.env["ir.config_parameter"].sudo().get_param("fleet_leasing.invoice_days_before", 10))
        limit = fields.Date.context_today(self) + relativedelta(days=days)
        candidates = self.search([
            ("state", "=", "pending"),
            ("contract_id.state", "=", "active"),
            ("due_date", "<=", limit),
        ])
        candidates._create_invoices()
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
