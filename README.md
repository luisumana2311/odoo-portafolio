# Odoo 19 para una empresa de leasing de vehículos

Implementación de Odoo 19 Community para una empresa ficticia del sector automotriz que vende,
arrienda, financia y da mantenimiento a vehículos. Incluye módulos propios en Python, integraciones
por API, contabilidad de las cuotas, taller con repuestos, consultas SQL sobre PostgreSQL, un tablero
para gerencia, seguridad (doble factor, altas y bajas, respaldos probados) y un
[manual de usuario](docs/manual_usuario.md). Todo corre en local con un solo
`docker compose up`.

![Tablero de ventas por sucursal y cuentas por cobrar](docs/img/dashboard_ventas_cobros.jpg)

## Qué hay aquí

| Pieza | Qué resuelve | Cómo |
|---|---|---|
| [Contratos de leasing](#módulo-fleet_leasing-contratos-de-leasing-de-vehículos) | Prima, cuotas mensuales y opción de compra sobre los vehículos de Flota | Módulo propio: modelos, vistas, seguridad, secuencias |
| [Facturación de cuotas](#facturación-de-cuotas-conciliada-con-contabilidad) | Cada cuota es una factura real y el pago en contabilidad la marca pagada | Facturación automática diaria, estado de la cuota calculado desde la factura |
| [Recordatorios de pago](#módulo-fleet_leasing-contratos-de-leasing-de-vehículos) | Avisar antes y después del vencimiento, y asignar la llamada de cobro | Acción planificada diaria, plantilla de correo, actividades |
| [Avisos por WhatsApp](#integración-avisos-de-pago-por-whatsapp-business-cloud-api) | El mismo aviso por WhatsApp, solo a quien lo aceptó | API REST de WhatsApp Business Cloud, en un módulo aparte |
| [Formulario web → CRM](#integración-formulario-web--lead-en-el-crm-xml-rpc) | Las solicitudes de cotización llegan al CRM sin digitarlas | App Flask que crea leads por XML-RPC con una API key |
| [Asignación de leads](#asignación-de-leads-por-marca-y-sucursal) | Cada lead llega al vendedor correcto según marca y sucursal, repartiendo la carga | Módulo de reglas + campos de marca, sucursal y UTM en el formulario |
| [Taller y mantenimiento](#taller-repuestos-y-mantenimiento-preventivo) | Órdenes de taller por vehículo, repuestos de inventario y alertas de mantenimiento | Extiende Reparaciones e Inventario; acción planificada diaria |
| [Tablero](#tablero-de-ventas-y-cuentas-por-cobrar) | Ventas por sucursal y antigüedad de lo que se debe, en una pantalla | Reportes SQL + componente OWL con Chart.js |
| [Usuarios y permisos](#usuarios-roles-y-permisos) | Cada puesto ve solo lo que necesita | Grupos, permisos por modelo y reglas de registro |
| [Seguridad y respaldos](#seguridad-doble-factor-altas-y-bajas-y-respaldos) | Doble factor, bajas que cierran todos los accesos, respaldos que se prueban restaurando | Módulo de altas y bajas + scripts de respaldo y verificación |
| [Consultas SQL](#consultas-sql-sobre-la-base-de-odoo) | Preguntas de negocio respondidas directo en la base | CTE, funciones de ventana, `GROUPING SETS` |

**Tecnologías**: Odoo 19 (ORM, vistas XML, OWL, seguridad; CRM, Ventas, Contabilidad, Flota,
Inventario y Reparaciones), Python, PostgreSQL 16, SQL, XML-RPC, API REST, Flask, Docker Compose,
pytest, Bash, Git.

**Pruebas**: 109 automatizadas. 70 en Odoo (31 de leasing y facturación, 10 de WhatsApp, 9 del
tablero, 7 de asignación de leads, 8 de taller y 5 de altas y bajas), 32 del formulario web (una de
punta a punta contra el Odoo real) y 7 del simulador de WhatsApp. Además, la verificación de
respaldos restaura y compara cada respaldo.

**Decisiones que vale la pena mirar**
- La integración usa un usuario técnico con permisos mínimos y una API key con vencimiento, nunca
  una contraseña. Toda la comunicación con Odoo está en una sola clase, así que migrar del XML-RPC
  obsoleto a la API JSON-2 toca un solo archivo.
- WhatsApp es un módulo aparte que extiende los recordatorios sin modificarlos. Si Meta falla, el
  correo sale igual.
- Una consulta de cuentas por cobrar daba US$268 429 en vez de US$101 373, porque sumaba notas de
  crédito como deuda. Se corrigió usando el saldo con signo, como el reporte de Odoo
  ([detalle](#consultas-sql-sobre-la-base-de-odoo)).
- Los reportes SQL del tablero declaran sus dependencias, para que no muestren datos viejos dentro
  de la misma operación.
- Una cuota facturada no se marca pagada a mano: su estado lo calcula Odoo desde la factura, así que
  leasing y contabilidad nunca se contradicen. El tablero la cuenta una sola vez.
- Un respaldo solo cuenta si se restauró. La verificación encontró dos fallas propias antes de darla
  por buena: comparaba solo una tabla (un `docker exec` se comía la lista) y dejaba bases temporales
  sin borrar.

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
- Simulador de WhatsApp Cloud API: http://localhost:8001
- Mailpit: http://localhost:8025, bandeja que atrapa todos los correos que envía Odoo (no salen a internet)

La primera vez, Odoo muestra el gestor de bases de datos: crea una base (p. ej. `demo`)
con datos de ejemplo. La contraseña maestra está en `config/odoo.conf` (`admin_passwd`).

Luego instala los módulos propios (sus dependencias de Odoo se instalan solas):

```bash
docker compose run --rm odoo odoo -d demo -i fleet_leasing,fleet_leasing_whatsapp,crm_lead_routing,fleet_workshop,business_dashboard,user_lifecycle --stop-after-init
docker compose restart odoo
```

Y para correr todas las pruebas de Odoo:

```bash
docker compose run --rm odoo odoo -d demo -u fleet_leasing,fleet_leasing_whatsapp,crm_lead_routing,fleet_workshop,business_dashboard,user_lifecycle --test-tags /fleet_leasing,/fleet_leasing_whatsapp,/crm_lead_routing,/fleet_workshop,/business_dashboard,/user_lifecycle --stop-after-init
```

## Estructura

```
docker-compose.yml   # servicios db + odoo + lead-form + whatsapp-mock + mailpit
config/odoo.conf     # configuración del servidor Odoo
addons/              # módulos propios (montados en /mnt/extra-addons)
  fleet_leasing/           contratos, cuotas, facturación y recordatorios
  fleet_leasing_whatsapp/  avisos por WhatsApp
  crm_lead_routing/        asignación de leads por marca y sucursal
  fleet_workshop/          taller, repuestos y mantenimiento preventivo
  business_dashboard/      tablero de ventas y cuentas por cobrar
  user_lifecycle/          altas, bajas y doble factor
integrations/        # aplicaciones externas que hablan con Odoo por API
scripts/backup/      # respaldo y verificación de restauración
docs/                # manual de usuario y capturas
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

### Facturación de cuotas conciliada con contabilidad

Cada cuota se convierte en una factura de cliente (producto *Cuota de leasing* u *Opción de compra*),
con el vencimiento de la cuota:
- Una acción planificada diaria factura lo que vence en los próximos 10 días
  (`fleet_leasing.invoice_days_before`). Cobros también puede facturar a mano con **Facturar**.
- El estado de una cuota facturada lo decide la contabilidad: queda **pagada** cuando la factura se
  paga, y vuelve a **pendiente** si una nota de crédito revierte la factura; entonces se puede facturar
  de nuevo. Registrar el pago desde la cuota abre el pago de la factura, para que quede conciliado.
- El contrato tiene un botón con sus facturas, y cada factura sabe de qué cuota viene.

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

## Integración: avisos de pago por WhatsApp (Business Cloud API)

El módulo [`addons/fleet_leasing_whatsapp`](addons/fleet_leasing_whatsapp) extiende los recordatorios
de pago: cada vez que sale el correo, sale también un WhatsApp con una **plantilla aprobada** de la
WhatsApp Business Cloud API de Meta. Es un módulo aparte que depende de `fleet_leasing`, así que se
puede instalar o no sin tocar el de leasing.

| Mensaje recibido (simulador) | Registro de avisos en Odoo |
|---|---|
| ![WhatsApp recibido](docs/img/whatsapp_simulador.jpg) | ![Registro de envíos](docs/img/whatsapp_registro.jpg) |

**Cómo funciona**
- Solo escribe a clientes con **"Acepta WhatsApp"** marcado en su ficha: Meta exige consentimiento
  para mensajes iniciados por la empresa.
- Normaliza el teléfono al formato de Meta: `8888-1234` → `50688881234` (Costa Rica por defecto).
- Usa una plantilla para cuotas por vencer y otra para vencidas, con 5 parámetros (cliente, cuota,
  contrato, monto, fecha). Fuera de la ventana de 24 horas Meta solo permite plantillas.
- Registra cada intento en *Leasing → Avisos por WhatsApp*: enviado (con el `wamid` de Meta),
  fallido (con el código de error) u omitido (sin permiso o sin número válido), y lo anota en el
  historial del contrato.
- Si WhatsApp falla o no responde (timeout de 10 s), el correo sale igual y la acción diaria sigue
  con las demás cuotas.

**Simulador local** ([`integrations/whatsapp_mock`](integrations/whatsapp_mock)): no hay cuenta de
Meta, así que un servicio Flask imita el endpoint `POST /{version}/{phone_number_id}/messages`:
valida el token, el número, que la plantilla exista y el número de parámetros, y responde con el
mismo formato de éxito y de error que Meta (por ejemplo, código 131026 para un número sin WhatsApp,
que simula con los terminados en `0000`).

**Pasar a producción** (en *Ajustes → Técnico → Parámetros del sistema*):

| Parámetro | Valor |
|---|---|
| `fleet_leasing_whatsapp.api_url` | `https://graph.facebook.com/v23.0` |
| `fleet_leasing_whatsapp.phone_number_id` | ID del número de la empresa en Meta |
| `fleet_leasing_whatsapp.access_token` | token de un usuario del sistema de Meta |

Y registrar en Meta las dos plantillas, en español (`es`), categoría *Utility*:

- `recordatorio_pago_leasing`: *Hola {{1}}, le recordamos que la cuota {{2}} de su contrato de
  leasing {{3}} por {{4}} vence el {{5}}. Si ya pagó, ignore este mensaje.*
- `cuota_vencida_leasing`: *Hola {{1}}, la cuota {{2}} de su contrato de leasing {{3}} por {{4}}
  venció el {{5}} y está pendiente de pago. Si ya pagó, por favor envíenos el comprobante.*

**Pruebas**: 10 en Odoo (con la llamada HTTP simulada): formato del número, contenido exacto de la
petición, plantilla según el caso, que el correo siga saliendo, omisiones, errores de Meta y de red,
configuración incompleta y permisos de cobros. Y 7 del simulador.

## Tablero de ventas y cuentas por cobrar

El módulo [`addons/business_dashboard`](addons/business_dashboard) añade el menú **Tablero** con
una pantalla para gerencia: ventas por sucursal y antigüedad de las cuentas por cobrar, incluidas
las cuotas de leasing. Lo ven los gerentes de ventas y el equipo de facturación; cada uno ve solo
la parte a la que tiene acceso.

| Tablero | Detalle al hacer clic en "1-30 días" |
|---|---|
| ![Tablero de ventas y cobros](docs/img/dashboard_ventas_cobros.jpg) | ![Detalle de cuentas por cobrar](docs/img/dashboard_detalle_cobros.jpg) |

**Qué muestra**
- Indicadores: ventas del mes (con la variación contra el mes anterior), ventas del año, saldo por
  cobrar, saldo vencido y cuotas de leasing vencidas.
- Ventas confirmadas sin impuestos de los últimos 12 meses, apiladas por sucursal (en Odoo, cada
  sucursal es un equipo de ventas). Más de 8 sucursales se agrupan en "Otras".
- Antigüedad del saldo: al día, 1-30, 31-60, 61-90 y más de 90 días, más los 5 clientes con más
  saldo vencido.
- Cada gráfico lleva su tabla con las cifras exactas, y todo es clicable: una barra, un indicador o
  un cliente abren la lista filtrada, que se puede pasar a tabla dinámica o exportar a Excel.

**Cómo está hecho**
- Dos modelos de reporte de solo lectura (`_auto = False`) sobre una consulta SQL:
  `business.sales.report` (pedidos confirmados, convertidos a la moneda de la compañía) y
  `business.receivable.report`, que une las facturas y notas de crédito pendientes con las cuotas
  de leasing vencidas o que vencen en los próximos 30 días.
- Los modelos declaran `_depends`, así Odoo guarda los cambios pendientes antes de consultar y el
  reporte nunca muestra datos desactualizados dentro de la misma operación.
- La pantalla es un componente OWL con Chart.js (el que ya trae Odoo). Los colores siguen una paleta
  validada para daltonismo.
- Reglas multicompañía: cada usuario ve solo los datos de sus compañías.

**Pruebas**: 8, que cubren solo pedidos confirmados, ventas por sucursal, tramos de antigüedad,
notas de crédito, facturas pagadas, cuotas de leasing y permisos por rol.

## Asignación de leads por marca y sucursal

El módulo [`addons/crm_lead_routing`](addons/crm_lead_routing) reparte los leads como lo haría un
grupo multimarca: cada **regla** dice qué marcas y qué sucursales cubre, a qué equipo van y entre qué
vendedores se reparten (*CRM → Configuración → Asignación por marca y sucursal*).

- Al crearse un lead sin vendedor, gana la primera regla que coincida con su **marca de interés** y la
  **sucursal** que eligió el cliente. El lead va al vendedor de esa regla con **menos oportunidades
  abiertas** y queda una nota con el porqué.
- Corre con permisos de sistema solo para contar la carga, así que funciona igual cuando el lead lo
  crea el usuario técnico del formulario web.
- El formulario web ahora pregunta marca y sucursal (opcionales) y guarda la **campaña** del anuncio
  (`utm_source`, `utm_medium`, `utm_campaign`). Si la campaña no existe en Odoo, la crea, así los
  anuncios nuevos aparecen en los reportes sin configurarlos antes.

**Pruebas**: 7 en Odoo (prioridad de reglas, marca contra sucursal, reparto por carga, empates, leads
ya asignados, sin regla, creación por API) y 6 nuevas en el formulario, incluida la de punta a punta:
un lead de BMW desde una campaña de Facebook llega a *Sucursal Escazú* con su vendedor.

## Taller, repuestos y mantenimiento preventivo

El módulo [`addons/fleet_workshop`](addons/fleet_workshop) une **Reparaciones** e **Inventario** de
Odoo con Flota:

- Cada orden de taller es de un **vehículo**, con su kilometraje de ingreso. Los **repuestos** salen
  del inventario.
- Al terminarla queda registrada como **servicio del vehículo** con el costo de los repuestos, así el
  costo por vehículo (ver `sql/06_costo_de_flota.sql`) incluye el taller.
- **Plan de mantenimiento** por vehículo: cada X km o Y meses, lo que llegue primero. Estado *al día*,
  *próximo* o *vencido*, y un mantenimiento preventivo terminado reinicia el plan.
- **Alerta diaria**: tarea para el encargado de flota y correo al **cliente de leasing** (o al
  conductor), una vez por ciclo.

**Pruebas**: 8 (próximo mantenimiento por fecha y por km, estados, reinicio del plan, costo en Flota,
salida de inventario, reparación sin reinicio, alerta única y destinatario de leasing).

## Seguridad: doble factor, altas y bajas, y respaldos

**Doble factor obligatorio** para empleados (`auth_totp.policy = employee_required`): quien no use una
app autenticadora recibe un código por correo al entrar. Las API keys de las integraciones no se ven
afectadas.

**Altas y bajas** ([`addons/user_lifecycle`](addons/user_lifecycle), en *Ajustes → Usuarios y compañías
→ Altas y bajas*):
- **Alta** desde una **plantilla de rol** (vendedor, gerente, cobros, flota, taller): la persona recibe un
  correo para elegir su propia contraseña.
- **Baja** en un paso: sus leads abiertos, tareas y contratos pasan a un reemplazo, sus **API keys se
  revocan**, el usuario se archiva (Odoo incluye `active` en el token de sesión, así que **sus sesiones
  abiertas se cierran**) y queda constancia en su ficha.

**Respaldos probados** ([`scripts/backup`](scripts/backup)):

```bash
scripts/backup/backup.sh demo 14      # base de datos + adjuntos + manifiesto con conteos; conserva 14 días
scripts/backup/restore_check.sh       # restaura el último en una base temporal, compara y la borra
```

```
Probando demo_20261209_092323 en la base temporal 'restore_check_1796829863'...
  ok    adjuntos (filestore)         751
  ok    res_partner                  49
  ok    crm_lead                     48
  ...
  ok    fleet_leasing_installment    86
  ok    usuario administrador        admin
Restauración verificada.
```

Si algo no cuadra termina con error, así que sirve como tarea programada que avise.

**Pruebas**: 5 (política de doble factor, alta con grupos e invitación, correo duplicado, baja completa
con reasignación, revocación y cierre de sesiones, y protecciones contra darse de baja a uno mismo o al
administrador).

## Manual de usuario

[`docs/manual_usuario.md`](docs/manual_usuario.md): guía por puesto (ventas, flota, cobros, taller y
administración), paso a paso.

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

## Siguientes pasos
- Migrar el formulario web de XML-RPC a la API JSON-2 (XML-RPC se elimina en Odoo 22).
- Conectar una cuenta real de WhatsApp Business: solo cambian los parámetros del sistema.
- Desplegar en la nube (por ejemplo, una VM con Docker Compose detrás de un proxy con HTTPS) y
  copiar los respaldos a un almacenamiento externo.
