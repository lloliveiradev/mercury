import logging
import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from mercury.settings import load_settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def create_bucket() -> None:
    s3_settings = load_settings(os.environ).s3.__dict__
    client = boto3.client(
        "s3",
        endpoint_url=s3_settings["endpoint"],
        aws_access_key_id=s3_settings["access_key"],
        aws_secret_access_key=s3_settings["secret_key"],
        config=Config(s3={"addressing_style": "path"}),
    )
    try:
        client.head_bucket(Bucket=s3_settings["bucket"])
        logger.info(f"Bucket {s3_settings['bucket']} already exists")
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") != "404":
            raise e
        client.create_bucket(Bucket=s3_settings["bucket"])
        logger.info(f"Bucket {s3_settings['bucket']} created")


if __name__ == "__main__":
    create_bucket()
