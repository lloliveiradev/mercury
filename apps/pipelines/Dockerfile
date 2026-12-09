FROM python:3.13.18-slim-trixie

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV DAGSTER_HOME=/opt/dagster/dagster_home \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

RUN mkdir -p $DAGSTER_HOME /app

WORKDIR /app

# 1. Install only the dependencies from the lockfile (without dev) to take advantage of the Docker cache
COPY pyproject.toml uv.lock .python-version ./
COPY apps/pipelines/pyproject.toml ./apps/pipelines/

# 2. Install only the dependencies of the pipelines package (without dev)
RUN uv sync --frozen --no-install-project --no-dev --package pipelines

# 3. Copy the code of the pipelines package and the dbt project
COPY apps/pipelines/src ./apps/pipelines/src
COPY apps/pipelines/dbt ./apps/pipelines/dbt
COPY apps/pipelines/alembic.ini apps/pipelines/README.md ./apps/pipelines/

# 4. Install the local 'pipelines' package in the virtual environment
RUN uv sync --frozen --no-dev --package pipelines

# 5. Execute the dbt parse with placeholder INLINE variables (not saved in the ENV of the image)
ARG CLICKHOUSE_HOST="127.0.0.1"
ARG CLICKHOUSE_PORT=38123
ARG CLICKHOUSE_USER="default"
ARG CLICKHOUSE_PASSWORD="default"
ARG CLICKHOUSE_DB="mercury"

RUN cd /app/apps/pipelines/dbt && dbt parse --profiles-dir .

EXPOSE 4000

# Initialize the gRPC server loading the 'pipelines' module
CMD ["dagster", "api", "grpc", "-h", "0.0.0.0", "-p", "4000", "--log-format", "json", "-m", "mercury.skeleton.definitions"]
