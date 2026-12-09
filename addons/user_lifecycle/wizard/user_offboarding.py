from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class UserOffboardingWizard(models.TransientModel):
    _name = "user.offboarding.wizard"
    _description = "Baja de usuario"

    user_id = fields.Many2one(
        "res.users", string="Usuario que se va", required=True,
        default=lambda self: self.env.context.get("active_id"),
        domain=[("share", "=", False)],
    )
    successor_id = fields.Many2one(
        "res.users", string="Reemplazo", required=True, domain=[("share", "=", False)],
        help="Recibe sus leads abiertos, tareas pendientes y contratos de leasing.",
    )
    reason = fields.Char(string="Motivo")
    open_lead_count = fields.Integer(compute="_compute_workload")
    activity_count = fields.Integer(compute="_compute_workload")
    contract_count = fields.Integer(compute="_compute_workload")
    apikey_count = fields.Integer(compute="_compute_workload")

    def _open_leads(self, user):
        return self.env["crm.lead"].sudo().search([("user_id", "=", user.id), ("won_status", "=", "pending")])

    def _activities(self, user):
        return self.env["mail.activity"].sudo().search([("user_id", "=", user.id)])

    def _contracts(self, user):
        return self.env["fleet.leasing.contract"].sudo().search(
            [("user_id", "=", user.id), ("state", "in", ["draft", "active"])],
        )

    def _apikeys(self, user):
        return self.env["res.users.apikeys"].sudo().search([("user_id", "=", user.id)])

    @api.depends("user_id")
    def _compute_workload(self):
        for wizard in self:
            user = wizard.user_id
            wizard.open_lead_count = len(wizard._open_leads(user)) if user else 0
            wizard.activity_count = len(wizard._activities(user)) if user else 0
            wizard.contract_count = len(wizard._contracts(user)) if user else 0
            wizard.apikey_count = len(wizard._apikeys(user)) if user else 0

    def action_offboard(self):
        self.ensure_one()
        user, successor = self.user_id, self.successor_id
        if user == self.env.user:
            raise UserError(_("No puedes darte de baja a ti mismo."))
        if user == successor:
            raise UserError(_("El reemplazo debe ser otra persona."))
        if user._is_superuser() or user == self.env.ref("base.user_admin"):
            raise UserError(_("El administrador principal no se da de baja desde aquí."))

        leads = self._open_leads(user)
        activities = self._activities(user)
        contracts = self._contracts(user)
        apikeys = self._apikeys(user)

        leads.write({"user_id": successor.id})
        activities.write({"user_id": successor.id})
        contracts.write({"user_id": successor.id})
        apikeys._remove()               # integraciones con su llave dejan de funcionar al instante
        # Archivar cambia el token de sesión (incluye `active`): sus sesiones abiertas se cierran.
        user.sudo().write({"active": False})

        summary = Markup(_(
            "<p><b>Baja</b> por %(by)s%(reason)s.</p><ul>"
            "<li>%(leads)s lead(s) abiertos, %(acts)s tarea(s) y %(contracts)s contrato(s) pasan a %(succ)s.</li>"
            "<li>%(keys)s API key(s) revocadas.</li>"
            "<li>Usuario archivado: no puede entrar y sus sesiones abiertas quedaron cerradas.</li></ul>",
            by=self.env.user.name, reason=f": {self.reason}" if self.reason else "",
            leads=len(leads), acts=len(activities), contracts=len(contracts),
            succ=successor.name, keys=len(apikeys),
        ))
        user.partner_id.sudo().message_post(body=summary)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Baja completada"),
                "message": _("%s fue dado de baja. El detalle quedó en su ficha de contacto.", user.name),
                "type": "success",
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
