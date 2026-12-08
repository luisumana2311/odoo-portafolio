{
    "name": "Fleet Leasing - WhatsApp",
    "summary": "Avisos de pago de leasing por WhatsApp Business Cloud API",
    "description": """
Envía los recordatorios de pago de fleet_leasing también por WhatsApp, con plantillas
aprobadas de la WhatsApp Business Cloud API (Meta). Solo a clientes que aceptaron recibir
mensajes, y deja registro de cada envío (enviado, fallido u omitido y por qué).
""",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Fleet",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["fleet_leasing"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.model.access.csv",
        "data/ir_config_parameter_data.xml",
        "views/whatsapp_message_views.xml",
        "views/res_partner_views.xml",
    ],
    "demo": [
        "demo/res_partner_demo.xml",
    ],
    "installable": True,
}
