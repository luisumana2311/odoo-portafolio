-- Antigüedad de cuentas por cobrar por cliente (aging): cuánto debe cada cliente y qué tan vencido está.
-- Conceptos: CTE, rangos de días con FILTER, aritmética de fechas, fila de total con GROUPING SETS.
-- Las notas de crédito sin conciliar se restan: amount_residual es siempre positivo, pero
-- amount_residual_signed es negativo en notas de crédito. Con amount_residual, una nota de crédito
-- publicada pero no aplicada a su factura dejaría la deuda del cliente inflada.

WITH abiertas AS (
    SELECT
        am.commercial_partner_id                   AS cliente_id,
        am.amount_residual_signed                  AS saldo,
        CURRENT_DATE - am.invoice_date_due         AS dias_vencida
    FROM account_move am
    WHERE am.move_type IN ('out_invoice', 'out_refund')   -- facturas y notas de crédito de cliente
      AND am.state = 'posted'                      -- publicadas
      AND am.payment_state IN ('not_paid', 'partial')
)
SELECT
    COALESCE(p.name, 'TOTAL')                                                   AS cliente,
    COUNT(*)                                                                    AS documentos,
    ROUND(SUM(a.saldo) FILTER (WHERE a.dias_vencida <= 0), 2)                   AS al_dia,
    ROUND(SUM(a.saldo) FILTER (WHERE a.dias_vencida BETWEEN 1 AND 30), 2)       AS "1_30",
    ROUND(SUM(a.saldo) FILTER (WHERE a.dias_vencida BETWEEN 31 AND 60), 2)      AS "31_60",
    ROUND(SUM(a.saldo) FILTER (WHERE a.dias_vencida BETWEEN 61 AND 90), 2)      AS "61_90",
    ROUND(SUM(a.saldo) FILTER (WHERE a.dias_vencida > 90), 2)                   AS mas_90,
    ROUND(SUM(a.saldo), 2)                                                      AS saldo_total
FROM abiertas a
JOIN res_partner p ON p.id = a.cliente_id
GROUP BY GROUPING SETS ((p.name), ())
ORDER BY GROUPING(p.name), saldo_total DESC;
