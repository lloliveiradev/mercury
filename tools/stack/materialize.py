import logging
import os
import sys
import time

from dagster import DagsterRunStatus
from dagster_graphql import DagsterGraphQLClient, DagsterGraphQLClientError
from mercury.db.models import DatasetRun
from mercury.settings import MissingSettingsError, load_settings
from mercury.skeleton.parquet import DATASET, PARTITIONS
from sqlalchemy import create_engine, select

logger = logging.getLogger(__name__)

PARTITION_TAG = "dagster/partition"
ROUND_TRIP_JOB = "round_trip_job"
DBT_BUILD_JOB = "dbt_build_job"
# dagster.yaml: max_runtime_seconds (300) plus one daemon poll (30).
RUN_TIMEOUT_SECONDS = 330
POLL_INTERVAL_SECONDS = 5

_FAILED = frozenset({DagsterRunStatus.FAILURE, DagsterRunStatus.CANCELED})


class MaterializeError(Exception):
    """A run failed, was canceled, timed out, or did not record its partition."""


def _client() -> DagsterGraphQLClient:
    raw_port = os.environ.get("DAGSTER_WEBSERVER_PORT")
    if not raw_port:
        raise ValueError("DAGSTER_WEBSERVER_PORT is not set")
    port = int(raw_port)
    logger.info("Using Dagster GraphQL at http://localhost:%s/graphql", port)
    return DagsterGraphQLClient(hostname="localhost", port_number=port)


def _recorded_partitions(run_id: str) -> list[str]:
    """Partitions `synthetic_load_record` wrote for this Dagster run.

    The asset stores `context.partition_key`, which is the partition the run
    executed, not the tag the client sent.
    """
    engine = create_engine(load_settings(os.environ).postgres.sqlalchemy_url)
    try:
        with engine.connect() as conn:
            rows = conn.execute(
                select(DatasetRun.partition_key).where(
                    DatasetRun.dataset == DATASET,
                    DatasetRun.run_id == run_id,
                )
            ).scalars()
            return [str(partition_key) for partition_key in rows]
    finally:
        engine.dispose()


def _confirm_partition(run_id: str, partition_key: str) -> None:
    recorded = _recorded_partitions(run_id)
    if recorded != [partition_key]:
        raise MaterializeError(
            f"Run {run_id} recorded {DATASET} partitions {recorded}, "
            f"expected [{partition_key!r}]"
        )
    logger.info(
        "Run %s recorded %s for partition %s",
        run_id,
        DATASET,
        partition_key,
    )


def _wait(client: DagsterGraphQLClient, run_id: str, label: str) -> None:
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    while True:
        status = client.get_run_status(run_id)
        if status == DagsterRunStatus.SUCCESS:
            logger.info("%s succeeded (%s)", label, run_id)
            return
        if status in _FAILED:
            raise MaterializeError(f"{label} ended {status.value} ({run_id})")
        if time.monotonic() >= deadline:
            raise MaterializeError(
                f"{label} timed out after {RUN_TIMEOUT_SECONDS}s "
                f"with status {status.value} ({run_id})"
            )
        time.sleep(POLL_INTERVAL_SECONDS)


def _submit_round_trip(client: DagsterGraphQLClient, partition_key: str) -> str:
    logger.info("Submitting %s for partition %s", ROUND_TRIP_JOB, partition_key)
    return client.submit_job_execution(
        job_name=ROUND_TRIP_JOB,
        tags={PARTITION_TAG: partition_key},
    )


def _submit_dbt_build(client: DagsterGraphQLClient) -> str:
    logger.info("Submitting %s", DBT_BUILD_JOB)
    return client.submit_job_execution(job_name=DBT_BUILD_JOB)


def materialize() -> int:
    try:
        client = _client()
        for index, partition_key in enumerate(PARTITIONS):
            run_id = _submit_round_trip(client, partition_key)
            _wait(client, run_id, f"{ROUND_TRIP_JOB} partition {partition_key}")
            if index == 0:
                _confirm_partition(run_id, partition_key)
        _wait(client, _submit_dbt_build(client), DBT_BUILD_JOB)
    except DagsterGraphQLClientError:
        logger.exception("Dagster GraphQL request failed")
        return 1
    except MaterializeError as error:
        logger.error("%s", error)
        return 1
    except (MissingSettingsError, ValueError) as error:
        logger.error("%s", error)
        return 1

    logger.info("Materialization complete")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sys.exit(materialize())
