from odoo import _, api, fields, models


class RepairOrder(models.Model):
    _inherit = "repair.order"

    vehicle_id = fields.Many2one("fleet.vehicle", string="Vehículo", index="btree_not_null", tracking=True)
    license_plate = fields.Char(related="vehicle_id.license_plate", string="Placa")
    odometer = fields.Float(string="Kilometraje de ingreso")
    is_maintenance = fields.Boolean(
        string="Mantenimiento preventivo",
        help="Al terminar la orden se reinicia el plan de mantenimiento del vehículo.",
    )
    fleet_service_id = fields.Many2one("fleet.vehicle.log.services", string="Servicio en Flota", readonly=True, copy=False)

    @api.onchange("vehicle_id")
    def _onchange_vehicle_id(self):
        if self.vehicle_id:
            self.partner_id = self.vehicle_id._maintenance_contact() or self.partner_id
            self.odometer = self.vehicle_id.odometer

    def _parts_cost(self):
        self.ensure_one()
        parts = self.move_ids.filtered(lambda m: m.repair_line_type == "add" and m.state == "done")
        return sum(move.product_id.standard_price * move.quantity for move in parts)

    def action_repair_done(self):
        res = super().action_repair_done()
        for repair in self.filtered(lambda r: r.vehicle_id and r.state == "done" and not r.fleet_service_id):
            service_type = self.env.ref(
                "fleet_workshop.service_type_maintenance" if repair.is_maintenance
                else "fleet_workshop.service_type_repair"
            )
            service = self.env["fleet.vehicle.log.services"].create({
                "vehicle_id": repair.vehicle_id.id,
                "service_type_id": service_type.id,
                "description": _("Taller %s", repair.name),
                "amount": repair._parts_cost(),
                "date": fields.Date.context_today(repair),
                "odometer": repair.odometer or repair.vehicle_id.odometer,
                "state": "done",
            })
            repair.fleet_service_id = service
            if repair.is_maintenance:
                repair.vehicle_id.write({
                    "last_maintenance_date": fields.Date.context_today(repair),
                    "last_maintenance_odometer": repair.odometer or repair.vehicle_id.odometer,
                })
        return res
