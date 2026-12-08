-- Análisis 80/20 de clientes: ¿qué clientes concentran el 80 % de la facturación?
-- Conceptos: total acumulado con ventana, NTILE, CASE sobre un cálculo de ventana (requiere subconsulta/CTE).
-- amount_untaxed_signed es negativo en notas de crédito, así que sumarlo da la facturación neta.

WITH por_cliente AS (
    SELECT p.name AS cliente, SUM(am.amount_untaxed_signed) AS facturado
    FROM account_move am
    JOIN res_partner p ON p.id = am.commercial_partner_id
    WHERE am.move_type IN ('out_invoice', 'out_refund')
      AND am.state = 'posted'
    GROUP BY p.name
),
acumulado AS (
    SELECT
        cliente,
        facturado,
        100.0 * SUM(facturado) OVER (ORDER BY facturado DESC, cliente) / SUM(facturado) OVER () AS pct_acum,
        NTILE(4) OVER (ORDER BY facturado DESC)                                              AS cuartil
    FROM por_cliente
)
SELECT
    cliente,
    ROUND(facturado, 2)  AS facturado,
    ROUND(pct_acum, 1)   AS pct_acumulado,
    cuartil,
    CASE WHEN pct_acum - 100.0 * facturado / SUM(facturado) OVER () < 80
         THEN 'A (80 %)' ELSE 'B' END AS clase
FROM acumulado
ORDER BY facturado DESC;
