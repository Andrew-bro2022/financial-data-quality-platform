-- Record numbers restart for each side. Require the exact side and key.
with links as (
    select 'source' as side, source_row as row_num, key_date, key_id
    from {{ ref('comparison') }} where source_row is not null
    union all
    select 'target', target_row, key_date, key_id
    from {{ ref('comparison') }} where target_row is not null
)
select * from links
except all
select side, row_num, key_date, key_id from {{ ref('comparable') }}
