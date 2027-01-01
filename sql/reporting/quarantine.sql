SELECT side, file_name, row_num, business_date, transaction_id, amount_minor,
    currency, status, keyed, array_to_string(rules, '|') AS rules
FROM quarantine
ORDER BY side, row_num;
