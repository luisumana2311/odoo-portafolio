/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// Validated categorical palette (dataviz reference, light mode), in fixed order:
// a branch's color depends on its position (by name), never on how much it sold.
const CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const OTHER_COLOR = "#9a9a9a";
// Age is ordered: a single hue, light -> dark (lighter = more current).
const SEQUENTIAL = ["#b6d5f8", "#84b9f3", "#519ced", "#2370cd", "#0f4a96"];
const SURFACE = "#ffffff";
const GRID = "#ebebeb";
const TEXT_SECONDARY = "#666666";

export class BusinessDashboard extends Component {
    static template = "business_dashboard.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.salesCanvas = useRef("salesChart");
        this.agingCanvas = useRef("agingChart");
        this.state = useState({ data: null });
        this.charts = [];

        onWillStart(async () => {
            await loadBundle("web.chartjs_lib");
            this.state.data = await this.orm.call("business.dashboard", "get_dashboard_data", []);
        });
        onMounted(() => this.renderCharts());
        onWillUnmount(() => this.charts.forEach((chart) => chart.destroy()));
    }

    // ------------------------------------------------------------------ formatting
    get currency() {
        return this.state.data.currency;
    }

    money(value, { compact = false } = {}) {
        const { symbol, position, decimals } = this.currency;
        const number = new Intl.NumberFormat("es-CR", compact
            ? { notation: "compact", maximumFractionDigits: 1 }
            : { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value);
        return position === "before" ? `${symbol} ${number}` : `${number} ${symbol}`;
    }

    monthLabel(isoMonth) {
        const [year, month] = isoMonth.split("-").map(Number);
        return new Date(year, month - 1, 1).toLocaleDateString("es-CR", { month: "short", year: "2-digit" });
    }

    get salesSeries() {
        // At most 8 series; the rest fold into "Otras" (a 9th hue is never generated).
        const series = this.state.data.sales.series;
        if (series.length <= CATEGORICAL.length) {
            return series.map((s, i) => ({ ...s, color: CATEGORICAL[i] }));
        }
        const kept = series.slice(0, CATEGORICAL.length - 1).map((s, i) => ({ ...s, color: CATEGORICAL[i] }));
        const rest = series.slice(CATEGORICAL.length - 1);
        const other = {
            id: -1, name: "Otras", color: OTHER_COLOR, others: rest.map((s) => s.id),
            values: rest[0].values.map((_, i) => rest.reduce((sum, s) => sum + s.values[i], 0)),
            total: rest.reduce((sum, s) => sum + s.total, 0),
        };
        other.total_display = this.money(other.total);
        return [...kept, other];
    }

    get bucketColors() {
        return SEQUENTIAL;
    }

    // ------------------------------------------------------------------ charts
    renderCharts() {
        const { sales, receivables } = this.state.data;
        if (sales && this.salesCanvas.el) {
            this.charts.push(this.renderSalesChart(sales));
        }
        if (receivables && this.agingCanvas.el) {
            this.charts.push(this.renderAgingChart(receivables));
        }
    }

    baseOptions() {
        return {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            interaction: { mode: "index", intersect: false },
            scales: {
                x: { grid: { display: false }, border: { color: GRID }, ticks: { color: TEXT_SECONDARY } },
                y: {
                    beginAtZero: true,
                    grid: { color: GRID },
                    border: { display: false },
                    ticks: { color: TEXT_SECONDARY, maxTicksLimit: 5, callback: (v) => this.money(v, { compact: true }) },
                },
            },
        };
    }

    renderSalesChart(sales) {
        const series = this.salesSeries;
        const last = series.length - 1;
        const options = this.baseOptions();
        options.scales.x.stacked = true;
        options.scales.y.stacked = true;
        options.plugins = {
            legend: { position: "top", align: "start", labels: { usePointStyle: true, pointStyle: "rectRounded", color: TEXT_SECONDARY } },
            tooltip: {
                callbacks: {
                    label: (ctx) => ` ${ctx.dataset.label}: ${this.money(ctx.parsed.y)}`,
                    footer: (items) => `Total: ${this.money(items.reduce((sum, i) => sum + i.parsed.y, 0))}`,
                },
            },
        };
        options.onClick = (event, elements, chart) => {
            const hit = chart.getElementsAtEventForMode(event, "nearest", { intersect: true }, false)[0];
            if (hit) {
                this.openSales({ series: series[hit.datasetIndex], month: sales.months[hit.index] });
            }
        };
        return new Chart(this.salesCanvas.el, {
            type: "bar",
            data: {
                labels: sales.months.map((m) => this.monthLabel(m)),
                datasets: series.map((s, i) => ({
                    label: s.name,
                    data: s.values,
                    backgroundColor: s.color,
                    // 2px surface gap between stacked segments; rounded only at the top end.
                    borderColor: SURFACE,
                    borderWidth: { top: 2, bottom: 0, left: 0, right: 0 },
                    borderRadius: i === last ? { topLeft: 4, topRight: 4 } : 0,
                    borderSkipped: false,
                    maxBarThickness: 32,
                })),
            },
            options,
        });
    }

    renderAgingChart(receivables) {
        const buckets = receivables.buckets;
        const options = this.baseOptions();
        options.interaction = { mode: "nearest", intersect: false, axis: "x" };
        options.plugins = {
            legend: { display: false }, // a single series: the title already names it
            tooltip: {
                callbacks: {
                    label: (ctx) => ` ${this.money(ctx.parsed.y)} · ${buckets[ctx.dataIndex].count} documento(s)`,
                },
            },
        };
        options.onClick = (event, elements) => {
            if (elements.length) {
                this.openReceivables({ bucket: buckets[elements[0].index].key });
            }
        };
        return new Chart(this.agingCanvas.el, {
            type: "bar",
            data: {
                labels: buckets.map((b) => b.label),
                datasets: [{
                    label: "Saldo",
                    data: buckets.map((b) => b.amount),
                    backgroundColor: SEQUENTIAL,
                    borderRadius: 4,
                    borderSkipped: "bottom",
                    maxBarThickness: 48,
                }],
            },
            options,
        });
    }

    // ------------------------------------------------------------------ detail
    openSales({ series = null, month = null } = {}) {
        const domain = [["date", ">=", this.state.data.sales.first_month]];
        let name = "Ventas por sucursal";
        if (series) {
            if (series.others) {
                domain.push(["team_id", "in", series.others.filter((id) => id)]);
            } else {
                domain.push(["team_id", "=", series.id || false]);
            }
            name = `Ventas: ${series.name}`;
        }
        if (month) {
            const [year, m] = month.split("-").map(Number);
            const next = m === 12 ? `${year + 1}-01-01` : `${year}-${String(m + 1).padStart(2, "0")}-01`;
            domain.push(["date", ">=", `${month}-01`], ["date", "<", next]);
            name += ` (${this.monthLabel(month)})`;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: "business.sales.report",
            views: [[false, "pivot"], [false, "graph"], [false, "list"]],
            domain,
            context: { pivot_measures: ["amount", "order_count"] },
        });
    }

    openReceivables({ bucket = null, overdueOnly = false, source = null, partnerId = null } = {}) {
        const domain = [];
        if (bucket) {
            domain.push(["bucket", "=", bucket]);
        }
        if (overdueOnly) {
            domain.push(["days_overdue", ">", 0]);
        }
        if (source) {
            domain.push(["source", "=", source]);
        }
        if (partnerId) {
            domain.push(["partner_id", "=", partnerId]);
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Cuentas por cobrar",
            res_model: "business.receivable.report",
            views: [[false, "list"], [false, "pivot"], [false, "graph"]],
            domain,
        });
    }
}

registry.category("actions").add("business_dashboard.dashboard", BusinessDashboard);
