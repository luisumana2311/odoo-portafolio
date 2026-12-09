from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestFleetWorkshop(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.manager = cls.env.ref("base.user_admin")
        cls.driver = cls.env["res.partner"].create({"name": "Conductor Taller", "email": "conductor@example.com"})
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Marca Taller"})
        model = cls.env["fleet.vehicle.model"].create({"name": "Modelo Taller", "brand_id": brand.id})
        cls.vehicle = cls.env["fleet.vehicle"].create({
            "model_id": model.id, "license_plate": "TLL-001", "driver_id": cls.driver.id,
            "manager_id": cls.manager.id, "acquisition_date": cls.today - relativedelta(months=3),
            "maintenance_interval_km": 10000, "maintenance_interval_months": 6,
        })
        cls.part = cls.env["product.product"].create({
            "name": "Filtro test", "type": "consu", "is_storable": True, "standard_price": 10,
        })
        cls.stock = cls.env.ref("stock.stock_location_stock")
        cls.env["stock.quant"]._update_available_quantity(cls.part, cls.stock, 5)

    def _odometer(self, value):
        self.env["fleet.vehicle.odometer"].create({"vehicle_id": self.vehicle.id, "value": value, "date": self.today})
        # Fleet's `odometer` is computed without @api.depends, so it isn't refreshed within the
        # same transaction. In real use every request starts with a fresh cache.
        self.vehicle.invalidate_recordset()

    def _repair(self, maintenance=True, qty=2, odometer=9800):
        repair = self.env["repair.order"].create({
            "vehicle_id": self.vehicle.id,
            "partner_id": self.driver.id,
            "odometer": odometer,
            "is_maintenance": maintenance,
            "move_ids": [(0, 0, {"repair_line_type": "add", "product_id": self.part.id, "product_uom_qty": qty})],
        })
        repair.action_repair_start()
        repair.action_repair_end()
        return repair

    def test_next_maintenance_by_date_and_km(self):
        self.assertEqual(self.vehicle.next_maintenance_date, self.today + relativedelta(months=3))
        self.assertEqual(self.vehicle.next_maintenance_odometer, 10000)
        self.assertEqual(self.vehicle.maintenance_state, "ok")

    def test_state_by_km(self):
        self._odometer(9200)
        self.assertEqual(self.vehicle.maintenance_state, "soon")
        self._odometer(10050)
        self.assertEqual(self.vehicle.maintenance_state, "due")
        self.assertIn(self.vehicle, self.env["fleet.vehicle"].search([("maintenance_state", "=", "due")]))

    def test_state_by_date(self):
        self.vehicle.acquisition_date = self.today - relativedelta(months=6, days=1)
        self.assertEqual(self.vehicle.maintenance_state, "due")

    def test_maintenance_repair_resets_plan_and_logs_cost(self):
        self._odometer(10050)
        repair = self._repair(maintenance=True, qty=2, odometer=10050)
        self.assertEqual(repair.state, "done")
        self.assertEqual(self.vehicle.last_maintenance_date, self.today)
        self.assertEqual(self.vehicle.next_maintenance_odometer, 20050)
        self.assertEqual(self.vehicle.maintenance_state, "ok")
        service = repair.fleet_service_id
        self.assertEqual(service.vehicle_id, self.vehicle)
        self.assertEqual(service.amount, 20)                # 2 filtros x 10
        self.assertEqual(service.service_type_id, self.env.ref("fleet_workshop.service_type_maintenance"))
        self.assertEqual(self.vehicle.repair_count, 1)

    def test_parts_leave_inventory(self):
        self._repair(qty=2)
        available = self.env["stock.quant"]._get_available_quantity(self.part, self.stock)
        self.assertEqual(available, 3)

    def test_plain_repair_keeps_plan(self):
        repair = self._repair(maintenance=False)
        self.assertFalse(self.vehicle.last_maintenance_date)
        self.assertEqual(repair.fleet_service_id.service_type_id, self.env.ref("fleet_workshop.service_type_repair"))

    def test_alert_once_per_cycle_to_driver_and_manager(self):
        self._odometer(10050)
        Vehicle = self.env["fleet.vehicle"]
        Vehicle._cron_maintenance_alerts()
        activities = self.vehicle.activity_ids
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities.user_id, self.manager)
        mail = self.vehicle.message_ids[0]
        self.assertIn(self.driver, mail.partner_ids)
        self.assertIn("mantenimiento", mail.subject.lower())
        Vehicle._cron_maintenance_alerts()
        self.assertEqual(len(self.vehicle.activity_ids), 1)
        sent = self.vehicle.message_ids.filtered(lambda m: m.subject and "mantenimiento" in m.subject.lower())
        self.assertEqual(len(sent), 1)

    def test_alert_goes_to_leasing_customer(self):
        customer = self.env["res.partner"].create({"name": "Cliente Leasing Taller", "email": "cliente@example.com"})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": customer.id, "vehicle_id": self.vehicle.id, "start_date": self.today,
            "term_months": 12, "vehicle_price": 12000, "annual_rate": 0,
        })
        contract.action_activate()
        self._odometer(10050)
        self.env["fleet.vehicle"]._cron_maintenance_alerts()
        sent = self.vehicle.message_ids.filtered(lambda m: m.subject and "mantenimiento" in m.subject.lower())
        self.assertEqual(sent.partner_ids, customer)
