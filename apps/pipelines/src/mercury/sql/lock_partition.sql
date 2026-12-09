SELECT pg_advisory_xact_lock(
    hashtextextended('synthetic_round_trip:' || :partition_key, 0)
);