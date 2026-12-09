from odoo import _, api, fields, models
from odoo.exceptions import UserError


class UserOnboardingWizard(models.TransientModel):
    _name = "user.onboarding.wizard"
    _description = "Alta de usuario"

    name = fields.Char(string="Nombre", required=True)
    login = fields.Char(string="Correo", required=True)
    role_id = fields.Many2one("user.role.template", string="Rol", required=True)
    company_id = fields.Many2one("res.company", string="Compañía", required=True, default=lambda self: self.env.company)
    send_invitation = fields.Boolean(string="Enviar invitación por correo", default=True)

    @api.onchange("login")
    def _onchange_login(self):
        if self.login:
            self.login = self.login.strip().lower()

    def action_create_user(self):
        self.ensure_one()
        login = self.login.strip().lower()
        if self.env["res.users"].with_context(active_test=False).search_count([("login", "=", login)]):
            raise UserError(_("Ya existe un usuario con el correo %s.", login))
        groups = self.env.ref("base.group_user") | self.role_id.group_ids
        user = self.env["res.users"].with_context(no_reset_password=True).create({
            "name": self.name,
            "login": login,
            "email": login,
            "company_id": self.company_id.id,
            "company_ids": [(6, 0, self.company_id.ids)],
            "group_ids": [(6, 0, groups.ids)],
        })
        user.partner_id.message_post(body=_(
            "Alta como %(role)s por %(by)s.", role=self.role_id.name, by=self.env.user.name,
        ))
        if self.send_invitation:
            # Correo con el enlace para que la persona elija su contraseña (no se la elegimos nosotros).
            user.action_reset_password()
        return {
            "type": "ir.actions.act_window",
            "res_model": "res.users",
            "res_id": user.id,
            "view_mode": "form",
        }
