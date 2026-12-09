{
    "name": "Fleet Leasing",
    "summary": "Contratos de leasing de vehículos con plan de cuotas",
    "description": """
Contratos de leasing (arrendamiento financiero) sobre vehículos de Flota:
cálculo de la cuota por amortización con valor residual, plan de cuotas,
control de pagos y saldos, recordatorios de pago automáticos por correo
facturación de cuotas conciliada con contabilidad y permisos por rol
(flota y cobros).
""",
    "version": "19.0.1.2.0",
    "category": "Human Resources/Fleet",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["fleet", "account", "mail"],
    "data": [
        "security/fleet_leasing_security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/product_data.xml",
        "data/mail_template_data.xml",
        "data/ir_cron_data.xml",
        "views/fleet_leasing_contract_views.xml",
        "views/fleet_leasing_installment_views.xml",
        "views/fleet_leasing_menus.xml",
    ],
    "demo": [
        "demo/fleet_leasing_demo.xml",
    ],
    "application": True,
    "installable": True,
}
