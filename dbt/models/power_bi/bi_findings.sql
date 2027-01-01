select b.batch_id, e.*
from {{ ref('bi_batch') }} b cross join {{ ref('exception_evidence') }} e
