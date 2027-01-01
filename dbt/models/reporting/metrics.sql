WITH counts AS (
SELECT
    count(*) AS compared_keys,
    count(*) FILTER (len(rules) = 0) AS matched_keys,
    count(*) FILTER (len(rules) > 0) AS mismatched_keys,
    (SELECT count(DISTINCT (key_date, key_id)) FROM {{ ref('exceptions') }}
        WHERE key_date IS NOT NULL AND key_id IS NOT NULL) AS exception_keys,
    (SELECT count(*) FROM {{ ref('quarantine') }} WHERE NOT keyed) AS unkeyed_rows
FROM {{ ref('comparison') }}
)
SELECT *, CASE WHEN exception_keys > 0 OR unkeyed_rows > 0 THEN 'FAIL' ELSE 'PASS' END AS batch_status
FROM counts
