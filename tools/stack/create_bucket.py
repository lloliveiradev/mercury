import boto3
from botocore.config import Config
from mercury.settings import settings


def create_bucket() -> None:
    s3_settings = settings.s3.__dict__
    client = boto3.client(
        "s3",
        endpoint_url=s3_settings["endpoint"],
        aws_access_key_id=s3_settings["access_key"],
        aws_secret_access_key=s3_settings["secret_key"],
        config=Config(s3={"addressing_style": "path"}),
    )
    try:
        client.head_bucket(Bucket=s3_settings["bucket"])
    except Exception:
        client.create_bucket(Bucket=s3_settings["bucket"])


if __name__ == "__main__":
    create_bucket()
