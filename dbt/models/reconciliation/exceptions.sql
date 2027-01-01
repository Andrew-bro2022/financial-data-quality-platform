-- Keep every hit. Never pair an arbitrary duplicate with a counterpart.
SELECT key_date, key_id, source_row, target_row, delta_minor, unnest(rules) AS rule
FROM {{ ref('comparison') }}
UNION ALL
SELECT key_date, key_id,
    CASE WHEN side = 'source' THEN row_num END,
    CASE WHEN side = 'target' THEN row_num END,
    NULL::HUGEINT, unnest(rules)
FROM {{ ref('quarantine') }}
