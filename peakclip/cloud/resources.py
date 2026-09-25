import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from .catalog import Catalog

SDK_CONFIG = Config(max_pool_connections=20, retries={"mode": "standard", "max_attempts": 4})


@lru_cache
def client(service: str) -> Any:
    return boto3.client(service, config=SDK_CONFIG)


@lru_cache
def table(env_name: str) -> Any:
    return boto3.resource("dynamodb", config=SDK_CONFIG).Table(os.environ[env_name])


def catalog() -> Catalog:
    return Catalog(table("CATALOG_TABLE"))


def bucket_table() -> Any:
    return table("BUCKETS_TABLE")
