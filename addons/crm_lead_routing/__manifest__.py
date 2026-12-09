{
    "name": "CRM Lead Routing",
    "summary": "Asigna leads por marca y sucursal al vendedor con menos carga",
    "description": """
Reglas de asignación de leads para un grupo automotriz multimarca: cada regla
dice qué marcas y qué sucursales cubre, a qué equipo van y entre qué vendedores
se reparten. El lead entra al vendedor con menos oportunidades abiertas.
""",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["crm", "fleet"],
    "data": [
        "security/ir.model.access.csv",
        "views/crm_lead_routing_rule_views.xml",
        "views/crm_lead_views.xml",
    ],
    "demo": [
        "demo/crm_lead_routing_demo.xml",
    ],
    "installable": True,
}
