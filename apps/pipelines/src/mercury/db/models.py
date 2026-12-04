from datetime import UTC, datetime
from uuid import UUID

import uuid_utils
from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def gen_uuidv7() -> UUID:
    return UUID(bytes=uuid_utils.uuid7().bytes)


class DatasetRun(Base):
    """
    A dataset run is a single execution of a pipeline on a given dataset
    and partition key. With a checksum of the input and output data.

    - id: The id (uuidv7) of the run.
    - dataset: The name of the dataset.
    - partition key: The key of the partition.
    - run id: The id of the run.
    - row count: The number of rows in the output data.
    - completed at: The time the run was completed.
    """

    __tablename__ = "dataset_runs"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=gen_uuidv7,
        server_default=func.uuidv7(),
    )
    dataset: Mapped[str] = mapped_column(Text, nullable=False)
    partition_key: Mapped[str] = mapped_column(Text, nullable=False)
    run_id: Mapped[str] = mapped_column(Text, nullable=False)
    row_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "dataset",
            "partition_key",
            "run_id",
            name="uq_dataset_partition_run",
        ),
    )


synthetic_round_trip = Table(
    "synthetic_round_trip",
    Base.metadata,
    Column("partition_key", Text, primary_key=True, nullable=False),
    Column("row_id", BigInteger, primary_key=True, nullable=False),
    Column("value", BigInteger, nullable=False),
)
