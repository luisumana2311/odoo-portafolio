from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError

SOON_DAYS = 15
SOON_KM = 1000


class FleetVehicle(models.Model):
    _inherit = "fleet.vehicle"

    repair_ids = fields.One2many("repair.order", "vehicle_id", string="Órdenes de taller")
    repair_count = fields.Integer(compute="_compute_repair_count")

    # Plan de mantenimiento preventivo: lo que llegue primero, kilómetros o meses.
    maintenance_interval_km = fields.Integer(string="Cada (km)", default=10000)
    maintenance_interval_months = fields.Integer(string="Cada (meses)", default=6)
    last_maintenance_date = fields.Date(string="Último mantenimiento", tracking=True)
    last_maintenance_odometer = fields.Float(string="Kilometraje en el último mantenimiento")
    next_maintenance_date = fields.Date(
        string="Próximo mantenimiento", compute="_compute_next_maintenance", store=True,
    )
    next_maintenance_odometer = fields.Float(
        string="Próximo mantenimiento (km)", compute="_compute_next_maintenance", store=True,
    )
    maintenance_state = fields.Selection(
        [("ok", "Al día"), ("soon", "Próximo"), ("due", "Vencido")],
        string="Mantenimiento", compute="_compute_maintenance_state", search="_search_maintenance_state",
    )
    maintenance_alert_for = fields.Date(
        readonly=True, copy=False,
        help="Fecha de mantenimiento ya avisada: evita repetir el aviso en el mismo ciclo.",
    )

    @api.depends("last_maintenance_date", "last_maintenance_odometer", "acquisition_date",
                 "maintenance_interval_km", "maintenance_interval_months")
    def _compute_next_maintenance(self):
        for vehicle in self:
            start = vehicle.last_maintenance_date or vehicle.acquisition_date
            vehicle.next_maintenance_date = (
                start + relativedelta(months=vehicle.maintenance_interval_months)
                if start and vehicle.maintenance_interval_months else False
            )
            vehicle.next_maintenance_odometer = (
                vehicle.last_maintenance_odometer + vehicle.maintenance_interval_km
                if vehicle.maintenance_interval_km else 0
            )

    @api.depends("next_maintenance_date", "next_maintenance_odometer", "odometer")
    def _compute_maintenance_state(self):
        today = fields.Date.context_today(self)
        for vehicle in self:
            date, km = vehicle.next_maintenance_date, vehicle.next_maintenance_odometer
            if (date and date <= today) or (km and vehicle.odometer >= km):
                vehicle.maintenance_state = "due"
            elif (date and date <= today + relativedelta(days=SOON_DAYS)) or (km and vehicle.odometer >= km - SOON_KM):
                vehicle.maintenance_state = "soon"
            else:
                vehicle.maintenance_state = "ok"

    def _search_maintenance_state(self, operator, value):
        if operator not in ("=", "!=", "in", "not in"):
            raise UserError(_("Operación no soportada."))
        values = {value} if isinstance(value, str) else set(value)
        vehicles = self.search([]).filtered(lambda v: v.maintenance_state in values)
        positive = operator in ("=", "in")
        return [("id", "in" if positive else "not in", vehicles.ids)]

    def _compute_repair_count(self):
        counts = dict(self.env["repair.order"]._read_group(
            [("vehicle_id", "in", self.ids)], ["vehicle_id"], ["__count"],
        ))
        for vehicle in self:
            vehicle.repair_count = counts.get(vehicle, 0)

    def action_view_repairs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Taller: %s", self.display_name),
            "res_model": "repair.order",
            "view_mode": "list,form",
            "domain": [("vehicle_id", "=", self.id)],
            "context": {"default_vehicle_id": self.id},
        }

    def _maintenance_contact(self):
        """Quién recibe el aviso: el cliente de leasing si el vehículo está en un contrato vigente,
        si no el conductor."""
        self.ensure_one()
        contract = self.env["fleet.leasing.contract"].search(
            [("vehicle_id", "=", self.id), ("state", "=", "active")], limit=1,
        )
        return contract.partner_id or self.driver_id

    @api.model
    def _cron_maintenance_alerts(self):
        """Acción planificada diaria: avisa los mantenimientos próximos o vencidos, una vez por ciclo."""
        todo = self.env.ref("mail.mail_activity_data_todo")
        for vehicle in self.search([("maintenance_state", "in", ["soon", "due"])]):
            if vehicle.maintenance_alert_for == vehicle.next_maintenance_date:
                continue
            reason = _("vence el %(date)s o a los %(km)s km (lleva %(odometer)s km)",
                       date=vehicle.next_maintenance_date or "-",
                       km=f"{vehicle.next_maintenance_odometer:,.0f}",
                       odometer=f"{vehicle.odometer:,.0f}")
            if vehicle.manager_id and not vehicle.activity_ids.filtered(lambda a: a.activity_type_id == todo):
                vehicle.activity_schedule(
                    "mail.mail_activity_data_todo",
                    date_deadline=fields.Date.context_today(self),
                    summary=_("Agendar mantenimiento preventivo"),
                    note=_("Mantenimiento de %(vehicle)s: %(reason)s.", vehicle=vehicle.display_name, reason=reason),
                    user_id=vehicle.manager_id.id,
                )
            contact = vehicle._maintenance_contact()
            if contact.email:
                vehicle.message_post(
                    subject=_("Su vehículo %s necesita mantenimiento", vehicle.license_plate or vehicle.display_name),
                    body=Markup(_(
                        "<p>Hola %(name)s,</p><p>El mantenimiento preventivo de su vehículo "
                        "<b>%(vehicle)s</b> %(reason)s. Responda este correo o llámenos para agendar "
                        "una cita en el taller.</p>",
                        name=contact.name, vehicle=vehicle.display_name, reason=reason,
                    )),
                    partner_ids=contact.ids,
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                    email_layout_xmlid="mail.mail_notification_light",
                )
            vehicle.maintenance_alert_for = vehicle.next_maintenance_date
        return True
