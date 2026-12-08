from odoo import fields, models


class BusinessSalesReport(models.Model):
    """Confirmed sales, one row per order, in the company's currency.

    It's a read-only model over SQL (`_auto = False`): it has no table of its own, Odoo runs
    `_table_query` as a subquery. That lets pivot and graph views group by branch, salesperson
    or month with no extra code.
    """

    _name = "business.sales.report"
    _description = "Reporte de ventas por sucursal"
    _auto = False
    _rec_name = "order_id"
    _order = "date desc"
    # Tables and fields the query reads: Odoo writes their pending changes to the database
    # before querying the report. Without this, an order confirmed in the same transaction
    # wouldn't show up yet.
    _depends = {
        "sale.order": ["date_order", "team_id", "user_id", "partner_id", "company_id",
                       "amount_untaxed", "currency_rate", "state"],
    }

    order_id = fields.Many2one("sale.order", string="Pedido", readonly=True)
    date = fields.Date(string="Fecha", readonly=True)
    team_id = fields.Many2one("crm.team", string="Sucursal", readonly=True,
                              help="Equipo de ventas; en esta empresa cada sucursal es un equipo.")
    user_id = fields.Many2one("res.users", string="Vendedor", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Cliente", readonly=True)
    company_id = fields.Many2one("res.company", string="Compañía", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id", string="Moneda")
    amount = fields.Monetary(string="Ventas sin impuestos", readonly=True)
    order_count = fields.Integer(string="Pedidos", readonly=True)

    @property
    def _table_query(self):
        # currency_rate = order currency per 1 unit of company currency: dividing converts it.
        return """
            SELECT
                so.id                                   AS id,
                so.id                                   AS order_id,
                so.date_order::date                     AS date,
                so.team_id                              AS team_id,
                so.user_id                              AS user_id,
                so.partner_id                           AS partner_id,
                so.company_id                           AS company_id,
                so.amount_untaxed / COALESCE(NULLIF(so.currency_rate, 0), 1) AS amount,
                1                                       AS order_count
            FROM sale_order so
            WHERE so.state = 'sale'
        """
