SELECT *,
    CASE WHEN regexp_full_match(business_date, '[0-9]{4}-[0-9]{2}-[0-9]{2}')
        AND NOT starts_with(business_date, '0000')
        THEN try_cast(business_date AS DATE) END AS key_date,
    -- Unicode White_Space consists of separators, U+0009–U+000D and U+0085.
    CASE WHEN regexp_matches(transaction_id, '[^\x09-\x0D\x{0085}\p{Z}]')
        THEN transaction_id END AS key_id,
    CASE WHEN regexp_full_match(amount_minor, '-?[0-9]+')
        THEN try_cast(amount_minor AS BIGINT) END AS amount,
    CASE WHEN currency IN ('CAD', 'USD') THEN currency END AS unit,
    status IN ('POSTED', 'REVERSED') AS valid_status,
    key_date IS NOT DISTINCT FROM (SELECT business_date FROM {{ source('landing', 'request_context') }}) AS valid_day,
    key_date IS NOT NULL AND key_id IS NOT NULL AS keyed
FROM {{ source('landing', 'raw') }}
