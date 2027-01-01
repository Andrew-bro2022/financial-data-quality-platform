select side, key_date, key_id
from {{ ref('comparable') }}
group by side, key_date, key_id
having count(*) <> 1
