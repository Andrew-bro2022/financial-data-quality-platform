SELECT * FROM {{ ref('classified') }} WHERE len(rules) > 0
