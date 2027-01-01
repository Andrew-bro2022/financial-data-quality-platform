-- Recount each materialized population independently. Null currency is a
-- separate count-only bucket. Amounts never cross currency boundaries.
WITH populations AS (
    SELECT side, unit, amount, 'raw' AS population FROM {{ ref('staged') }}
    UNION ALL
    SELECT side, unit, amount, 'comparable' FROM {{ ref('comparable') }}
    UNION ALL
    SELECT side, unit, amount, 'quarantined' FROM {{ ref('quarantine') }}
), amounts AS (
    SELECT *, CASE WHEN unit IS NOT NULL THEN amount::HUGEINT END AS cents
    FROM populations
)
SELECT side, unit AS currency,
    count(*) FILTER (population = 'raw') AS raw_rows,
    count(*) FILTER (population = 'comparable') AS comparable_rows,
    count(*) FILTER (population = 'quarantined') AS quarantined_rows,
    count(*) FILTER (population = 'raw' AND cents IS NULL) AS unsummable_rows,
    coalesce(sum(cents) FILTER (population = 'raw'), 0) AS raw_minor,
    coalesce(sum(cents) FILTER (population = 'comparable'), 0) AS comparable_minor,
    coalesce(sum(cents) FILTER (population = 'quarantined'), 0) AS quarantined_minor,
    raw_rows = comparable_rows + quarantined_rows
        AND raw_minor = comparable_minor + quarantined_minor AS balanced
FROM amounts
GROUP BY side, unit
ORDER BY side, unit
