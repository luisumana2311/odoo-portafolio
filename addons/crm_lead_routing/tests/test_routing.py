from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestLeadRouting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Aislar la prueba de las reglas demo.
        cls.env["crm.lead.routing.rule"].search([]).active = False
        Brand = cls.env["fleet.vehicle.model.brand"]
        cls.toyota = Brand.create({"name": "Toyota Test"})
        cls.bmw = Brand.create({"name": "BMW Test"})
        Team = cls.env["crm.team"]
        cls.team_sj = Team.create({"name": "SJ Test"})
        cls.team_esc = Team.create({"name": "Escazú Test"})
        cls.team_cart = Team.create({"name": "Cartago Test"})
        groups = "base.group_user,sales_team.group_sale_salesman"
        cls.ana = new_test_user(cls.env, login="ana.routing", groups=groups)
        cls.beto = new_test_user(cls.env, login="beto.routing", groups=groups)
        cls.carla = new_test_user(cls.env, login="carla.routing", groups=groups)
        Rule = cls.env["crm.lead.routing.rule"]
        cls.rule_premium = Rule.create({
            "name": "Premium", "sequence": 10, "brand_ids": [(6, 0, cls.bmw.ids)],
            "team_id": cls.team_esc.id, "user_ids": [(6, 0, cls.carla.ids)],
        })
        cls.rule_cartago = Rule.create({
            "name": "Cartago", "sequence": 20, "branch_ids": [(6, 0, cls.team_cart.ids)],
            "team_id": cls.team_cart.id, "user_ids": [(6, 0, cls.beto.ids)],
        })
        cls.rule_default = Rule.create({
            "name": "Resto", "sequence": 90,
            "team_id": cls.team_sj.id, "user_ids": [(6, 0, (cls.ana | cls.beto).ids)],
        })

    def _lead(self, **vals):
        return self.env["crm.lead"].create({"name": "Lead test", "user_id": False, **vals})

    def test_brand_rule_wins(self):
        lead = self._lead(vehicle_brand_id=self.bmw.id, team_id=self.team_cart.id)
        self.assertEqual(lead.routing_rule_id, self.rule_premium)
        self.assertEqual(lead.team_id, self.team_esc)
        self.assertEqual(lead.user_id, self.carla)

    def test_branch_rule(self):
        lead = self._lead(vehicle_brand_id=self.toyota.id, team_id=self.team_cart.id)
        self.assertEqual(lead.routing_rule_id, self.rule_cartago)
        self.assertEqual(lead.user_id, self.beto)

    def test_fallback_balances_load(self):
        # Beto ya tiene 2 abiertos (los de Cartago), así que los siguientes van a Ana hasta igualar.
        self._lead(team_id=self.team_cart.id)
        self._lead(team_id=self.team_cart.id)
        first = self._lead(vehicle_brand_id=self.toyota.id)
        second = self._lead(vehicle_brand_id=self.toyota.id)
        third = self._lead(vehicle_brand_id=self.toyota.id)
        self.assertEqual((first.user_id, second.user_id), (self.ana, self.ana))
        self.assertEqual(first.team_id, self.team_sj)
        # Empate 2-2: gana el de menor id (Ana se creó primero).
        self.assertEqual(third.user_id, self.ana)
        fourth = self._lead()
        self.assertEqual(fourth.user_id, self.beto)

    def test_closed_leads_do_not_count(self):
        for _ in range(3):
            self._lead().action_set_won()       # todos a Ana, y ganados
        lead = self._lead()
        self.assertEqual(lead.user_id, self.ana)

    def test_assigned_lead_untouched(self):
        lead = self._lead(user_id=self.beto.id, vehicle_brand_id=self.bmw.id)
        self.assertEqual(lead.user_id, self.beto)
        self.assertFalse(lead.routing_rule_id)

    def test_no_matching_rule_leaves_unassigned(self):
        self.rule_default.active = False
        lead = self._lead(vehicle_brand_id=self.toyota.id)
        self.assertFalse(lead.user_id)
        self.rule_default.active = True
        lead.action_apply_routing()
        self.assertEqual(lead.routing_rule_id, self.rule_default)
        self.assertIn("Resto", lead.message_ids[0].body)

    def test_salesman_creating_by_api_gets_routed(self):
        # El usuario de la API solo es vendedor: no lee las reglas de otros, pero la asignación igual corre.
        api_user = new_test_user(self.env, login="api.routing", groups="base.group_user,sales_team.group_sale_salesman_all_leads")
        lead = self.env["crm.lead"].with_user(api_user).create({
            "name": "Desde la API", "user_id": False, "vehicle_brand_id": self.bmw.id,
        })
        self.assertEqual(lead.sudo().user_id, self.carla)
        self.assertEqual(self.rule_premium.lead_count, 1)
