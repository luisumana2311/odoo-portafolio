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
- Formulario web de leasing: http://localhost:5000 (necesita la API key, ver abajo)
- Mailpit: http://localhost:8025, bandeja que atrapa todos los correos que envía Odoo (no salen a internet)

La primera vez, Odoo muestra el gestor de bases de datos: crea una base (p. ej. `demo`)
con datos de ejemplo. La contraseña maestra está en `config/odoo.conf` (`admin_passwd`).

## Estructura

```
docker-compose.yml   # servicios db + odoo + lead-form + mailpit
config/odoo.conf     # configuración del servidor Odoo
addons/              # módulos propios (montados en /mnt/extra-addons)
integrations/        # aplicaciones externas que hablan con Odoo por API
```

## Módulo `fleet_leasing`: contratos de leasing de vehículos

Módulo propio en [`addons/fleet_leasing`](addons/fleet_leasing) que agrega a Flota los contratos de
arrendamiento financiero: el cliente da una prima, paga cuotas mensuales y al final puede ejercer
la opción de compra (valor residual).

![Contrato de leasing](docs/img/leasing_formulario.jpg)

**Qué hace**
- Calcula la cuota mensual con la fórmula de amortización (sistema francés) restando el valor
  presente del residual: `C = (P − R/(1+i)^n) · i / (1 − (1+i)^−n)`.
- Al activar el contrato genera el plan de cuotas, con el valor residual como última cuota.
- Lleva pagado, saldo, próximo vencimiento y cuotas vencidas; la lista marca en rojo los contratos atrasados.
- Validaciones: montos coherentes, un solo contrato vigente por vehículo, no se borra un contrato activo.
- Botón inteligente "Leasing" en la ficha del vehículo, chatter con historial de cambios, referencia
  automática `LEA/2026/0001`.

**Recordatorios de pago automáticos**

Una acción planificada (`ir.cron`) corre todos los días y:
- avisa al cliente por correo **3 días antes** de que venza una cuota;
- avisa cuando una cuota **vence**, y repite el aviso **cada 7 días** mientras siga sin pagarse;
- crea una **tarea de llamada** para el responsable del contrato, sin duplicarla si ya hay una abierta;
- deja cada correo en el historial del contrato; si el cliente no tiene correo, lo anota ahí.

Los días se ajustan sin tocar código en *Ajustes → Técnico → Parámetros del sistema*
(`fleet_leasing.reminder_days_before`, `fleet_leasing.overdue_reminder_interval`). Cobros también
puede enviar el aviso a mano desde *Cuotas por cobrar → Enviar recordatorio*.

| Correo recibido (Mailpit) | Historial del contrato |
|---|---|
| ![Correo de cuota vencida](docs/img/recordatorio_correo.jpg) | ![Tarea y correo en el contrato](docs/img/recordatorio_historial.jpg) |

**Permisos por rol** (con los grupos que ya trae Odoo)

| Grupo | Contratos | Cuotas | Vehículos |
|---|---|---|---|
| Flota: usuario | leer, crear, editar | leer, crear, editar | (lo da Flota) |
| Flota: administrador | todo | todo | (lo da Flota) |
| Facturación (cobros) | solo leer | leer, registrar pagos y enviar avisos | solo leer |

Además, una regla por compañía para entornos multiempresa.

**Pruebas**: 23 pruebas unitarias en [`tests/`](addons/fleet_leasing/tests/) cubren el cálculo de
la cuota (contra un valor conocido y contra la fórmula de valor presente), el plan de cuotas,
saldos, vencimientos, validaciones, permisos del rol de cobros, que las acciones se puedan llamar
por XML-RPC y los recordatorios: a quién se avisa, que no se repitan antes de tiempo, la tarea de
seguimiento y el caso del cliente sin correo.

```bash
docker compose run --rm odoo odoo -d demo -u fleet_leasing --test-tags /fleet_leasing --stop-after-init
```

| Plan de cuotas | Cuotas por cobrar (vista de cobros) |
|---|---|
| ![Plan de cuotas](docs/img/leasing_plan_cuotas.jpg) | ![Cuotas por cobrar](docs/img/leasing_cuotas_por_cobrar.jpg) |

**Estructura**

```
fleet_leasing/
├── __manifest__.py
├── models/       contrato, cuota, y herencia de fleet.vehicle
├── views/        lista, formulario, búsqueda, menús, botón en el vehículo
├── security/     permisos por grupo (CSV) y regla multicompañía
├── data/         secuencia, plantilla de correo y acción planificada
├── demo/         3 contratos de ejemplo (uno con una cuota vencida)
└── tests/
```

## Integración: formulario web → lead en el CRM (XML-RPC)

[`integrations/lead_form`](integrations/lead_form) es una aplicación Flask aparte (su propio
contenedor) con un formulario público para cotizar un leasing. Cada envío crea un **lead** en el
CRM de Odoo por XML-RPC.

| Formulario | Lead creado en Odoo |
|---|---|
| ![Formulario](docs/img/formulario_web.jpg) | ![Lead en el CRM](docs/img/formulario_lead_en_crm.jpg) |

**Cómo funciona**
- Valida en el servidor (correo, teléfono, cantidad, plazo, monto, consentimiento) y, si algo falla,
  muestra el error junto al campo sin perder lo escrito.
- Crea el lead con equipo de ventas, etiqueta *Leasing*, fuente *Formulario web leasing*, ingreso
  esperado (precio × cantidad) y sin vendedor asignado, para que lo reparta el equipo.
- Si el correo ya es de un cliente, lo vincula. Si la misma persona ya tiene un lead abierto de los
  últimos 7 días, no crea otro: agrega la nueva solicitud como nota en el existente.
- Si Odoo no responde, el usuario ve un mensaje amable (HTTP 503) y el error queda en el log.
- Antispam con *honeypot*; el texto del usuario se escapa antes de guardarlo como HTML.

**Seguridad de la conexión**: usa un usuario técnico (`api.formulario@demo.local`) con solo el
permiso de ventas que necesita, y se autentica con una **API key** con vencimiento, no con
contraseña. La crea [`scripts/odoo_shell/create_api_user.py`](scripts/odoo_shell/create_api_user.py):

```bash
docker compose exec -T odoo sh -c 'odoo shell -d demo --no-http --db_host "$HOST" --db_user "$USER" --db_password "$PASSWORD"'   < scripts/odoo_shell/create_api_user.py     # imprime la key una vez: copiarla a .env como ODOO_API_KEY
docker compose up -d lead-form
```

**Pruebas**: 26 con pytest. La lógica se prueba contra un Odoo simulado (validación, datos del lead,
duplicados, escape de HTML, errores) y una prueba de punta a punta crea un lead en el Odoo real,
comprueba que un segundo envío no lo duplica y lo archiva.

```bash
docker compose run --rm --user root -e ODOO_INTEGRATION=1 lead-form   sh -c "pip install -q -r requirements-dev.txt && pytest"
```

> **Nota:** Odoo 19 marca `/xmlrpc` como obsoleto y lo eliminará en Odoo 22; el reemplazo es la API
> JSON-2. Toda la comunicación con Odoo está en [`odoo_client.py`](integrations/lead_form/odoo_client.py),
> así que migrar implica cambiar solo esa clase.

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
cobros@demo.local         | no access |           20 |                       28 |         5
flota@demo.local          | no access |    no access |                no access |         5
```

Lo que muestra:
- **Reglas de registro**: el vendedor ve 18 leads, los 5 asignados a él más los 13 sin asignar;
  no ve los de otros vendedores. El gerente ve todos.
- **Permisos de acceso por modelo**: flota no puede abrir ventas ni facturas, y ventas no puede abrir flota.
  Cobros ve los vehículos (solo lectura) porque lo necesita para gestionar las cuotas de leasing.
- Cobros puede leer y modificar pedidos de venta (no crearlos): Odoo lo da al grupo
  *Invoicing* para poder facturarlos. Se comprobó en `ir_model_access`.

## Consultas SQL sobre la base de Odoo

En [`sql/`](sql/) hay consultas que responden preguntas de negocio directamente sobre PostgreSQL.
Cada archivo explica al inicio la pregunta y los conceptos SQL que usa.

```bash
docker compose exec -T db psql -U odoo -d demo < sql/04_cuentas_por_cobrar_antiguedad.sql
```

| Archivo | Pregunta | SQL que practica |
|---|---|---|
| `01_ventas_por_vendedor` | ¿Cuánto vendió cada vendedor y qué % del total? | JOIN de 3 tablas, GROUP BY, ventana sobre un agregado |
| `02_ventas_por_equipo_y_mes` | Ventas confirmadas vs. cotizaciones por equipo y mes | `date_trunc`, `FILTER`, campos JSONB traducibles |
| `03_pipeline_por_etapa` | Embudo de CRM: monto esperado y ponderado | LEFT JOIN con condiciones en el `ON` |
| `04_cuentas_por_cobrar_antiguedad` | ¿Cuánto debe cada cliente y qué tan vencido? | CTE, rangos con `FILTER`, `GROUPING SETS` para el total |
| `05_top_productos` | Top 10 productos y % acumulado | `RANK()`, `SUM() OVER (ORDER BY …)` |
| `06_costo_de_flota` | Costo por vehículo (servicios + contratos) | Agregar antes de unir para evitar el *fan-out* |
| `07_clientes_pareto` | ¿Qué clientes concentran el 80 % de la facturación? | Total acumulado, `NTILE`, CASE sobre ventanas |

Cosas del modelo de datos de Odoo que salieron al escribirlas:
- El nombre de un usuario está en `res_partner` (`res_users.partner_id`), no en `res_users`.
- Los campos traducibles (`crm_stage.name`, `product_template.name`, …) son JSONB: `name->>'en_US'`.
- Las oportunidades perdidas no se borran: quedan con `active = false`.
- La primera versión de la consulta de antigüedad daba US$268 429 por cobrar; la correcta es
  US$101 373. Había notas de crédito publicadas pero sin conciliar con su factura, y
  `amount_residual` (siempre positivo) las sumaba como deuda. Con `amount_residual_signed`
  se restan, igual que en el reporte de Odoo.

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
