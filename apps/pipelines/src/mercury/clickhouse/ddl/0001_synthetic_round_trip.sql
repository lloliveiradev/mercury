CREATE TABLE IF NOT EXISTS synthetic_round_trip (
    partition_key Text,
    row_id Int64,
    value Int64
) 
ENGINE = MergeTree
ORDER BY row_id
PARTITION BY partition_key;
