from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestBusinessDashboard(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()
        cls.partner = cls.env["res.partner"].create({"name": "Cliente Tablero"})
        cls.product = cls.env["product.product"].create({"name": "Servicio tablero", "list_price": 100, "type": "service"})
        cls.team_a = cls.env["crm.team"].create({"name": "Sucursal Escazú"})
        cls.team_b = cls.env["crm.team"].create({"name": "Sucursal Heredia"})
        cls.Receivables = cls.env["business.receivable.report"]
        cls.Sales = cls.env["business.sales.report"]

    # --- helpers -----------------------------------------------------------
    def _sale(self, team, amount):
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id,
            "team_id": team.id,
            "order_line": [(0, 0, {"product_id": self.product.id, "product_uom_qty": 1, "price_unit": amount, "tax_ids": False})],
        })
        order.action_confirm()
        return order

    def _invoice(self, amount, days_overdue, move_type="out_invoice"):
        move = self.env["account.move"].create({
            "move_type": move_type,
            "partner_id": self.partner.id,
            "invoice_date": self.today - relativedelta(days=days_overdue + 30),
            "invoice_date_due": self.today - relativedelta(days=days_overdue),
            "invoice_line_ids": [(0, 0, {"product_id": self.product.id, "quantity": 1, "price_unit": amount, "tax_ids": False})],
        })
        move.action_post()
        return move

    def _receivables(self):
        return self.Receivables.search([("partner_id", "=", self.partner.id)])

    # --- sales -------------------------------------------------------------
    def test_sales_report_only_confirmed_orders(self):
        confirmed = self._sale(self.team_a, 1000)
        draft = self.env["sale.order"].create({"partner_id": self.partner.id, "team_id": self.team_a.id})
        rows = self.Sales.search([("order_id", "in", (confirmed | draft).ids)])
        self.assertEqual(rows.order_id, confirmed)
        self.assertEqual(rows.amount, 1000)
        self.assertEqual(rows.team_id, self.team_a)

    def test_dashboard_sales_by_branch(self):
        self._sale(self.team_a, 1000)
        self._sale(self.team_a, 500)
        self._sale(self.team_b, 300)
        data = self.env["business.dashboard"].get_dashboard_data()["sales"]
        series = {s["name"]: s for s in data["series"]}
        self.assertEqual(series["Sucursal Escazú"]["values"][-1], 1500)   # current month = last
        self.assertEqual(series["Sucursal Heredia"]["total"], 300)
        self.assertEqual(len(data["months"]), 12)
        self.assertGreaterEqual(data["kpis"]["month"]["value"], 1800)
        # Fixed order by name (not by amount), so colors don't jump around.
        names = [s["name"] for s in data["series"]]
        self.assertLess(names.index("Sucursal Escazú"), names.index("Sucursal Heredia"))

    # --- receivables ------------------------------------------------------
    def test_invoice_buckets(self):
        self._invoice(100, days_overdue=-5)    # not due yet
        self._invoice(200, days_overdue=10)
        self._invoice(300, days_overdue=45)
        self._invoice(400, days_overdue=120)
        by_bucket = {r.bucket: r.amount for r in self._receivables()}
        self.assertEqual(by_bucket, {"0_current": 100, "1_30": 200, "31_60": 300, "90_plus": 400})

    def test_credit_note_nets_debt(self):
        self._invoice(1000, days_overdue=10)
        self._invoice(400, days_overdue=10, move_type="out_refund")
        self.assertEqual(sum(self._receivables().mapped("amount")), 600)

    def test_paid_invoice_not_included(self):
        move = self._invoice(500, days_overdue=10)
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=move.ids,
        ).create({})._create_payments()
        self.assertFalse(self._receivables())

    def test_leasing_installments_included(self):
        brand = self.env["fleet.vehicle.model.brand"].create({"name": "Marca DB"})
        model = self.env["fleet.vehicle.model"].create({"name": "Modelo DB", "brand_id": brand.id})
        vehicle = self.env["fleet.vehicle"].create({"model_id": model.id, "license_plate": "DB-001"})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": self.partner.id, "vehicle_id": vehicle.id,
            "start_date": self.today - relativedelta(months=2, days=5),
            "term_months": 12, "vehicle_price": 12000, "annual_rate": 0,
        })
        contract.action_activate()
        rows = self._receivables().filtered(lambda r: r.source == "leasing")
        # 2 overdue (months 1 and 2) + the next one, due within 30 days. Later ones aren't receivables yet.
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(rows.filtered(lambda r: r.days_overdue > 0)), 2)
        contract.installment_ids.sorted("sequence")[0].action_register_payment()
        self.assertEqual(len(self._receivables().filtered(lambda r: r.source == "leasing")), 2)

    def test_invoiced_installment_counted_once(self):
        brand = self.env["fleet.vehicle.model.brand"].create({"name": "Marca DB2"})
        model = self.env["fleet.vehicle.model"].create({"name": "Modelo DB2", "brand_id": brand.id})
        vehicle = self.env["fleet.vehicle"].create({"model_id": model.id, "license_plate": "DB-002"})
        contract = self.env["fleet.leasing.contract"].create({
            "partner_id": self.partner.id, "vehicle_id": vehicle.id,
            "start_date": self.today - relativedelta(months=1, days=5),
            "term_months": 12, "vehicle_price": 12000, "annual_rate": 0,
        })
        contract.action_activate()
        first = contract.installment_ids.sorted("sequence")[0]
        before = sum(self._receivables().mapped("amount"))
        first._create_invoices()
        rows = self._receivables()
        self.assertEqual(sum(rows.mapped("amount")), before)
        invoice_row = rows.filtered(lambda r: r.move_id == first.invoice_id)
        self.assertEqual(invoice_row.source, "leasing")
        self.assertEqual(invoice_row.installment_id, first)
        self.assertFalse(rows.filtered(lambda r: r.installment_id == first and not r.move_id))

    def test_dashboard_receivable_kpis(self):
        self._invoice(100, days_overdue=-5)
        self._invoice(300, days_overdue=45)
        data = self.env["business.dashboard"].get_dashboard_data()["receivables"]
        buckets = {b["key"]: b for b in data["buckets"]}
        self.assertEqual([b["key"] for b in data["buckets"]], ["0_current", "1_30", "31_60", "61_90", "90_plus"])
        self.assertGreaterEqual(buckets["31_60"]["amount"], 300)
        self.assertGreater(data["kpis"]["overdue"]["pct"], 0)
        self.assertIn(self.partner.id, [p["partner_id"] for p in data["top_overdue"]])

    # --- permissions -------------------------------------------------------
    def test_sections_follow_access_rights(self):
        salesman = new_test_user(self.env, login="vend_db", groups="base.group_user,sales_team.group_sale_salesman")
        billing = new_test_user(self.env, login="cobros_db", groups="base.group_user,account.group_account_invoice")
        manager = new_test_user(self.env, login="gerente_db", groups="base.group_user,sales_team.group_sale_manager")
        Dashboard = self.env["business.dashboard"]

        data = Dashboard.with_user(salesman).get_dashboard_data()
        self.assertIsNone(data["sales"])
        self.assertIsNone(data["receivables"])

        data = Dashboard.with_user(billing).get_dashboard_data()
        self.assertIsNone(data["sales"])            # billing doesn't see the sales report
        self.assertIsNotNone(data["receivables"])

        data = Dashboard.with_user(manager).get_dashboard_data()
        self.assertIsNotNone(data["sales"])
        self.assertIsNotNone(data["receivables"])
