WITH pairs AS (
    SELECT key_date, key_id,
        s.row_num AS source_row, t.row_num AS target_row,
        s.unit AS source_unit, t.unit AS target_unit,
        s.status AS source_status, t.status AS target_status,
        s.amount AS source_amount, t.amount AS target_amount
    FROM (SELECT * FROM {{ ref('comparable') }} WHERE side = 'source') s
    FULL OUTER JOIN (SELECT * FROM {{ ref('comparable') }} WHERE side = 'target') t
        USING (key_date, key_id)
)
SELECT *,
    CASE
        WHEN source_row IS NULL THEN target_amount::HUGEINT
        WHEN target_row IS NULL THEN -source_amount::HUGEINT
        WHEN source_unit = target_unit THEN target_amount::HUGEINT - source_amount::HUGEINT
    END AS delta_minor,
    CASE
        WHEN source_row IS NULL THEN ['TARGET_ONLY']
        WHEN target_row IS NULL THEN ['SOURCE_ONLY']
        ELSE list_filter([
            CASE WHEN source_unit <> target_unit THEN 'CURRENCY_MISMATCH' END,
            CASE WHEN source_status <> target_status THEN 'STATUS_MISMATCH' END,
            CASE WHEN source_unit = target_unit AND source_amount <> target_amount
                 THEN 'AMOUNT_MISMATCH' END
        ], lambda code: code IS NOT NULL)
    END AS rules
FROM pairs
