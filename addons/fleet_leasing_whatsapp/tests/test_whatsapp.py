from unittest.mock import MagicMock, patch

import requests
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged

POST = "odoo.addons.fleet_leasing_whatsapp.models.whatsapp_api.requests.post"


def _response(status=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status
    resp.json.return_value = json_data if json_data is not None else {"messages": [{"id": "wamid.TEST123"}]}
    resp.text = str(json_data)
    return resp


@tagged("post_install", "-at_install")
class TestWhatsAppReminders(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        params = cls.env["ir.config_parameter"].sudo()
        params.set_param("fleet_leasing_whatsapp.api_url", "https://graph.example.test/v23.0")
        params.set_param("fleet_leasing_whatsapp.phone_number_id", "999")
        params.set_param("fleet_leasing_whatsapp.access_token", "token-test")
        params.set_param("fleet_leasing_whatsapp.default_country", "506")
        cls.today = fields.Date.today()
        cls.partner = cls.env["res.partner"].create({
            "name": "Ana Cliente", "email": "ana@example.com", "phone": "8888-1234", "whatsapp_opt_in": True,
        })
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Marca WA"})
        cls.model = cls.env["fleet.vehicle.model"].create({"name": "Modelo WA", "brand_id": brand.id})

    def _installment(self, partner=None, days_until_due=3, plate="WA-001"):
        vehicle = self.env["fleet.vehicle"].create({"model_id": self.model.id, "license_plate": plate})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": (partner or self.partner).id,
            "vehicle_id": vehicle.id,
            "start_date": self.today,
            "term_months": 12,
            "vehicle_price": 12000,
            "annual_rate": 10,
        })
        contract.action_activate()
        line = contract.installment_ids.sorted("sequence")[0]
        line.due_date = self.today + relativedelta(days=days_until_due)
        return line

    def _logs(self, line):
        return self.env["fleet.leasing.whatsapp.message"].search([("installment_id", "=", line.id)])

    # --- Phone number ---------------------------------------------------
    def test_normalize_phone(self):
        api = self.env["fleet.leasing.whatsapp.api"]
        self.assertEqual(api._normalize_phone("8888-1234"), "50688881234")
        self.assertEqual(api._normalize_phone("+506 8888 1234"), "50688881234")
        self.assertEqual(api._normalize_phone("(506) 8888-1234"), "50688881234")
        self.assertEqual(api._normalize_phone("+1 (305) 555-0100"), "13055550100")
        self.assertEqual(api._normalize_phone("00 1 305 555 0100"), "13055550100")
        self.assertFalse(api._normalize_phone("123"))
        self.assertFalse(api._normalize_phone(False))

    # --- Sending ------------------------------------------------------------
    def test_upcoming_reminder_sends_template(self):
        line = self._installment()
        with patch(POST, return_value=_response()) as post:
            self.env["fleet.leasing.installment"]._cron_send_payment_reminders()

        post.assert_called_once()
        url = post.call_args.args[0]
        payload = post.call_args.kwargs["json"]
        self.assertEqual(url, "https://graph.example.test/v23.0/999/messages")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer token-test")
        self.assertEqual(payload["to"], "50688881234")
        self.assertEqual(payload["type"], "template")
        self.assertEqual(payload["template"]["name"], "recordatorio_pago_leasing")
        params = [p["text"] for p in payload["template"]["components"][0]["parameters"]]
        self.assertEqual(params[0], "Ana Cliente")
        self.assertEqual(params[2], line.contract_id.name)
        self.assertEqual(len(params), 5)
        self.assertTrue(post.call_args.kwargs["timeout"])

        log = self._logs(line)
        self.assertEqual(log.state, "sent")
        self.assertEqual(log.wamid, "wamid.TEST123")
        self.assertTrue(line.contract_id.message_ids.filtered(lambda m: "WhatsApp enviado" in (m.body or "")))

    def test_overdue_uses_overdue_template(self):
        self._installment(days_until_due=-5)
        with patch(POST, return_value=_response()) as post:
            self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        names = {c.kwargs["json"]["template"]["name"] for c in post.call_args_list}
        self.assertIn("cuota_vencida_leasing", names)

    def test_email_still_sent_alongside_whatsapp(self):
        line = self._installment()
        with patch(POST, return_value=_response()):
            self.env["fleet.leasing.installment"]._cron_send_payment_reminders()
        self.assertEqual(line.reminder_count, 1)
        emails = line.contract_id.message_ids.filtered(lambda m: self.partner in m.partner_ids)
        self.assertEqual(len(emails), 1)

    # --- Skipped -----------------------------------------------------------
    def test_without_opt_in_is_skipped(self):
        partner = self.env["res.partner"].create({"name": "Sin permiso", "phone": "8888-0001", "email": "x@example.com"})
        line = self._installment(partner=partner, plate="WA-002")
        with patch(POST) as post:
            line._send_payment_reminder()
        post.assert_not_called()
        self.assertEqual(self._logs(line).state, "skipped")

    def test_invalid_phone_is_skipped(self):
        partner = self.env["res.partner"].create({"name": "Mal número", "phone": "123", "whatsapp_opt_in": True})
        line = self._installment(partner=partner, plate="WA-003")
        with patch(POST) as post:
            line._send_payment_reminder()
        post.assert_not_called()
        self.assertIn("número válido", self._logs(line).note)

    # --- Errors ------------------------------------------------------------
    def test_meta_error_is_logged_and_does_not_break(self):
        line = self._installment()
        error = {"error": {"message": "Message undeliverable.", "code": 131026}}
        with patch(POST, return_value=_response(400, error)):
            line._send_payment_reminder()      # must not raise
        log = self._logs(line)
        self.assertEqual(log.state, "failed")
        self.assertEqual(log.error_code, 131026)
        self.assertEqual(line.reminder_count, 1)  # the email went out anyway

    def test_network_error_is_logged(self):
        line = self._installment()
        with patch(POST, side_effect=requests.ConnectionError("no route")):
            line._send_payment_reminder()
        self.assertEqual(self._logs(line).state, "failed")

    def test_missing_configuration(self):
        self.env["ir.config_parameter"].sudo().set_param("fleet_leasing_whatsapp.access_token", "")
        line = self._installment()
        with patch(POST) as post:
            line._send_payment_reminder()
        post.assert_not_called()
        self.assertIn("no está configurado", self._logs(line).note)

    # --- Permissions -------------------------------------------------------
    def test_billing_user_manual_reminder_sends_whatsapp(self):
        line = self._installment()
        billing = new_test_user(self.env, login="cobros_wa", groups="base.group_user,account.group_account_invoice")
        with patch(POST, return_value=_response()):
            line.with_user(billing).action_send_reminder()
        self.assertEqual(self._logs(line).state, "sent")
        # Billing can see the log but can't edit it.
        self.assertTrue(self.env["fleet.leasing.whatsapp.message"].with_user(billing).search_count([]))
