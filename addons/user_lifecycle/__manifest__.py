{
    "name": "User Lifecycle",
    "summary": "Altas por plantilla de rol, bajas seguras y doble factor obligatorio",
    "description": """
Alta: crea el usuario desde una plantilla de rol (sus grupos) y le envía la invitación.
Baja: reasigna sus leads, tareas y contratos, revoca sus API keys, cierra sus sesiones
y lo archiva, dejando constancia.
Doble factor obligatorio para empleados (código por correo si no usa app autenticadora).
""",
    "version": "19.0.1.0.0",
    "category": "Administration",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["auth_signup", "auth_totp_mail", "crm", "account", "stock", "fleet_leasing"],
    "data": [
        "security/ir.model.access.csv",
        "data/user_lifecycle_data.xml",
        "wizard/user_lifecycle_wizard_views.xml",
        "views/user_role_template_views.xml",
    ],
    "installable": True,
}
