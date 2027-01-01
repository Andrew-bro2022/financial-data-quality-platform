select 'coverage' as failure
from {{ ref('coverage') }}
where not (all_rows_present and same_row_count and unique_keys)
union all
select 'balance'
from {{ ref('controls') }}
where balanced is not true
union all
select 'context'
where (select count(*) from {{ source('landing', 'request_context') }}) <> 1
