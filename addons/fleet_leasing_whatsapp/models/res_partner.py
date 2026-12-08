from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    whatsapp_opt_in = fields.Boolean(
        string="Acepta WhatsApp",
        tracking=True,
        help="El cliente autorizó recibir avisos por WhatsApp. Meta exige este consentimiento "
             "para enviar mensajes iniciados por la empresa.",
    )
