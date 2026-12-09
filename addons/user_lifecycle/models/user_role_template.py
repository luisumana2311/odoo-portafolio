from odoo import fields, models


class UserRoleTemplate(models.Model):
    _name = "user.role.template"
    _description = "Plantilla de rol"
    _order = "sequence, name"

    name = fields.Char(string="Rol", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    description = fields.Text(string="Qué puede hacer")
    group_ids = fields.Many2many("res.groups", string="Grupos", required=True)
