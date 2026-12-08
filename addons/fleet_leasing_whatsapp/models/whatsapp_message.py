from odoo import fields, models


class FleetLeasingWhatsAppMessage(models.Model):
    """Log of every attempt to notify by WhatsApp: what was sent, to whom, and why it failed or was skipped."""

    _name = "fleet.leasing.whatsapp.message"
    _description = "Aviso de leasing por WhatsApp"
    _order = "create_date desc, id desc"

    installment_id = fields.Many2one("fleet.leasing.installment", string="Cuota", ondelete="cascade", index=True)
    contract_id = fields.Many2one(related="installment_id.contract_id", store=True, string="Contrato")
    partner_id = fields.Many2one("res.partner", string="Cliente")
    company_id = fields.Many2one(related="installment_id.company_id", store=True)
    phone = fields.Char(string="Número")
    template_name = fields.Char(string="Plantilla")
    state = fields.Selection(
        [("sent", "Enviado"), ("failed", "Falló"), ("skipped", "Omitido")],
        string="Estado", required=True,
    )
    wamid = fields.Char(string="ID de WhatsApp", readonly=True, help="Identificador del mensaje que devuelve Meta.")
    error_code = fields.Integer(string="Código de error")
    note = fields.Char(string="Detalle")
