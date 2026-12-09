SELECT COUNT(*) AS count
FROM synthetic_round_trip
WHERE partition_key = :partition_key;