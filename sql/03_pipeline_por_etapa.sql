-- Embudo de CRM: oportunidades por etapa, monto esperado y monto ponderado por probabilidad.
-- Conceptos: LEFT JOIN para incluir etapas vacías, agregación con condición en el JOIN, orden por secuencia.

SELECT
    COALESCE(s.name->>'es_419', s.name->>'en_US')                  AS etapa,
    COUNT(l.id)                                                    AS oportunidades,
    ROUND(COALESCE(SUM(l.expected_revenue), 0), 2)                 AS ingreso_esperado,
    ROUND(COALESCE(SUM(l.expected_revenue * l.probability / 100), 0)::numeric, 2) AS ingreso_ponderado,
    ROUND(AVG(l.probability)::numeric, 1)                          AS prob_promedio
FROM crm_stage s
LEFT JOIN crm_lead l
       ON l.stage_id = s.id
      AND l.active                  -- las oportunidades perdidas quedan archivadas (active = false)
      AND l.type = 'opportunity'    -- los "lead" aún no calificados no entran al embudo
GROUP BY s.id, s.sequence, s.name
ORDER BY s.sequence, s.id;
