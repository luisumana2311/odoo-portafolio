from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestPaymentReminders(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.env["ir.config_parameter"].sudo().set_param("fleet_leasing.reminder_days_before", 3)
        cls.env["ir.config_parameter"].sudo().set_param("fleet_leasing.overdue_reminder_interval", 7)
        cls.partner = cls.env["res.partner"].create({"name": "Cliente Recordatorio", "email": "cliente@example.com"})
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Marca Test"})
        cls.model = cls.env["fleet.vehicle.model"].create({"name": "Modelo Test", "brand_id": brand.id})
        cls.manager = new_test_user(cls.env, login="resp_leasing", groups="base.group_user,fleet.fleet_group_user")

    def _active_contract(self, partner=None, plate="REM-001"):
        vehicle = self.env["fleet.vehicle"].create({"model_id": self.model.id, "license_plate": plate})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": (partner or self.partner).id,
            "vehicle_id": vehicle.id,
            "user_id": self.manager.id,
            "start_date": self.today,
            "term_months": 12,
            "vehicle_price": 12000,
            "annual_rate": 10,
        })
        contract.action_activate()
        return contract

    def _first(self, contract):
        return contract.installment_ids.sorted("sequence")[0]

    def _reminder_messages(self, contract):
        return contract.message_ids.filtered(lambda m: self.partner in m.partner_ids)

    # ------------------------------------------------------------------
    def test_upcoming_installment_reminded_once(self):
        contract = self._active_contract()
        line = self._first(contract)
        line.due_date = self.today + relativedelta(days=3)

        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)
        self.assertEqual(line.last_reminder_date, self.today)
        message = self._reminder_messages(contract)
        self.assertEqual(len(message), 1)
        self.assertIn("Recordatorio de pago", message.subject)
        self.assertIn(contract.name, message.subject)

        # Al día siguiente la acción vuelve a correr: no se repite el aviso.
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)

    def test_installments_not_in_window_are_ignored(self):
        contract = self._active_contract()
        self._first(contract).due_date = self.today + relativedelta(days=10)
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertFalse(contract.installment_ids.filtered("reminder_count"))

    def test_paid_installment_not_reminded(self):
        contract = self._active_contract()
        line = self._first(contract)
        line.due_date = self.today - relativedelta(days=2)
        line.action_register_payment()
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 0)

    def test_overdue_repeats_after_interval(self):
        contract = self._active_contract()
        line = self._first(contract)
        line.due_date = self.today - relativedelta(days=10)

        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)
        self.assertIn("Cuota vencida", self._reminder_messages(contract).subject)

        # Menos de 7 días después: no se repite.
        line.last_reminder_date = self.today - relativedelta(days=6)
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)

        # 7 días después: se avisa de nuevo.
        line.last_reminder_date = self.today - relativedelta(days=7)
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 2)

    def test_overdue_after_upcoming_reminder_is_reminded_again(self):
        # Se avisó 3 días antes de vencer; al vencer debe salir el aviso de "vencida" sin esperar 7 días.
        contract = self._active_contract()
        line = self._first(contract)
        line.write({
            "due_date": self.today - relativedelta(days=1),
            "last_reminder_date": self.today - relativedelta(days=4),
            "reminder_count": 1,
        })
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 2)

    def test_overdue_creates_single_call_activity(self):
        contract = self._active_contract()
        self._first(contract).due_date = self.today - relativedelta(days=5)
        call = self.env.ref("mail.mail_activity_data_call")

        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        activities = contract.activity_ids.filtered(lambda a: a.activity_type_id == call)
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities.user_id, self.manager)

        contract.installment_ids.write({"last_reminder_date": False})
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(len(contract.activity_ids.filtered(lambda a: a.activity_type_id == call)), 1)

    def test_partner_without_email_logs_note(self):
        no_email = self.env["res.partner"].create({"name": "Sin Correo"})
        contract = self._active_contract(partner=no_email, plate="REM-002")
        line = self._first(contract)
        line.due_date = self.today + relativedelta(days=3)
        self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)
        self.assertTrue(contract.message_ids.filtered(lambda m: "no tiene correo" in (m.body or "")))

    def test_billing_user_sends_manual_reminder(self):
        contract = self._active_contract()
        billing = new_test_user(self.env, login="cobros_rem", groups="base.group_user,account.group_account_invoice")
        line = self._first(contract).with_user(billing)
        self.assertTrue(line.action_send_reminder())
        self.assertEqual(line.reminder_count, 1)
        self.assertEqual(len(self._reminder_messages(contract)), 1)

    def test_billing_user_sees_vehicle_in_installment_list(self):
        # La vista de cobros muestra el vehículo: cobros necesita leerlo (solo lectura).
        contract = self._active_contract()
        billing = new_test_user(self.env, login="cobros_veh", groups="base.group_user,account.group_account_invoice")
        lines = self.env["fleet.leasing.installment"].with_user(billing).search([("contract_id", "=", contract.id)])
        self.assertTrue(lines.read(["vehicle_id", "partner_id", "amount"]))
        self.assertTrue(lines[0].vehicle_id.display_name)
        with self.assertRaises(AccessError):
            lines[0].vehicle_id.with_user(billing).write({"license_plate": "X"})

    def test_cron_record_exists_and_is_active(self):
        cron = self.env.ref("fleet_leasing.ir_cron_payment_reminders")
        self.assertTrue(cron.active)
        self.assertEqual(cron.interval_type, "days")
