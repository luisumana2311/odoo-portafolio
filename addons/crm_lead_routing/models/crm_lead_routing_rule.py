from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class CrmLeadRoutingRule(models.Model):
    _name = "crm.lead.routing.rule"
    _description = "Regla de asignación de leads"
    _order = "sequence, id"

    name = fields.Char(string="Regla", required=True)
    sequence = fields.Integer(default=10, help="Se aplica la primera regla que coincida.")
    active = fields.Boolean(default=True)
    brand_ids = fields.Many2many(
        "fleet.vehicle.model.brand", string="Marcas",
        help="Vacío: cualquier marca, también los leads sin marca.",
    )
    branch_ids = fields.Many2many(
        "crm.team", "crm_lead_routing_rule_branch_rel", "rule_id", "team_id", string="Sucursales de origen",
        help="Sucursal que eligió el cliente. Vacío: cualquiera, también si no eligió.",
    )
    team_id = fields.Many2one("crm.team", string="Equipo que atiende", required=True)
    user_ids = fields.Many2many(
        "res.users", string="Vendedores", required=True, domain=[("share", "=", False)],
        help="El lead va al que tenga menos oportunidades abiertas.",
    )
    company_id = fields.Many2one(related="team_id.company_id", store=True)
    lead_count = fields.Integer(string="Leads asignados", compute="_compute_lead_count")

    @api.constrains("user_ids")
    def _check_users(self):
        for rule in self:
            if not rule.user_ids:
                raise ValidationError(_("La regla %s necesita al menos un vendedor.", rule.name))

    def _compute_lead_count(self):
        counts = dict(self.env["crm.lead"]._read_group(
            [("routing_rule_id", "in", self.ids)], ["routing_rule_id"], ["__count"],
        ))
        for rule in self:
            rule.lead_count = counts.get(rule, 0)

    def _matches(self, lead):
        self.ensure_one()
        brand_ok = not self.brand_ids or lead.vehicle_brand_id in self.brand_ids
        branch_ok = not self.branch_ids or lead.team_id in self.branch_ids
        return brand_ok and branch_ok

    def _pick_user(self):
        """Vendedor de la regla con menos oportunidades abiertas; si empatan, el de menor id."""
        self.ensure_one()
        open_counts = dict(self.env["crm.lead"].sudo()._read_group(
            [("user_id", "in", self.user_ids.ids), ("won_status", "=", "pending")],
            ["user_id"], ["__count"],
        ))
        return min(self.user_ids, key=lambda user: (open_counts.get(user, 0), user.id))

    def action_view_leads(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Leads de %s", self.name),
            "res_model": "crm.lead",
            "view_mode": "list,form",
            "domain": [("routing_rule_id", "=", self.id)],
        }
