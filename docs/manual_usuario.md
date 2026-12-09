# Manual de usuario: leasing, cobros, taller y CRM

Guía para cada puesto. Cada sección dice **quién** la usa, **dónde** está en Odoo y **qué hacer paso a paso**.
Lo técnico (instalación, pruebas, parámetros) está en el [README](../README.md).

| Puesto | Secciones |
|---|---|
| Vendedor y gerente de ventas | [1. Leads y asignación](#1-leads-y-asignación-por-marca-y-sucursal), [6. Tablero](#6-tablero-de-ventas-y-cobros) |
| Flota | [2. Contratos de leasing](#2-contratos-de-leasing), [5. Mantenimiento y taller](#5-mantenimiento-preventivo-y-taller) |
| Cobros y facturación | [3. Facturación y cobro de cuotas](#3-facturación-y-cobro-de-cuotas), [4. Recordatorios](#4-recordatorios-de-pago-por-correo-y-whatsapp) |
| Taller | [5. Mantenimiento y taller](#5-mantenimiento-preventivo-y-taller) |
| Administrador de sistemas | [7. Altas y bajas de usuarios](#7-altas-y-bajas-de-usuarios), [8. Respaldos](#8-respaldos) |

---

## 1. Leads y asignación por marca y sucursal

**Quién:** vendedores (sus leads) y gerente de ventas (reglas).

Los leads llegan del formulario web de cotización o se crean a mano en **CRM**. Si un lead entra **sin
vendedor**, Odoo lo asigna solo:

1. Busca la primera regla, en orden, que coincida con la **marca de interés** y con la **sucursal** que
   eligió el cliente.
2. Lo pasa al equipo de esa regla y al vendedor de la regla con **menos oportunidades abiertas**.
3. Deja una nota en el lead: a quién se asignó y por qué regla.

**Configurar las reglas** (gerente): *CRM → Configuración → Asignación por marca y sucursal*.

- **Marcas** vacío significa cualquier marca. **Sucursales de origen** vacío significa cualquier sucursal.
- Arrastra las reglas para ordenarlas: gana la primera que coincide. Deja al final una regla general
  sin marcas ni sucursales, para que ningún lead quede sin dueño.
- El botón **Leads** de cada regla muestra lo que esa regla ha asignado.

**Leads antiguos sin asignar:** selecciónalos en la lista y usa *Acciones → Asignar por marca y sucursal*.

**Campañas:** si el cliente llega desde un anuncio con `?utm_source=facebook&utm_campaign=...`, el lead
guarda la fuente, el medio y la campaña. Los reportes del CRM pueden agruparse por ellos.

## 2. Contratos de leasing

**Quién:** flota. **Dónde:** *Leasing → Contratos*.

1. **Nuevo:** elige cliente, vehículo y responsable, y llena precio, prima, plazo, tasa anual y valor
   residual (opción de compra). La cuota mensual se calcula sola.
2. **Activar y generar cuotas:** crea el plan de pagos. El valor residual queda como última cuota. Un
   vehículo no puede tener dos contratos vigentes.
3. El contrato muestra lo pagado, el saldo y el próximo vencimiento. Si tiene cuotas vencidas, lleva una
   cinta roja.
4. **Finalizar:** solo cuando no quedan cuotas pendientes. **Cancelar:** si el contrato no sigue.

Desde la ficha del vehículo, el botón **Leasing** abre sus contratos.

## 3. Facturación y cobro de cuotas

**Quién:** cobros y facturación. **Dónde:** *Leasing → Cuotas por cobrar*.

**Las cuotas se facturan solas:** cada día Odoo factura las cuotas que vencen en los próximos 10 días.
Cada cuota genera una factura de cliente con el vencimiento de la cuota.

- Para facturar antes, selecciona las cuotas y pulsa **Facturar**. El filtro **Sin facturar** ayuda.
- El botón **Facturas** del contrato muestra todas sus facturas.

**Registrar un pago:**

- **Cuota facturada:** selecciónala y pulsa **Registrar pago**. Se abre el pago de la factura en
  contabilidad. Al conciliarse, la cuota pasa sola a **Pagada**.
- **Cuota sin facturar** (contratos antiguos): **Registrar pago** la marca pagada directamente.

**Anular un pago:**

- **Cuota facturada:** se anula en contabilidad, desde la factura. Si se emite una nota de crédito que
  revierte toda la factura, la cuota vuelve a **Pendiente** y se puede facturar de nuevo.
- **Cuota sin facturar:** **Anular pago**.

## 4. Recordatorios de pago por correo y WhatsApp

**Quién:** cobros. Funciona solo, todos los días.

- **3 días antes** del vencimiento: aviso al cliente.
- **Al día siguiente del vencimiento** y luego **cada 7 días** mientras siga sin pagar: aviso de cuota vencida, y una
  **tarea de llamada** para el responsable del contrato (una sola, aunque haya varias cuotas vencidas).
- El aviso sale por **correo** y, si el cliente tiene marcada **"Acepta WhatsApp"** en su ficha, también
  por **WhatsApp**.
- Para avisar ya, sin esperar: selecciona las cuotas en *Cuotas por cobrar* y pulsa **Enviar recordatorio**.
- Todo queda en el historial del contrato. Los WhatsApp, en *Leasing → Avisos por WhatsApp*: enviado,
  fallido (con el motivo) u omitido (sin permiso o sin número válido).

Los días se cambian en *Ajustes → Técnico → Parámetros del sistema* (ver README).

## 5. Mantenimiento preventivo y taller

**Quién:** flota y taller.

**Plan por vehículo** (*Flota → vehículo → pestaña Mantenimiento*): cada cuántos **km** y cada cuántos
**meses**. Lo que llegue primero.

- Estado: **Al día**, **Próximo** (faltan 15 días o 1 000 km) o **Vencido**. El filtro
  **Necesita mantenimiento** de la lista de vehículos muestra los que hay que agendar.
- Cada día Odoo crea una tarea para el **encargado de flota** del vehículo y avisa por correo al **cliente
  de leasing** (o al conductor si el vehículo no está en leasing). Avisa una vez por ciclo, no todos los días.

**Orden de taller** (*Reparaciones → Nueva*):

1. Elige el **vehículo**: se llenan el cliente y el kilometraje actual.
2. Marca **Mantenimiento preventivo** si lo es.
3. Agrega los **repuestos** en las líneas. Salen del inventario.
4. **Confirmar → Iniciar reparación → Terminar.**

Al terminar, la orden queda como **servicio en Flota** con el costo de los repuestos, y si era
preventivo, el plan del vehículo vuelve a empezar desde ese día y ese kilometraje. El botón **Taller**
del vehículo muestra su historial.

## 6. Tablero de ventas y cobros

**Quién:** gerente de ventas y cobros. **Dónde:** menú **Tablero**.

- Indicadores del mes y del año, ventas por sucursal (12 meses) y antigüedad de lo que se debe.
- Una cuota de leasing facturada aparece **una sola vez**, como factura de leasing.
- **Haz clic** en una barra, un indicador o un cliente para ver la lista exacta. Desde ahí se exporta a
  Excel o se pasa a tabla dinámica.

## 7. Altas y bajas de usuarios

**Quién:** administrador. **Dónde:** *Ajustes → Usuarios y compañías → Altas y bajas*.

**Alta:**

1. **Alta de usuario:** nombre, correo y **rol** (Vendedor, Gerente de ventas, Cobros y facturación,
   Encargado de flota, Taller y repuestos).
2. La persona recibe un correo para **elegir su propia contraseña**.
3. Al entrar, Odoo le exige **doble factor**: una app autenticadora o un código por correo.

Los roles se ajustan en **Plantillas de rol**: qué grupos de permisos da cada uno.

**Baja** (el mismo día que la persona se va):

1. **Baja de usuario:** elige a la persona y a su **reemplazo**. El formulario muestra cuántos leads,
   tareas, contratos y API keys tiene.
2. **Dar de baja:**
   - sus leads abiertos, tareas y contratos pasan al reemplazo (lo ganado o perdido se queda como historial);
   - sus **API keys** se revocan: cualquier integración que las use deja de funcionar al instante;
   - el usuario se **archiva**: no puede entrar y sus sesiones abiertas se cierran.
3. El detalle queda en su ficha de contacto.

## 8. Respaldos

**Quién:** administrador de sistemas. Se corre desde la carpeta del proyecto.

```bash
scripts/backup/backup.sh demo 14      # respalda la base y los adjuntos; conserva 14 días
scripts/backup/restore_check.sh       # restaura el último en una base temporal y lo verifica
```

- El respaldo guarda la **base de datos** y los **adjuntos** (facturas en PDF, fotos), y un manifiesto
  con conteos de las tablas principales.
- La verificación restaura en una base temporal, compara los conteos y los adjuntos, y borra la base
  temporal. Si algo no cuadra, termina con error: sirve para una tarea programada que avise.
- **Recomendado:** respaldo diario y verificación semanal, con copia fuera del servidor.
