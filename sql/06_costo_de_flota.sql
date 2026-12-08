-- Costo total por vehículo de la flota: servicios (mantenimiento) + contratos (leasing, seguros).
-- Conceptos: agregar en subconsultas ANTES de unir, para no multiplicar filas (fan-out) al combinar dos tablas hijas.
--   Si se hiciera JOIN directo de servicios y contratos, cada servicio se repetiría por cada contrato y los montos se inflarían.

WITH servicios AS (
    SELECT vehicle_id, COUNT(*) AS n, SUM(amount) AS monto
    FROM fleet_vehicle_log_services
    WHERE active AND state <> 'cancelled'
    GROUP BY vehicle_id
),
contratos AS (
    SELECT vehicle_id,
           COUNT(*) FILTER (WHERE state = 'open')  AS activos,
           SUM(amount)                             AS monto
    FROM fleet_vehicle_log_contract
    WHERE active
    GROUP BY vehicle_id
)
SELECT
    b.name || ' ' || m.name                          AS vehiculo,
    v.license_plate                                  AS placa,
    COALESCE(d.name, '(sin conductor)')              AS conductor,
    COALESCE(s.n, 0)                                 AS servicios,
    ROUND(COALESCE(s.monto, 0), 2)                   AS costo_servicios,
    COALESCE(c.activos, 0)                           AS contratos_activos,
    ROUND(COALESCE(c.monto, 0), 2)                   AS costo_contratos,
    ROUND(COALESCE(s.monto, 0) + COALESCE(c.monto, 0), 2) AS costo_total
FROM fleet_vehicle v
JOIN fleet_vehicle_model       m ON m.id = v.model_id
JOIN fleet_vehicle_model_brand b ON b.id = m.brand_id
LEFT JOIN res_partner          d ON d.id = v.driver_id
LEFT JOIN servicios            s ON s.vehicle_id = v.id
LEFT JOIN contratos            c ON c.vehicle_id = v.id
WHERE v.active
ORDER BY costo_total DESC;
