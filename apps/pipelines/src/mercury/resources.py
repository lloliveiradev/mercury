import boto3
import clickhouse_connect as chn
import sqlalchemy
from botocore.config import Config
from clickhouse_connect.driver.client import Client
from dagster import ConfigurableResource
from sqlalchemy.engine import URL


class PostgresResource(ConfigurableResource):
    host: str
    port: int
    user: str
    password: str
    db: str

    def engine(self) -> sqlalchemy.Engine:
        url = URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.db,
        )
        return sqlalchemy.create_engine(url)


class ClickHouseResource(ConfigurableResource):
    host: str
    port: int
    user: str
    password: str
    db: str

    def client(self) -> Client:
        return chn.get_client(
            host=self.host,
            port=self.port,
            username=self.user,
            password=str(self.password),
            database=self.db,
        )


class ObjectStoreResource(ConfigurableResource):
    endpoint: str
    access_key: str
    secret_key: str
    bucket: str

    def client(self):
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            config=Config(s3={"addressing_style": "path"}),
        )
