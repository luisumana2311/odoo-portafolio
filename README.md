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
