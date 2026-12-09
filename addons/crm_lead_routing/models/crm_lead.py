from markupsafe import Markup

from odoo import _, api, fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    vehicle_brand_id = fields.Many2one("fleet.vehicle.model.brand", string="Marca de interés", tracking=True)
    routing_rule_id = fields.Many2one(
        "crm.lead.routing.rule", string="Regla de asignación", readonly=True, copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        leads.filtered(lambda lead: not lead.user_id)._apply_routing_rules()
        return leads

    def _apply_routing_rules(self):
        """Asigna equipo y vendedor según la primera regla que coincida. No toca leads ya asignados."""
        rules = self.env["crm.lead.routing.rule"].sudo().search([])
        for lead in self:
            if lead.user_id:
                continue
            rule = next((r for r in rules if r.company_id in (lead.company_id, self.env["res.company"])
                         and r._matches(lead)), None)
            if not rule:
                continue
            user = rule._pick_user()
            branch = lead.team_id
            lead.sudo().write({"team_id": rule.team_id.id, "user_id": user.id, "routing_rule_id": rule.id})
            lead.sudo().message_post(body=Markup(_(
                "Asignado a <b>%(user)s</b> (%(team)s) por la regla <i>%(rule)s</i>: marca %(brand)s, sucursal %(branch)s.",
                user=user.name, team=rule.team_id.name, rule=rule.name,
                brand=lead.vehicle_brand_id.name or _("sin indicar"),
                branch=branch.name or _("sin indicar"),
            )))
        return True

    def action_apply_routing(self):
        """Botón para asignar leads que entraron antes de crear las reglas."""
        self._apply_routing_rules()
        return True
