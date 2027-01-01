select ctx.*, m.*
from {{ source('landing', 'request_context') }} ctx
cross join {{ ref('metrics') }} m
