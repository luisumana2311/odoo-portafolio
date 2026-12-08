-- Ventas por equipo (≈ sucursal) y mes, separando confirmadas de cotizaciones abiertas.
-- Conceptos: date_trunc, agregación condicional con FILTER, campos traducibles en JSONB.
-- En Odoo 17+ los campos traducibles (como crm_team.name) se guardan como JSONB {"en_US": ..., "es_419": ...}.

SELECT
    COALESCE(t.name->>'es_419', t.name->>'en_US')               AS equipo,
    to_char(date_trunc('month', so.date_order), 'YYYY-MM')       AS mes,
    COUNT(*) FILTER (WHERE so.state = 'sale')                    AS confirmados,
    ROUND(SUM(so.amount_total) FILTER (WHERE so.state = 'sale'), 2)  AS monto_confirmado,
    COUNT(*) FILTER (WHERE so.state IN ('draft', 'sent'))        AS cotizaciones_abiertas,
    ROUND(COALESCE(SUM(so.amount_total) FILTER (WHERE so.state IN ('draft', 'sent')), 0), 2) AS monto_en_cotizacion
FROM sale_order so
LEFT JOIN crm_team t ON t.id = so.team_id
GROUP BY 1, 2
ORDER BY 1, 2;
