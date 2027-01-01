SELECT e.rule,
    coalesce(s.business_date, t.business_date) AS business_date,
    coalesce(s.transaction_id, t.transaction_id) AS transaction_id,
    s.file_name AS source_file, e.source_row,
    s.amount_minor AS source_amount_minor, s.currency AS source_currency,
    s.status AS source_status,
    t.file_name AS target_file, e.target_row,
    t.amount_minor AS target_amount_minor, t.currency AS target_currency,
    t.status AS target_status, e.delta_minor
FROM {{ ref('exceptions') }} e
LEFT JOIN {{ source('landing', 'raw') }} s ON s.side = 'source' AND s.row_num = e.source_row
LEFT JOIN {{ source('landing', 'raw') }} t ON t.side = 'target' AND t.row_num = e.target_row
ORDER BY business_date, transaction_id, source_row, target_row, rule
