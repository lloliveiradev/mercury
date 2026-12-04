CREATE TABLE IF NOT EXISTS synthetic_round_trip (
    partition_key Text,
    row_id UInt64,
    value UInt64
) 
ENGINE = MergeTree
ORDER BY row_id
PARTITION BY partition_key;
