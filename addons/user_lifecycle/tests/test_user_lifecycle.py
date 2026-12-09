from odoo.addons.mail.tests.common import MockEmail
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestUserLifecycle(MockEmail, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env.ref("base.user_admin")
        cls.env = cls.env(user=cls.admin)
        cls.leaving = new_test_user(cls.env, login="se.va", groups="base.group_user,sales_team.group_sale_salesman")
        cls.successor = new_test_user(cls.env, login="reemplazo", groups="base.group_user,sales_team.group_sale_salesman")

    def test_two_factor_required_for_employees(self):
        self.assertEqual(self.env["ir.config_parameter"].sudo().get_param("auth_totp.policy"), "employee_required")

    def test_onboarding_from_role_template(self):
        role = self.env.ref("user_lifecycle.role_collections")
        with self.mock_mail_gateway():
            action = self.env["user.onboarding.wizard"].create({
                "name": "Nueva Cobradora", "login": " Nueva.Cobros@Example.com ", "role_id": role.id,
            }).action_create_user()
        user = self.env["res.users"].browse(action["res_id"])
        self.assertEqual(user.login, "nueva.cobros@example.com")
        self.assertTrue(user.has_group("account.group_account_invoice"))
        self.assertTrue(user.has_group("base.group_user"))
        self.assertFalse(user.has_group("sales_team.group_sale_manager"))
        # Invitación con enlace para elegir contraseña.
        self.assertTrue(user.partner_id.signup_type)
        sent_to = [address for mail in self._mails for address in mail["email_to"]]
        self.assertTrue(any("nueva.cobros@example.com" in address for address in sent_to))

    def test_onboarding_rejects_duplicate_login(self):
        role = self.env.ref("user_lifecycle.role_salesman")
        with self.assertRaises(UserError):
            self.env["user.onboarding.wizard"].create({
                "name": "Otra", "login": "se.va", "role_id": role.id,
            }).action_create_user()

    def test_offboarding_hands_over_and_locks_out(self):
        lead = self.env["crm.lead"].create({"name": "Lead abierto", "user_id": self.leaving.id})
        won = self.env["crm.lead"].create({"name": "Lead ganado", "user_id": self.leaving.id})
        won.action_set_won()
        activity = lead.activity_schedule("mail.mail_activity_data_todo", user_id=self.leaving.id)
        brand = self.env["fleet.vehicle.model.brand"].create({"name": "Marca Baja"})
        model = self.env["fleet.vehicle.model"].create({"name": "Modelo Baja", "brand_id": brand.id})
        vehicle = self.env["fleet.vehicle"].create({"model_id": model.id, "license_plate": "BAJ-001"})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": self.admin.partner_id.id, "vehicle_id": vehicle.id, "user_id": self.leaving.id,
            "term_months": 12, "vehicle_price": 1000, "annual_rate": 0,
        })
        self.env["res.users.apikeys"].with_user(self.leaving).sudo()._generate(None, "integración", False)
        token_before = self.leaving._compute_session_token("sid-test")

        wizard = self.env["user.offboarding.wizard"].create({
            "user_id": self.leaving.id, "successor_id": self.successor.id, "reason": "Renuncia",
        })
        self.assertEqual((wizard.open_lead_count, wizard.activity_count, wizard.contract_count, wizard.apikey_count),
                         (1, 1, 1, 1))
        wizard.action_offboard()

        self.assertEqual(lead.user_id, self.successor)
        self.assertEqual(won.user_id, self.leaving)          # el historial cerrado no se toca
        self.assertEqual(activity.user_id, self.successor)
        self.assertEqual(contract.user_id, self.successor)
        self.assertFalse(self.env["res.users.apikeys"].sudo().search([("user_id", "=", self.leaving.id)]))
        self.assertFalse(self.leaving.active)
        self.env.registry.clear_cache()
        self.assertNotEqual(self.leaving._compute_session_token("sid-test"), token_before)
        self.assertIn("Renuncia", self.leaving.partner_id.message_ids[0].body)

    def test_cannot_offboard_yourself_or_main_admin(self):
        with self.assertRaises(UserError):
            self.env["user.offboarding.wizard"].create({
                "user_id": self.admin.id, "successor_id": self.successor.id,
            }).action_offboard()
        with self.assertRaises(UserError):
            self.env["user.offboarding.wizard"].create({
                "user_id": self.leaving.id, "successor_id": self.leaving.id,
            }).action_offboard()
