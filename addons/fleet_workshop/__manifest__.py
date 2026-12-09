{
    "name": "Fleet Workshop",
    "summary": "Taller y repuestos ligados a Flota, con alertas de mantenimiento preventivo",
    "description": """
Une el módulo de Reparaciones (taller y repuestos de Inventario) con Flota:
cada orden de reparación es de un vehículo, al terminarla queda como servicio
con su costo, y un plan de mantenimiento por kilometraje o por meses genera
alertas diarias para el encargado de flota y para el cliente.
""",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Fleet",
    "author": "Luis Mariano Umaña Araya",
    "license": "LGPL-3",
    "depends": ["fleet", "repair", "fleet_leasing"],
    "data": [
        "security/ir.model.access.csv",
        "data/fleet_workshop_data.xml",
        "views/fleet_vehicle_views.xml",
        "views/repair_order_views.xml",
    ],
    "demo": [
        "demo/fleet_workshop_demo.xml",
    ],
    "installable": True,
}
