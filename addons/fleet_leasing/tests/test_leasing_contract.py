from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestLeasingContract(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Cliente Leasing"})
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Marca Test"})
        model = cls.env["fleet.vehicle.model"].create({"name": "Modelo Test", "brand_id": brand.id})
        cls.vehicle = cls.env["fleet.vehicle"].create({"model_id": model.id, "license_plate": "TST-001"})
        cls.today = fields.Date.today()

    def _contract(self, **vals):
        defaults = {
            "partner_id": self.partner.id,
            "vehicle_id": self.vehicle.id,
            "start_date": self.today,
            "term_months": 36,
            "vehicle_price": 30000,
            "down_payment": 6000,
            "residual_value": 0,
            "annual_rate": 12.0,
        }
        return self.env["fleet.leasing.contract"].create({**defaults, **vals})

    # --- Cálculos -------------------------------------------------------
    def test_reference_from_sequence(self):
        contract = self._contract()
        self.assertTrue(contract.name.startswith("LEA/"))

    def test_monthly_payment_without_residual(self):
        # 24 000 al 12 % anual (1 % mensual) en 36 meses: cuota francesa = 797.14
        contract = self._contract()
        self.assertEqual(contract.financed_amount, 24000)
        self.assertAlmostEqual(contract.monthly_payment, 797.14, places=2)

    def test_monthly_payment_with_residual_is_lower(self):
        without = self._contract()
        with_residual = self._contract(residual_value=6000)
        self.assertLess(with_residual.monthly_payment, without.monthly_payment)
        # Comprobación con la fórmula: el VP de las cuotas más el VP del residual = monto financiado
        i, n = 0.01, 36
        pv = with_residual.monthly_payment * (1 - (1 + i) ** -n) / i + 6000 / (1 + i) ** n
        self.assertAlmostEqual(pv, 24000, delta=1)  # la cuota se guarda redondeada a 2 decimales

    def test_zero_rate(self):
        contract = self._contract(annual_rate=0, residual_value=0)
        self.assertAlmostEqual(contract.monthly_payment, 24000 / 36, places=2)

    def test_payment_recomputes_in_form(self):
        with Form(self.env["fleet.leasing.contract"]) as form:
            form.partner_id = self.partner
            form.vehicle_id = self.vehicle
            form.vehicle_price = 30000
            form.down_payment = 6000
            form.annual_rate = 12.0
            form.term_months = 36
            first = form.monthly_payment
            form.term_months = 48
            self.assertLess(form.monthly_payment, first)
            self.assertEqual(form.end_date, form.start_date + relativedelta(months=48))

    # --- Validaciones ---------------------------------------------------
    def test_invalid_amounts(self):
        with self.assertRaises(ValidationError):
            self._contract(vehicle_price=0)
        with self.assertRaises(ValidationError):
            self._contract(down_payment=20000, residual_value=10000)

    def test_one_active_contract_per_vehicle(self):
        self._contract().action_activate()
        second = self._contract()
        with self.assertRaises(ValidationError):
            second.action_activate()

    # --- Ciclo de vida --------------------------------------------------
    def test_activation_generates_installments(self):
        contract = self._contract(residual_value=5000)
        contract.action_activate()
        self.assertEqual(contract.state, "active")
        self.assertEqual(contract.installment_count, 37)  # 36 cuotas + residual
        residual = contract.installment_ids.filtered(lambda line: line.kind == "residual")
        self.assertEqual(residual.amount, 5000)
        self.assertEqual(residual.due_date, contract.end_date)
        first = contract.installment_ids.sorted("sequence")[0]
        self.assertEqual(first.due_date, self.today + relativedelta(months=1))
        self.assertEqual(contract.next_due_date, first.due_date)

    def test_payments_update_balance_and_close(self):
        contract = self._contract(term_months=3, vehicle_price=3000, down_payment=0)
        contract.action_activate()
        total = contract.balance
        with self.assertRaises(UserError):
            contract.action_close()
        contract.installment_ids.sorted("sequence")[0].action_register_payment()
        self.assertAlmostEqual(contract.paid_amount + contract.balance, total, places=2)
        contract.installment_ids.action_register_payment()
        self.assertEqual(contract.balance, 0)
        contract.action_close()
        self.assertEqual(contract.state, "closed")

    def test_overdue_detection(self):
        contract = self._contract(start_date=self.today - relativedelta(months=3))
        contract.action_activate()
        self.assertEqual(contract.overdue_count, 2)  # vencieron las de hace 2 meses y hace 1 mes
        overdue = self.env["fleet.leasing.installment"].search([
            ("contract_id", "=", contract.id), ("is_overdue", "=", True),
        ])
        self.assertEqual(len(overdue), 2)

    def test_cannot_delete_active_contract(self):
        contract = self._contract()
        contract.action_activate()
        with self.assertRaises(UserError):
            contract.unlink()

    def test_actions_return_value_for_rpc(self):
        # XML-RPC no puede serializar None: las acciones deben devolver algo (True o una acción).
        contract = self._contract(term_months=2, vehicle_price=2000, down_payment=0)
        self.assertTrue(contract.action_activate())
        self.assertTrue(contract.installment_ids.action_register_payment())
        self.assertTrue(contract.installment_ids[:1].action_undo_payment())
        contract.installment_ids.action_register_payment()
        self.assertTrue(contract.action_close())
        other = self._contract()
        self.assertTrue(other.action_cancel())
        self.assertTrue(other.action_reset_to_draft())

    # --- Permisos -------------------------------------------------------
    def test_billing_user_registers_payments_but_cannot_edit_contract(self):
        contract = self._contract()
        contract.action_activate()
        billing = new_test_user(self.env, login="cobros_test", groups="base.group_user,account.group_account_invoice")
        contract_as_billing = contract.with_user(billing)
        contract_as_billing.installment_ids[0].action_register_payment()
        self.assertEqual(contract.installment_ids[0].state, "paid")
        with self.assertRaises(AccessError):
            contract_as_billing.write({"annual_rate": 5})
