select b.batch_id, c.key_id as transaction_id,
    c.source_row, c.target_row, c.source_unit, c.target_unit,
    c.source_status, c.target_status, c.source_amount as source_minor,
    c.target_amount as target_minor, c.delta_minor,
    case when c.delta_minor is not null then coalesce(c.source_unit, c.target_unit) end as delta_currency,
    len(c.rules) = 0 as is_match
from {{ ref('bi_batch') }} b cross join {{ ref('comparison') }} c
