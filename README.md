# Odoo 19 – Portafolio

Entorno local de Odoo 19 Community + PostgreSQL 16 con Docker, usado para practicar
desarrollo de módulos, consultas SQL e integraciones por API (XML-RPC / JSON-RPC).

## Requisitos
- Docker Desktop

## Arranque

```bash
cp .env.example .env        # ajusta credenciales si quieres
docker compose up -d
```

- Odoo: http://localhost:8069
- PostgreSQL: `localhost:5432` (usuario/clave según `.env`)

La primera vez, Odoo muestra el gestor de bases de datos: crea una base (p. ej. `demo`)
con datos de ejemplo. La contraseña maestra está en `config/odoo.conf` (`admin_passwd`).

## Estructura

```
docker-compose.yml   # servicios db + odoo
config/odoo.conf     # configuración del servidor Odoo
addons/              # módulos propios (montados en /mnt/extra-addons)
```

## Usuarios, roles y permisos

[`scripts/setup_users.py`](scripts/setup_users.py) crea por XML-RPC cuatro usuarios de prueba,
uno por puesto típico de una empresa automotriz / de flotas, y verifica qué ve cada uno.
Se puede volver a correr: si el usuario existe, solo actualiza sus grupos.

```bash
python scripts/setup_users.py   # lee la configuración de .env
```

| Usuario | Rol | Grupos |
|---|---|---|
| `vendedor@demo.local` | Vendedor | Ventas: *User: Own Documents Only* |
| `gerente.ventas@demo.local` | Gerente de ventas | Ventas: *Administrator* |
| `cobros@demo.local` | Facturación / cuentas por cobrar | Facturación: *Invoicing* |
| `flota@demo.local` | Encargado de flota | Flota: *Administrator* |

Resultado (registros visibles por modelo en la base `demo`):

```
user                      |     Leads | Sales orders | Invoices/journal entries |  Vehicles
admin                     |        39 |           20 |                       56 |         5
vendedor@demo.local       |        18 |            0 |                        4 | no access
gerente.ventas@demo.local |        39 |           20 |                       13 | no access
cobros@demo.local         | no access |           20 |                       28 | no access
flota@demo.local          | no access |    no access |                no access |         5
```

Lo que muestra:
- **Reglas de registro**: el vendedor ve 18 leads, los 5 asignados a él más los 13 sin asignar;
  no ve los de otros vendedores. El gerente ve todos.
- **Permisos de acceso por modelo**: flota no puede abrir ventas ni facturas, y ventas no puede abrir flota.
- Cobros puede leer y modificar pedidos de venta (no crearlos): Odoo lo da al grupo
  *Invoicing* para poder facturarlos. Se comprobó en `ir_model_access`.

## Comandos útiles

```bash
docker compose logs -f odoo                       # ver logs
docker compose exec db psql -U odoo -d demo       # consola SQL sobre la base demo
docker compose restart odoo                       # reiniciar tras cambios
docker compose run --rm odoo odoo -d demo -u mi_modulo --stop-after-init   # actualizar un módulo
docker compose down                               # detener (los datos quedan en volúmenes)
```

## Hoja de ruta
Ver [PLAN_ODOO.md](PLAN_ODOO.md).
