from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestLeasingInvoicing(TransactionCase):
    """Cada cuota se factura y la contabilidad decide cuándo está pagada."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.partner = cls.env["res.partner"].create({"name": "Cliente Facturación", "email": "fact@example.com"})
        brand = cls.env["fleet.vehicle.model.brand"].create({"name": "Marca Fact"})
        model = cls.env["fleet.vehicle.model"].create({"name": "Modelo Fact", "brand_id": brand.id})
        cls.vehicle = cls.env["fleet.vehicle"].create({"model_id": model.id, "license_plate": "FAC-001"})

    def _contract(self, **vals):
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": self.partner.id,
            "vehicle_id": self.vehicle.id,
            # La cuota 1 venció hace 5 días, la 2 vence en ~25 días.
            "start_date": self.today - relativedelta(months=1, days=5),
            "term_months": 12,
            "vehicle_price": 12000,
            "annual_rate": 0,
            **vals,
        })
        contract.action_activate()
        return contract

    def _pay(self, invoice):
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids,
        ).create({})._create_payments()

    def test_invoice_matches_installment(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line.action_create_invoice()
        invoice = line.invoice_id
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.move_type, "out_invoice")
        self.assertEqual(invoice.partner_id, self.partner)
        self.assertEqual(invoice.amount_total, line.amount)
        self.assertEqual(invoice.invoice_date_due, line.due_date)
        self.assertEqual(invoice.invoice_line_ids.product_id, self.env.ref("fleet_leasing.product_leasing_installment"))
        self.assertIn(contract.name, invoice.invoice_origin)
        self.assertEqual(contract.invoice_count, 1)
        self.assertEqual(invoice.leasing_installment_ids, line)

    def test_residual_uses_its_own_product(self):
        contract = self._contract(residual_value=2000)
        residual = contract.installment_ids.filtered(lambda l: l.kind == "residual")
        residual._create_invoices()
        self.assertEqual(residual.invoice_id.invoice_line_ids.product_id,
                         self.env.ref("fleet_leasing.product_leasing_residual"))

    def test_cron_invoices_due_soon_only_once(self):
        contract = self._contract()
        self.env["fleet.leasing.installment"]._cron_create_invoices()
        invoiced = contract.installment_ids.filtered("invoice_id")
        # Default window is 10 days: only the overdue installment 1.
        self.assertEqual(invoiced.mapped("sequence"), [1])
        self.env["ir.config_parameter"].sudo().set_param("fleet_leasing.invoice_days_before", 40)
        self.env["fleet.leasing.installment"]._cron_create_invoices()
        self.env["fleet.leasing.installment"]._cron_create_invoices()
        self.assertEqual(sorted(contract.installment_ids.filtered("invoice_id").mapped("sequence")), [1, 2])
        self.assertEqual(contract.invoice_count, 2)

    def test_paying_invoice_marks_installment_paid(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line._create_invoices()
        self.assertEqual(line.state, "pending")
        self._pay(line.invoice_id)
        self.assertEqual(line.state, "paid")
        self.assertTrue(line.payment_date)
        self.assertEqual(contract.paid_amount, line.amount)

    def test_credit_note_reopens_installment(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line._create_invoices()
        first = line.invoice_id
        self._pay(first)
        reversal = self.env["account.move.reversal"].with_context(
            active_model="account.move", active_ids=first.ids,
        ).create({"journal_id": first.journal_id.id, "reason": "Prueba"})
        reversal.modify_moves()   # credit note + new draft invoice: the old one is fully reversed
        self.assertEqual(first.payment_state, "reversed")
        self.assertEqual(line.state, "pending")
        line._create_invoices()
        self.assertNotEqual(line.invoice_id, first)

    def test_manual_payment_goes_through_accounting(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line._create_invoices()
        action = line.action_register_payment()
        self.assertEqual(action["res_model"], "account.payment.register")
        self.assertEqual(line.state, "pending")
        with self.assertRaises(UserError):
            line.action_undo_payment()
        other = contract.installment_ids.sorted("sequence")[1]
        with self.assertRaises(UserError):
            (line | other).action_register_payment()

    def test_uninvoiced_installment_still_paid_by_hand(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line.action_register_payment()
        self.assertEqual(line.state, "paid")
        line.action_undo_payment()
        self.assertEqual(line.state, "pending")

    def test_nothing_to_invoice_raises(self):
        contract = self._contract()
        line = contract.installment_ids.sorted("sequence")[0]
        line._create_invoices()
        with self.assertRaises(UserError):
            line.action_create_invoice()
