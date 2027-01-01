-- Every comparable input reference must survive the join exactly once.
WITH joined AS (
    SELECT 'source' AS side, source_row AS row_num FROM {{ ref('comparison') }} WHERE source_row IS NOT NULL
    UNION ALL
    SELECT 'target', target_row FROM {{ ref('comparison') }} WHERE target_row IS NOT NULL
), missing AS (
    SELECT side, row_num FROM {{ ref('comparable') }}
    EXCEPT ALL
    SELECT * FROM joined
)
SELECT
    NOT EXISTS (SELECT * FROM missing) AS all_rows_present,
    (SELECT count(*) FROM joined) = (SELECT count(*) FROM {{ ref('comparable') }}) AS same_row_count,
    count(*) = count(DISTINCT (key_date, key_id)) AS unique_keys
FROM {{ ref('comparison') }}
