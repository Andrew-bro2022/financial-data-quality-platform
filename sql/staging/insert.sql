INSERT INTO raw
SELECT ?, ?, ? + ordinal, fields[1], fields[2], fields[3], fields[4], fields[5]
FROM unnest(?::JSON::VARCHAR[][]) WITH ORDINALITY AS rows(fields, ordinal);
