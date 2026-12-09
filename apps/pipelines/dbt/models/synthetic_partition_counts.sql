{{ config(
    materialized="table",
    engine="MergeTree()",
    order_by=["partition_key"],
) }}

SELECT
    partition_key,
    toInt64(count(row_id)) AS row_count
FROM {{ source('clickhouse', 'synthetic_round_trip') }}
GROUP BY partition_key
