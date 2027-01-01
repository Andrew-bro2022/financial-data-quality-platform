-- Count duplicates while the complete input is still present.
WITH counted AS (
    SELECT *, count(*) OVER (PARTITION BY side, key_date, key_id) AS occurrences
    FROM {{ ref('staged') }}
), evaluated AS (
    SELECT *, list_filter([
        CASE WHEN NOT valid_day THEN 'INVALID_BUSINESS_DATE' END,
        CASE WHEN key_id IS NULL THEN 'INVALID_TRANSACTION_ID' END,
        CASE WHEN amount IS NULL THEN 'INVALID_AMOUNT' END,
        CASE WHEN unit IS NULL THEN 'INVALID_CURRENCY' END,
        CASE WHEN NOT valid_status THEN 'INVALID_STATUS' END,
        CASE WHEN keyed AND occurrences > 1 THEN 'DUPLICATE_KEY' END
    ], lambda code: code IS NOT NULL) AS defects
    FROM counted
), blocked AS (
    SELECT *, keyed AND bool_or(len(defects) > 0)
        OVER (PARTITION BY key_date, key_id) AS excluded_key
    FROM evaluated
)
SELECT * EXCLUDE (defects, excluded_key),
    CASE WHEN excluded_key AND len(defects) = 0 THEN ['COUNTERPART_EXCLUDED']
         ELSE defects END AS rules
FROM blocked
