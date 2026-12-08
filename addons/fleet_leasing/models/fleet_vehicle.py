from odoo import fields, models


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    leasing_contract_ids = fields.One2many("fleet.leasing.contract", "vehicle_id", string="Contratos de leasing")
    leasing_contract_count = fields.Integer(compute="_compute_leasing_contract_count")

    def _compute_leasing_contract_count(self):
        counts = dict(self.env["fleet.leasing.contract"]._read_group(
            [("vehicle_id", "in", self.ids)], ["vehicle_id"], ["__count"],
        ))
        for vehicle in self:
            vehicle.leasing_contract_count = counts.get(vehicle, 0)

    def action_view_leasing_contracts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("fleet_leasing.action_fleet_leasing_contract")
        action["domain"] = [("vehicle_id", "=", self.id)]
        action["context"] = {"default_vehicle_id": self.id}
        return action
