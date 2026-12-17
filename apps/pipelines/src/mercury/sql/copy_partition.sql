COPY synthetic_round_trip (partition_key, row_id, value)
FROM STDIN WITH (FORMAT csv);