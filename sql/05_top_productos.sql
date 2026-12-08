-- Top 10 productos por ingreso en pedidos confirmados, con ranking y % acumulado.
-- Conceptos: JOIN producto (variante -> plantilla), RANK() y SUM() acumulado como funciones de ventana.
-- product_product es la variante; el nombre está en product_template (JSONB traducible).

WITH por_producto AS (
    SELECT
        COALESCE(pt.name->>'es_419', pt.name->>'en_US')   AS producto,
        SUM(sol.product_uom_qty)                          AS cantidad,
        SUM(sol.price_subtotal)                           AS ingreso
    FROM sale_order_line sol
    JOIN sale_order       so ON so.id = sol.order_id
    JOIN product_product  pp ON pp.id = sol.product_id
    JOIN product_template pt ON pt.id = pp.product_tmpl_id
    WHERE so.state = 'sale'
      AND sol.display_type IS NULL      -- excluye líneas de sección y de nota
    GROUP BY 1
)
SELECT
    RANK() OVER (ORDER BY ingreso DESC)                                       AS puesto,
    producto,
    ROUND(cantidad, 2)                                                        AS cantidad,
    ROUND(ingreso, 2)                                                         AS ingreso,
    ROUND(100.0 * SUM(ingreso) OVER (ORDER BY ingreso DESC)
          / SUM(ingreso) OVER (), 1)                                          AS pct_acumulado
FROM por_producto
ORDER BY ingreso DESC
LIMIT 10;
