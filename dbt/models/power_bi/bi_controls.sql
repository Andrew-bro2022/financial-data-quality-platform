select b.batch_id, c.*
from {{ ref('bi_batch') }} b cross join {{ ref('controls') }} c
