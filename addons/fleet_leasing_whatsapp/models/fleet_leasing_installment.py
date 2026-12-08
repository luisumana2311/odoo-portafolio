import logging

from odoo import _, fields, models
from odoo.tools import format_amount, format_date

from .whatsapp_api import WhatsAppError

_logger = logging.getLogger(__name__)

TEMPLATE_UPCOMING = "recordatorio_pago_leasing"
TEMPLATE_OVERDUE = "cuota_vencida_leasing"


class FleetLeasingInstallment(models.Model):
    _inherit = "fleet.leasing.installment"

    whatsapp_message_ids = fields.One2many(
        "fleet.leasing.whatsapp.message", "installment_id", string="Avisos por WhatsApp",
    )

    def _send_payment_reminder(self):
        # The email reminder (and its bookkeeping) stays exactly as in fleet_leasing; WhatsApp is added.
        result = super()._send_payment_reminder()
        for line in self:
            line._send_whatsapp_reminder()
        return result

    def _whatsapp_template_params(self):
        """Values for {{1}}..{{5}} of the template, in the order they were approved in Meta."""
        self.ensure_one()
        partner = self.partner_id
        return [
            partner.name,
            str(self.sequence),
            self.contract_id.name,
            format_amount(self.env, self.amount, self.currency_id),
            format_date(self.env, self.due_date, lang_code=partner.lang),
        ]

    def _send_whatsapp_reminder(self):
        self.ensure_one()
        api = self.env["fleet.leasing.whatsapp.api"]
        Log = self.env["fleet.leasing.whatsapp.message"].sudo()
        partner = self.partner_id
        template = TEMPLATE_OVERDUE if self.is_overdue else TEMPLATE_UPCOMING
        log_vals = {"installment_id": self.id, "partner_id": partner.id, "template_name": template}

        if not partner.whatsapp_opt_in:
            Log.create({**log_vals, "state": "skipped", "note": _("El cliente no aceptó avisos por WhatsApp.")})
            return False
        phone = api._normalize_phone(partner.phone, api._config()["default_country"])
        if not phone:
            Log.create({**log_vals, "state": "skipped", "phone": partner.phone,
                        "note": _("El cliente no tiene un número válido.")})
            return False

        try:
            wamid = api._send_template(phone, template, self._whatsapp_template_params())
        except WhatsAppError as exc:
            # A WhatsApp failure must not cancel the email or stop the rest of the daily job.
            _logger.warning("WhatsApp to %s failed (installment %s): %s", phone, self.display_name, exc)
            Log.create({**log_vals, "state": "failed", "phone": phone, "error_code": exc.code or 0, "note": str(exc)[:250]})
            self.contract_id.message_post(body=_(
                "No se pudo enviar el aviso por WhatsApp de la cuota %(number)s: %(error)s",
                number=self.sequence, error=str(exc),
            ))
            return False

        Log.create({**log_vals, "state": "sent", "phone": phone, "wamid": wamid})
        self.contract_id.message_post(body=_(
            "Aviso por WhatsApp enviado a +%(phone)s (cuota %(number)s, plantilla %(template)s).",
            phone=phone, number=self.sequence, template=template,
        ))
        return True
