from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import format_amount

from .receivable_report import BUCKETS

SALES_MONTHS = 12


class BusinessDashboard(models.AbstractModel):
    """Data for the dashboard (OWL client action). It holds no data of its own: it groups the reports.

    It uses `_read_group` and not SQL directly, so access rights and multi-company rules apply:
    each user only sees the sections and companies they're allowed to.
    """

    _name = "business.dashboard"
    _description = "Datos del tablero de ventas y cobros"

    @api.model
    def get_dashboard_data(self):
        currency = self.env.company.currency_id
        money = lambda value: format_amount(self.env, value or 0.0, currency)
        today = fields.Date.context_today(self)
        data = {"currency": {"symbol": currency.symbol, "position": currency.position,
                             "decimals": currency.decimal_places},
                "sales": None, "receivables": None}

        Sales = self.env["business.sales.report"]
        if Sales.has_access("read"):
            data["sales"] = self._sales_data(Sales, today, money)

        Receivables = self.env["business.receivable.report"]
        if Receivables.has_access("read"):
            data["receivables"] = self._receivables_data(Receivables, money)
        return data

    @api.model
    def _sales_data(self, Sales, today, money):
        month_start = today.replace(day=1)
        year_start = today.replace(month=1, day=1)
        first_month = month_start - relativedelta(months=SALES_MONTHS - 1)

        def total(domain):
            [[amount, count]] = Sales._read_group(domain, [], ["amount:sum", "__count"])
            return amount or 0.0, count

        month_amount, month_orders = total([("date", ">=", month_start)])
        prev_amount, _ = total([("date", ">=", month_start - relativedelta(months=1)), ("date", "<", month_start)])
        year_amount, year_orders = total([("date", ">=", year_start)])

        months = [first_month + relativedelta(months=i) for i in range(SALES_MONTHS)]
        groups = Sales._read_group([("date", ">=", first_month)], ["date:month", "team_id"], ["amount:sum"])
        by_team = {}
        for month, team, amount in groups:
            key = team.id or 0
            entry = by_team.setdefault(key, {"id": key, "name": team.name or "Sin sucursal",
                                             "values": [0.0] * SALES_MONTHS, "total": 0.0})
            entry["values"][months.index(month.replace(day=1))] += amount
            entry["total"] += amount
        # Fixed order by name (not by amount): each branch's color must not change when the data changes.
        series = sorted(by_team.values(), key=lambda s: (s["id"] == 0, s["name"]))
        for s in series:
            s["total_display"] = money(s["total"])

        change = ((month_amount - prev_amount) / prev_amount * 100) if prev_amount else None
        return {
            "kpis": {
                "month": {"value": month_amount, "display": money(month_amount), "orders": month_orders,
                          "change_pct": round(change, 1) if change is not None else None},
                "year": {"value": year_amount, "display": money(year_amount), "orders": year_orders},
            },
            "months": [m.strftime("%Y-%m") for m in months],
            "series": series,
            "first_month": fields.Date.to_string(first_month),
        }

    @api.model
    def _receivables_data(self, Receivables, money):
        groups = dict((bucket, (amount, count)) for bucket, amount, count in
                      Receivables._read_group([], ["bucket"], ["amount:sum", "__count"]))
        buckets = []
        for key, label in BUCKETS:
            amount, count = groups.get(key, (0.0, 0))
            buckets.append({"key": key, "label": label, "amount": amount or 0.0,
                            "display": money(amount), "count": count})
        total = sum(b["amount"] for b in buckets)
        overdue = sum(b["amount"] for b in buckets if b["key"] != "0_current")
        [[leasing_overdue_count, leasing_overdue_amount]] = Receivables._read_group(
            [("source", "=", "leasing"), ("days_overdue", ">", 0)], [], ["__count", "amount:sum"])
        top = Receivables._read_group([("days_overdue", ">", 0)], ["partner_id"], ["amount:sum"],
                                      order="amount:sum desc", limit=5)
        return {
            "kpis": {
                "total": {"value": total, "display": money(total)},
                "overdue": {"value": overdue, "display": money(overdue),
                            "pct": round(overdue / total * 100, 1) if total else 0.0},
                "leasing_overdue": {"count": leasing_overdue_count, "display": money(leasing_overdue_amount)},
            },
            "buckets": buckets,
            "top_overdue": [{"partner_id": p.id, "name": p.display_name, "display": money(a)} for p, a in top],
        }
