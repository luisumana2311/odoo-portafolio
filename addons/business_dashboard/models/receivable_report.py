from odoo import fields, models

BUCKETS = [
    ("0_current", "Al día"),
    ("1_30", "1-30 días"),
    ("31_60", "31-60 días"),
    ("61_90", "61-90 días"),
    ("90_plus", "Más de 90"),
]


class BusinessReceivableReport(models.Model):
    """Everything customers owe, by age: unpaid invoices and pending leasing installments.

    Invoices and credit notes use `amount_residual_signed` (in company currency and negative on
    credit notes), so a credit note not yet applied to its invoice is netted against the debt
    (the same lesson as sql/04_cuentas_por_cobrar_antiguedad.sql).

    The query runs on every read, so CURRENT_DATE and the buckets are always current.
    The ids are interleaved (even = invoice, odd = installment) so they stay unique.
    """

    _name = "business.receivable.report"
    _description = "Reporte de cuentas por cobrar por antigüedad"
    _auto = False
    _rec_name = "document"
    _order = "due_date"
    # See _depends in sales_report.py: without this, a payment or a posted invoice in the same
    # transaction wouldn't be reflected (payment_state is computed and stored on flush).
    _depends = {
        "account.move": ["name", "move_type", "state", "payment_state", "commercial_partner_id",
                         "company_id", "invoice_date_due", "date", "amount_residual_signed"],
        "fleet.leasing.installment": ["state", "due_date", "amount", "sequence", "contract_id", "invoice_id"],
        "fleet.leasing.contract": ["name", "state", "partner_id", "company_id"],
    }

    source = fields.Selection([("invoice", "Factura"), ("leasing", "Cuota de leasing")],
                              string="Origen", readonly=True)
    document = fields.Char(string="Documento", readonly=True)
    move_id = fields.Many2one("account.move", string="Factura", readonly=True)
    installment_id = fields.Many2one("fleet.leasing.installment", string="Cuota", readonly=True)
    partner_id = fields.Many2one("res.partner", string="Cliente", readonly=True)
    company_id = fields.Many2one("res.company", string="Compañía", readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id", string="Moneda")
    due_date = fields.Date(string="Vencimiento", readonly=True)
    days_overdue = fields.Integer(string="Días de atraso", readonly=True, aggregator="max")
    bucket = fields.Selection(BUCKETS, string="Antigüedad", readonly=True)
    amount = fields.Monetary(string="Saldo", readonly=True)

    @property
    def _table_query(self):
        bucket_case = """
            CASE
                WHEN CURRENT_DATE - {due} <= 0  THEN '0_current'
                WHEN CURRENT_DATE - {due} <= 30 THEN '1_30'
                WHEN CURRENT_DATE - {due} <= 60 THEN '31_60'
                WHEN CURRENT_DATE - {due} <= 90 THEN '61_90'
                ELSE '90_plus'
            END
        """
        return f"""
            SELECT
                am.id * 2                                         AS id,
                -- An invoiced leasing installment is still leasing debt, counted once, as its invoice.
                CASE WHEN li.id IS NULL THEN 'invoice' ELSE 'leasing' END AS source,
                am.name                                           AS document,
                am.id                                             AS move_id,
                li.id                                             AS installment_id,
                am.commercial_partner_id                          AS partner_id,
                am.company_id                                     AS company_id,
                COALESCE(am.invoice_date_due, am.date)            AS due_date,
                GREATEST(CURRENT_DATE - COALESCE(am.invoice_date_due, am.date), 0) AS days_overdue,
                {bucket_case.format(due="COALESCE(am.invoice_date_due, am.date)")} AS bucket,
                am.amount_residual_signed                         AS amount
            FROM account_move am
            LEFT JOIN LATERAL (
                SELECT i.id FROM fleet_leasing_installment i WHERE i.invoice_id = am.id LIMIT 1
            ) li ON TRUE
            WHERE am.move_type IN ('out_invoice', 'out_refund')
              AND am.state = 'posted'
              AND am.payment_state IN ('not_paid', 'partial')

            UNION ALL

            SELECT
                inst.id * 2 + 1                                   AS id,
                'leasing'                                         AS source,
                c.name || ' / ' || inst.sequence                  AS document,
                NULL::integer                                     AS move_id,
                inst.id                                           AS installment_id,
                c.partner_id                                      AS partner_id,
                c.company_id                                      AS company_id,
                inst.due_date                                     AS due_date,
                GREATEST(CURRENT_DATE - inst.due_date, 0)         AS days_overdue,
                {bucket_case.format(due="inst.due_date")}         AS bucket,
                inst.amount                                       AS amount
            FROM fleet_leasing_installment inst
            JOIN fleet_leasing_contract c ON c.id = inst.contract_id
            WHERE inst.state = 'pending'
              AND inst.invoice_id IS NULL        -- invoiced ones are counted through their invoice
              AND c.state = 'active'
              -- Upcoming installments aren't receivables yet: only those already due
              -- or due in the next 30 days.
              AND inst.due_date <= CURRENT_DATE + 30
        """
