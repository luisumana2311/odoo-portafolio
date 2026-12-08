{
    "name": "Tablero de ventas y cobros",
    "summary": "Ventas por sucursal y antigüedad de cuentas por cobrar (facturas y cuotas de leasing)",
    "description": """
Tablero con indicadores y gráficos de ventas por sucursal (equipo de ventas) y de cuentas
por cobrar por antigüedad, que suma facturas de clientes y cuotas de leasing pendientes.
Cada gráfico abre su detalle en vistas pivote y gráfico sobre modelos de reporte SQL.
""",
    "version": "19.0.1.0.0",
    "category": "Sales",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["sale_management", "account", "fleet_leasing"],
    "data": [
        "security/business_dashboard_security.xml",
        "security/ir.model.access.csv",
        "views/sales_report_views.xml",
        "views/receivable_report_views.xml",
        "views/dashboard_menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "business_dashboard/static/src/**/*",
        ],
    },
    "application": True,
    "installable": True,
}
