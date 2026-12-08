-- ¿Cuánto vendió cada vendedor y qué parte del total representa?
-- Conceptos: JOIN de 3 tablas, GROUP BY, agregaciones, función de ventana sobre un agregado.
-- En Odoo el nombre del usuario está en res_partner (res_users.partner_id), no en res_users.

SELECT
    p.name                                   AS vendedor,
    COUNT(so.id)                             AS pedidos,
    ROUND(SUM(so.amount_untaxed), 2)         AS ventas_sin_impuesto,
    ROUND(AVG(so.amount_untaxed), 2)         AS ticket_promedio,
    ROUND(100.0 * SUM(so.amount_untaxed)
          / SUM(SUM(so.amount_untaxed)) OVER (), 1) AS pct_del_total
FROM sale_order so
JOIN res_users   u ON u.id = so.user_id
JOIN res_partner p ON p.id = u.partner_id
WHERE so.state = 'sale'              -- solo pedidos confirmados (no cotizaciones ni cancelados)
GROUP BY p.name
ORDER BY ventas_sin_impuesto DESC;
